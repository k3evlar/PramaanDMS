"""Sealing at intake (API) and time-stamping (worker), and the live check shown to users (Phase 19).

Intake: `Sealer.seal_version` builds the canonical record, signs it through OpenBao Transit
(`pramaan-seal`) and adds the `seals` row and the custody and key-use rows to the caller's
transaction. If signing fails it raises `SealError`; the upload then fails and its stored object is
recorded as an orphan, the same as any other failure before the commit (D83). Fail closed.

Time-stamp: `stamp_seal` (run by the Celery task `pramaan.seal_timestamp`) asks the TSA for a token
over the SHA-256 of the record, checks it against the TSA certificate, and only then stores it. A
seal with no stored token is "timestamp pending". Each attempt is a row; nothing is updated.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import Actor
from ..config import Settings
from ..crypto.keys import SEAL_KEY_NAME, KeyError_, KeyService
from ..crypto.models import KeyUsage
from ..custody.events import record as custody
from ..evidence.models import DocumentVersion, StorageObject
from .models import FAILED, STAMPED, Seal, SealTimestamp
from .record import build_record, canonical, record_sha256
from .tsa import TsaError, request_token
from .verify import TokenCheck, verify_signature, verify_token

log = logging.getLogger("pramaan.seal")
WORKER = Actor("worker", "SYSTEM")
SIGNATURE_ALGORITHM = "Ed25519"


class SealError(Exception):
    """Signing failed. Short message, nothing secret."""


class Sealer:
    def __init__(self, key_service: KeyService) -> None:
        self.ks = key_service

    def seal_version(self, s: Session, v: DocumentVersion, case_id: uuid.UUID, obj: Any, actor: Actor,
                     client_ip: str | None = None) -> Seal:
        """Sign the intake record of a version flushed in `s`; the caller commits."""
        record = build_record(document_id=str(v.document_id), version_id=str(v.id), version_no=v.version_no,
                              case_id=str(case_id), sha256=v.sha256, size_bytes=v.size_bytes,
                              media_type=v.media_type, uploader=v.uploaded_by,
                              uploaded_at=v.uploaded_at.isoformat(), bucket=obj.bucket, object_key=obj.key,
                              storage_version=obj.version_id)
        try:
            signature, version = self.ks.sign(SEAL_KEY_NAME, canonical(record))
        except KeyError_ as e:
            raise SealError("the intake record could not be signed") from e
        seal = Seal(document_version_id=v.id, record=record, record_sha256=record_sha256(record),
                    signature=signature, algorithm=SIGNATURE_ALGORITHM, key_name=SEAL_KEY_NAME,
                    key_version=version)
        s.add(seal)
        s.flush()
        s.add(KeyUsage(operation="sign", key_name=SEAL_KEY_NAME, key_version=version, bucket=obj.bucket,
                       object_key=obj.key, purpose="seal", actor=actor.user_id))
        custody(s, "seal.created", actor, case_id=case_id, document_id=v.document_id, version_id=v.id,
                client_ip=client_ip, details={"seal_id": str(seal.id), "record_sha256": seal.record_sha256,
                                              "key": SEAL_KEY_NAME, "key_version": version})
        return seal


def read_tsa_certs(settings: Settings) -> tuple[bytes | None, bytes | None]:
    """(TSA certificate, root certificate) as PEM from the certificate folder, or None for a missing file."""
    if not settings.tsa_cert_dir:
        return None, None
    base = Path(settings.tsa_cert_dir)

    def read(name: str) -> bytes | None:
        p = base / name
        return p.read_bytes() if p.is_file() else None
    return read("tsa.pem"), read("ca.pem")


def _cert_sha256(pem: bytes) -> str | None:
    try:
        return hashlib.sha256(_der(pem)).hexdigest()
    except ValueError:
        return None


def find_tsa_certs(settings: Settings, tsa_cert_sha256: str) -> tuple[bytes, bytes | None] | None:
    """The TSA certificate (and its root) whose SHA-256 is `tsa_cert_sha256`: the current one, or an old one
    kept in `known/` (named by hash, with the root as `<hash>.root.pem`; tools/setup_env.py keeps them when it
    makes a new TSA). None when no known certificate matches: a token must be checked with the certificate
    that signed it, not with whichever one is current (M4 review fix)."""
    if not settings.tsa_cert_dir:
        return None
    base = Path(settings.tsa_cert_dir)
    tsa_pem, root_pem = read_tsa_certs(settings)
    if tsa_pem is not None and _cert_sha256(tsa_pem) == tsa_cert_sha256:
        return tsa_pem, root_pem
    known = base / "known"
    if known.is_dir():
        for p in sorted(known.glob("*.pem")):
            if p.name.endswith(".root.pem") or not p.is_file():
                continue
            pem = p.read_bytes()
            if _cert_sha256(pem) == tsa_cert_sha256:
                root = known / f"{p.stem}.root.pem"
                return pem, root.read_bytes() if root.is_file() else None
    return None


# -- worker side --------------------------------------------------------------------------------

class TsaUnavailable(Exception):
    """A temporary failure: the task retries with backoff and the seal stays pending."""


def stamp_seal(seal_id: uuid.UUID, sf: sessionmaker[Session], settings: Settings,
               get_token: Callable[..., bytes] = request_token) -> str:
    """One attempt. Returns "stamped" (or "already"); raises TsaUnavailable for a retry; returns
    "failed" for a reply that did not verify (a retry would not change it)."""
    with sf() as s:
        seal = s.get(Seal, seal_id)
        if seal is None:
            return "failed"
        if s.scalar(select(SealTimestamp.id).where(SealTimestamp.seal_id == seal_id,
                                                   SealTimestamp.status == STAMPED).limit(1)) is not None:
            return "already"
        rec_hash, version_id = seal.record_sha256, seal.document_version_id
        v = s.get(DocumentVersion, version_id)
        document_id = v.document_id  # type: ignore[union-attr]
    tsa_pem, root_pem = read_tsa_certs(settings)

    def attempt(status: str, **kw: Any) -> None:
        with sf() as s, s.begin():
            s.add(SealTimestamp(seal_id=seal_id, status=status, tsa_name=settings.tsa_label,
                                tsa_url=settings.tsa_url, **kw))

    if tsa_pem is None:
        attempt(FAILED, error="the TSA certificate is not available to the worker")
        return "failed"
    try:
        token = get_token(settings.tsa_url, rec_hash)
    except TsaError as e:
        attempt(FAILED, error=str(e)[:200])
        raise TsaUnavailable(str(e)) from e
    check = verify_token(token, rec_hash, tsa_cert_pem=tsa_pem, root_pem=root_pem)
    if not check.ok:
        attempt(FAILED, error=("the reply did not verify: " + "; ".join(check.reasons))[:200],
                tsa_cert_sha256=check.tsa_cert_sha256)
        return "failed"
    with sf() as s, s.begin():
        s.add(SealTimestamp(seal_id=seal_id, status=STAMPED, tsa_name=settings.tsa_label, tsa_url=settings.tsa_url,
                            token=base64.b64encode(token).decode(), gen_time=check.gen_time,
                            tsa_cert_sha256=check.tsa_cert_sha256))
        custody(s, "seal.timestamped", WORKER, document_id=document_id, version_id=version_id,
                details={"seal_id": str(seal_id), "record_sha256": rec_hash, "tsa": settings.tsa_label,
                         "gen_time": check.gen_time.isoformat() if check.gen_time else None})
    return "stamped"


def pending_seal_ids(sf: sessionmaker[Session]) -> list[uuid.UUID]:
    """Seals with no stored token (for the re-queue command)."""
    with sf() as s:
        stamped = select(SealTimestamp.seal_id).where(SealTimestamp.status == STAMPED)
        return list(s.scalars(select(Seal.id).where(Seal.id.not_in(stamped)).order_by(Seal.created_at)))


# -- API side -----------------------------------------------------------------------------------

def _pem(raw: bytes) -> str:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    return Ed25519PublicKey.from_public_bytes(raw).public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


def public_keys_view(ks: KeyService, settings: Settings) -> dict[str, Any]:
    keys = ks.public_keys(SEAL_KEY_NAME)
    tsa_pem, root_pem = read_tsa_certs(settings)
    return {"seal_key": {"name": SEAL_KEY_NAME, "algorithm": SIGNATURE_ALGORITHM,
                         "versions": [{"version": v, "public_key_base64": base64.b64encode(k).decode(),
                                       "public_key_pem": _pem(k)} for v, k in sorted(keys.items())]},
            "tsa": {"name": settings.tsa_label, "url": settings.tsa_url,
                    "certificate_pem": tsa_pem.decode() if tsa_pem else None,
                    "certificate_sha256": hashlib.sha256(_der(tsa_pem)).hexdigest() if tsa_pem else None,
                    "root_certificate_pem": root_pem.decode() if root_pem else None}}


def _der(pem: bytes) -> bytes:
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding

    return x509.load_pem_x509_certificate(pem).public_bytes(Encoding.DER)


def signature_check(s: Session, ks: KeyService | None, v: DocumentVersion, seal: Seal) -> tuple[bool, list[str]]:
    """The seal's signature, and that the signed record matches the stored version (hash, size, IDs, storage
    location). Shared by the seal endpoint, the QR-sealed copy issue and the integrity checks (Phase 24)."""
    reasons: list[str] = []
    ok = False
    if ks is None:
        reasons.append("the key service is not available, so the signature was not checked")
    else:
        try:
            res = verify_signature(seal.record, seal.signature, ks.public_keys(seal.key_name), seal.key_version)
            ok, reasons = res.ok, list(res.reasons)
        except KeyError_:
            reasons.append("the key service could not be reached, so the signature was not checked")
    if ok:
        so = s.get(StorageObject, v.storage_object_id)
        r = seal.record
        stored = r.get("storage", {})
        same = (r.get("sha256") == v.sha256 and r.get("size_bytes") == v.size_bytes
                and r.get("version_id") == str(v.id) and r.get("document_id") == str(v.document_id)
                and so is not None and stored.get("object_key") == so.object_key
                and stored.get("bucket") == so.bucket and stored.get("version_id") == so.version_id)
        if not same:
            ok, reasons = False, ["the signed record does not match the stored version"]
    return ok, reasons


def describe_seal(s: Session, ks: KeyService | None, settings: Settings, v: DocumentVersion) -> dict[str, Any]:
    """What the seal endpoint returns: the record, the signature, a live check of both, and the time-stamp."""
    seal = s.scalar(select(Seal).where(Seal.document_version_id == v.id))
    if seal is None:
        return {"sealed": False, "status": "not_sealed",
                "message": "Not sealed (stored before sealing existed)"}
    out: dict[str, Any] = {"sealed": True, "record": seal.record, "record_sha256": seal.record_sha256,
                           "signature": seal.signature, "algorithm": seal.algorithm,
                           "key": {"name": seal.key_name, "version": seal.key_version},
                           "sealed_at": seal.created_at}
    ok, reasons = signature_check(s, ks, v, seal)
    out["signature_check"] = {"ok": ok, "reasons": reasons}

    stamped = s.scalar(select(SealTimestamp).where(SealTimestamp.seal_id == seal.id, SealTimestamp.status == STAMPED)
                       .order_by(SealTimestamp.id).limit(1))
    if stamped is None:
        last = s.scalar(select(SealTimestamp).where(SealTimestamp.seal_id == seal.id)
                        .order_by(SealTimestamp.id.desc()).limit(1))
        out["timestamp"] = {"status": "pending", "tsa": settings.tsa_label, "attempts": s.scalar(
            select(func.count()).select_from(SealTimestamp).where(SealTimestamp.seal_id == seal.id)),
            "last_error": last.error if last else None}
        return out
    # The certificate that signed the token, chosen by the hash stored with it (the current one only for rows
    # that have no hash). If it is not known, say so: that is not the same as a token that failed its check.
    found: tuple[bytes, bytes | None] | None
    if stamped.tsa_cert_sha256:
        found = find_tsa_certs(settings, stamped.tsa_cert_sha256)
    else:
        current, current_root = read_tsa_certs(settings)
        found = (current, current_root) if current is not None else None
    check: TokenCheck
    available = found is not None and stamped.token is not None
    if not available:
        check = TokenCheck(False, ["TSA certificate not available: the certificate that signed this time-stamp "
                                   "is not among the certificates this system knows, so it was not checked"])
    else:
        assert found is not None and stamped.token is not None
        check = verify_token(base64.b64decode(stamped.token), seal.record_sha256, tsa_cert_pem=found[0],
                             root_pem=found[1])
    out["timestamp"] = {"status": "stamped", "gen_time": check.gen_time or stamped.gen_time, "tsa": stamped.tsa_name,
                        "tsa_certificate_sha256": stamped.tsa_cert_sha256, "token": stamped.token,
                        "check": {"ok": check.ok, "reasons": check.reasons, "certificate_available": available}}
    return out


__all__ = ["Sealer", "SealError", "stamp_seal", "TsaUnavailable", "describe_seal", "public_keys_view", "find_tsa_certs",
           "pending_seal_ids"]
