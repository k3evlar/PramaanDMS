"""QR-sealed copies: request, decline, issue, download and list (Phase 23, D50, D53).

Only a Supervisor who is a member of the case issues a copy. An IO of the case can ask for one; the
Supervisor sees the request and issues or declines it. Request, decline, issue and download are custody
events, so they reach the transparency log.

A copy is built on the server from the sealed stored version, never from an uploaded file (threat T48):

1. The live check of the stored original (hash and seal, app/seal/live.py) must be good. If the bytes or the
   seal do not match, no copy is made. If the check could not run, no copy is made either.
2. The QR is signed with the Transit key `pramaan-seal` (the API may already sign with it at intake), over a
   message that starts with its own domain text (app/verify/qr.py).
3. The PDF is stamped and stored in the write-once store like other files (encrypted at rest when that is on),
   under a server-chosen key. The same transaction adds the rows and the custody event.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import READ_ROLES, Actor
from ..cases.service import require_member
from ..config import Settings
from ..crypto.envelope import IntegrityError_
from ..crypto.keys import SEAL_KEY_NAME, KeyError_, KeyService
from ..crypto.models import KeyUsage
from ..custody import holds
from ..custody.events import record
from ..errors import ApiError
from ..evidence.models import Document, DocumentVersion, StorageObject
from ..evidence.storage import ObjectExists, ObjectStore, StorageError, StoredObject, b64
from ..seal.live import EQUIVALENT, INCONCLUSIVE, LiveResult, live_check
from ..seal.models import Seal
from ..validation import InvalidText, clean_text
from . import qr
from .copies_models import PublicCheck, PublicCheckResult, QrCopy, QrCopyDecision, QrCopyRequest

log = logging.getLogger("pramaan.qrcopy")
ISSUE_ROLES = frozenset({"SUPERVISOR"})
REQUEST_ROLES = frozenset({"IO"})
LIST_ROLES = frozenset({"IO", "SUPERVISOR"})


def _reason(text: str, field: str = "reason") -> str:
    try:
        return clean_text(text, field=field, max_len=500)
    except InvalidText as e:
        raise ApiError(422, "invalid_request", str(e)) from None


def _doc_and_version(s: Session, document_id: uuid.UUID, version_no: int) -> tuple[Document, DocumentVersion]:
    doc = s.get(Document, document_id)
    if doc is None:
        raise ApiError(404, "document_not_found", "No such document.")
    v = s.scalar(select(DocumentVersion).where(DocumentVersion.document_id == document_id,
                                               DocumentVersion.version_no == version_no))
    if v is None:
        raise ApiError(404, "version_not_found", "No such version.")
    return doc, v


def _status(s: Session, req: QrCopyRequest) -> dict[str, Any]:
    d = s.scalar(select(QrCopyDecision).where(QrCopyDecision.request_id == req.id))
    copy = s.get(QrCopy, d.copy_ref) if d is not None and d.copy_ref else None
    return {"id": str(req.id), "requested_by": req.requested_by, "reason": req.reason,
            "requested_at": req.requested_at, "status": d.decision if d else "open",
            "decided_by": d.decided_by if d else None, "decided_at": d.decided_at if d else None,
            "note": d.note if d else None, "copy_id": copy.copy_id if copy else None}


# -- requests -------------------------------------------------------------------------------------------------

def request_copy(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID, version_no: int, reason: str,
                 ip: str | None) -> dict[str, Any]:
    reason = _reason(reason)
    with sf() as s, s.begin():
        doc, v = _doc_and_version(s, document_id, version_no)
        require_member(s, actor, doc.case_id, REQUEST_ROLES)
        if s.scalar(select(Seal.id).where(Seal.document_version_id == v.id)) is None:
            raise ApiError(409, "not_sealed", "This version has no seal, so no QR-sealed copy can be made of it.")
        req = QrCopyRequest(document_version_id=v.id, requested_by=actor.user_id, reason=reason)
        s.add(req)
        s.flush()
        record(s, "qr_copy.requested", actor, case_id=doc.case_id, document_id=doc.id, version_id=v.id,
               client_ip=ip, reason=reason, details={"request_id": str(req.id), "version_no": version_no})
        return _status(s, req)


def list_requests(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID) -> list[dict[str, Any]]:
    with sf() as s:
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        require_member(s, actor, doc.case_id, LIST_ROLES)
        rows = s.execute(select(QrCopyRequest, DocumentVersion.version_no)
                         .join(DocumentVersion, DocumentVersion.id == QrCopyRequest.document_version_id)
                         .where(DocumentVersion.document_id == document_id)
                         .order_by(QrCopyRequest.requested_at.desc())).all()
        return [{**_status(s, r), "version_no": n} for r, n in rows]


def _open_request(s: Session, actor: Actor, request_id: uuid.UUID) -> tuple[QrCopyRequest, Document, DocumentVersion]:
    req = s.get(QrCopyRequest, request_id)
    if req is None:
        raise ApiError(404, "request_not_found", "No such request.")
    v = s.get(DocumentVersion, req.document_version_id)
    doc = s.get(Document, v.document_id)  # type: ignore[union-attr]
    require_member(s, actor, doc.case_id, ISSUE_ROLES)  # type: ignore[union-attr]
    if s.scalar(select(QrCopyDecision.id).where(QrCopyDecision.request_id == req.id)) is not None:
        raise ApiError(409, "already_decided", "This request was already decided.")
    return req, doc, v  # type: ignore[return-value]


def decline(sf: sessionmaker[Session], actor: Actor, request_id: uuid.UUID, note: str | None,
            ip: str | None) -> dict[str, Any]:
    note = _reason(note, "note") if note else None
    with sf() as s, s.begin():
        req, doc, v = _open_request(s, actor, request_id)
        try:
            with s.begin_nested():
                s.add(QrCopyDecision(request_id=req.id, decision="declined", decided_by=actor.user_id, note=note))
                s.flush()
        except IntegrityError:
            raise ApiError(409, "already_decided", "This request was already decided.") from None
        record(s, "qr_copy.declined", actor, case_id=doc.case_id, document_id=doc.id, version_id=v.id, client_ip=ip,
               reason=note, details={"request_id": str(req.id), "requested_by": req.requested_by})
        return _status(s, req)


# -- issue ----------------------------------------------------------------------------------------------------

def issue(sf: sessionmaker[Session], store: ObjectStore, ks: KeyService | None, settings: Settings, actor: Actor,
          document_id: uuid.UUID, version_no: int, reason: str | None, ip: str | None,
          request_id: uuid.UUID | None = None, now: datetime | None = None) -> dict[str, Any]:
    if ks is None or not settings.seal_at_intake:
        raise ApiError(503, "sealing_not_configured", "Sealing is not turned on in this server.")
    with sf() as s:
        if request_id is not None:
            req, doc, v = _open_request(s, actor, request_id)
            if reason is None:
                reason = req.reason
        else:
            doc, v = _doc_and_version(s, document_id, version_no)
            require_member(s, actor, doc.case_id, ISSUE_ROLES)
        case_id, doc_id, version_id, version_no = doc.case_id, doc.id, v.id, v.version_no
        media = v.media_type
        seal = s.scalar(select(Seal).where(Seal.document_version_id == v.id))
        if seal is None:
            raise ApiError(409, "not_sealed", "This version has no seal, so no QR-sealed copy can be made of it.")
        record_sha = seal.record_sha256
    reason = _reason(reason or "")
    live = live_check(sf, store, ks, settings, version_id, keep_bytes=True)
    if live.result != EQUIVALENT or live.original is None:
        _refused_live(sf, actor, case_id, doc_id, version_id, live, ip)
        if live.result == INCONCLUSIVE:
            raise ApiError(503, "check_unavailable", "The stored original could not be checked just now, so no copy was "
                           "made. Try again later.")
        raise ApiError(409, "original_check_failed", "The stored original did not pass its hash and seal check, so no "
                       "copy was made. This is recorded.")
    issued_at = now or datetime.now(timezone.utc)
    copy_id = qr.new_copy_id()  # 40 random bits; the unique column catches the rare repeat
    try:
        payload, sig_b64 = qr.sign(ks, SEAL_KEY_NAME, copy_id, doc_id, version_no, record_sha)
    except KeyError_:
        raise ApiError(503, "key_service_unavailable", "The key service could not be reached, so no copy was made.") from None
    text = payload.text()
    pdf = qr.stamp_pdf(live.original, media, text, copy_id, issued_at.date().isoformat())
    sha = hashlib.sha256(pdf).hexdigest()
    key = f"copies/{copy_id}.pdf"
    retain = datetime.now(timezone.utc) + timedelta(days=settings.retention_days)
    try:
        obj = store.put_original(key, BytesIO(pdf), size=len(pdf), sha256=sha,
                                 md5_b64=b64(hashlib.md5(pdf, usedforsecurity=False).digest()),
                                 media_type="application/pdf", retain_until=retain)
    except ObjectExists:
        raise ApiError(409, "already_stored", "A stored file already uses this slot. Try again.") from None
    except StorageError:
        log.exception("storage write failed", extra={"key": key})
        raise ApiError(503, "storage_unavailable", "Storage is not available. No copy was made.") from None
    try:
        with sf() as s, s.begin():
            if holds.lock_document(s, doc_id) is None:
                raise ApiError(404, "document_not_found", "No such document.")
            if request_id is not None:  # check again under the lock
                if s.scalar(select(QrCopyDecision.id).where(QrCopyDecision.request_id == request_id)) is not None:
                    raise ApiError(409, "already_decided", "This request was already decided.")
            so = StorageObject(bucket=obj.bucket, object_key=obj.key, version_id=obj.version_id, sha256=obj.sha256,
                               size_bytes=obj.size, lock_mode=obj.lock_mode, retain_until=obj.retain_until)
            s.add(so)
            s.flush()
            ev = record(s, "qr_copy.issued", actor, case_id=case_id, document_id=doc_id, version_id=version_id,
                        client_ip=ip, reason=reason,
                        details={"copy_id": copy_id, "version_no": version_no, "key_version": payload.key_version,
                                 "record_hash": payload.hash_b32, "pdf_sha256": sha,
                                 "request_id": str(request_id) if request_id else None,
                                 "original_check": live.result})
            s.flush()  # the event ID is needed before the copy row is written: the table is insert-only
            copy = QrCopy(copy_id=copy_id, document_version_id=version_id, record_sha256=record_sha,
                          key_version=payload.key_version, signature=sig_b64, payload=text, storage_object_id=so.id,
                          pdf_sha256=sha, issued_by=actor.user_id, reason=reason, request_id=request_id,
                          custody_event_id=ev.id, issued_at=issued_at)
            s.add(copy)
            s.flush()
            s.add(KeyUsage(operation="sign", key_name=SEAL_KEY_NAME, key_version=payload.key_version,
                           bucket=obj.bucket, object_key=obj.key, purpose="qr_copy", actor=actor.user_id))
            if request_id is not None:
                s.add(QrCopyDecision(request_id=request_id, decision="issued", decided_by=actor.user_id,
                                     copy_ref=copy.id))
            _after_issue(s, copy, ev.id, live)
            return _copy_view(s, copy)
    except Exception:
        _orphaned(sf, actor, obj, case_id, ip)
        raise


def _after_issue(s: Session, copy: QrCopy, event_id: int, live: LiveResult) -> None:
    """Hook for the integrity checkpoint of an issue (Phase 24)."""
    from ..investigate import checkpoints

    checkpoints.record_live(s, kind="copy_issue", version_id=copy.document_version_id, copy_id=copy.copy_id,
                            live=live, event_id=event_id)


def _refused_live(sf: sessionmaker[Session], actor: Actor, case_id: uuid.UUID, doc_id: uuid.UUID, version_id: uuid.UUID,
                  live: LiveResult, ip: str | None) -> None:
    """A refused issue is still a checkpoint: the stored original failed its check (or could not be checked)."""
    from ..investigate import checkpoints

    try:
        with sf() as s, s.begin():
            ev = record(s, "qr_copy.declined", actor, case_id=case_id, document_id=doc_id, version_id=version_id,
                        client_ip=ip, reason="the stored original did not pass its check",
                        details={"original_check": live.result, "reasons": live.reasons[:4]})
            s.flush()
            checkpoints.record_live(s, kind="copy_issue", version_id=version_id, copy_id=None, live=live,
                                    event_id=ev.id)
    except Exception:  # noqa: BLE001 - the refusal itself must still reach the caller
        log.exception("could not record the refused issue")


def _orphaned(sf: sessionmaker[Session], actor: Actor, obj: StoredObject, case_id: uuid.UUID, ip: str | None) -> None:
    log.error("stored copy has no database row", extra={"key": obj.key, "version": obj.version_id})
    try:
        with sf() as s, s.begin():
            record(s, "storage.orphaned", actor, case_id=case_id, client_ip=ip,
                   details={"bucket": obj.bucket, "object_key": obj.key, "storage_version": obj.version_id,
                            "sha256": obj.sha256})
    except Exception:  # noqa: BLE001
        log.exception("could not record storage.orphaned", extra={"key": obj.key})


# -- reading --------------------------------------------------------------------------------------------------

def _copy_view(s: Session, c: QrCopy) -> dict[str, Any]:
    v = s.get(DocumentVersion, c.document_version_id)
    return {"copy_id": c.copy_id, "version_no": v.version_no, "issued_by": c.issued_by, "issued_at": c.issued_at,  # type: ignore[union-attr]
            "reason": c.reason, "key_version": c.key_version, "pdf_sha256": c.pdf_sha256,
            "request_id": str(c.request_id) if c.request_id else None}


def list_copies(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID) -> list[dict[str, Any]]:
    """Copies of a document with the public checks made of each (newest first)."""
    from ..evidence.models import Verdict

    with sf() as s:
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        require_member(s, actor, doc.case_id, READ_ROLES)
        copies = list(s.scalars(select(QrCopy).join(DocumentVersion, DocumentVersion.id == QrCopy.document_version_id)
                                .where(DocumentVersion.document_id == document_id).order_by(QrCopy.issued_at.desc())))
        out = []
        for c in copies:
            checks = []
            for chk, res in s.execute(select(PublicCheck, PublicCheckResult)
                                      .join(PublicCheckResult, PublicCheckResult.check_id == PublicCheck.id)
                                      .where(PublicCheckResult.copy_ref == c.id)
                                      .order_by(PublicCheck.created_at.desc())).all():
                verdict = s.scalar(select(Verdict).where(Verdict.candidate_id == res.candidate_id,
                                                         Verdict.rerun_of.is_(None))) if res.candidate_id else None
                checks.append({"checked_at": chk.created_at, "outcome": res.outcome,
                               "verification_id": str(res.candidate_id) if res.candidate_id else None,
                               "verdict": verdict.verdict if verdict else None,
                               "severity": verdict.severity if verdict else None})
            out.append({**_copy_view(s, c), "public_checks": checks})
        return out


def download(sf: sessionmaker[Session], store: ObjectStore, ks: KeyService | None, settings: Settings, actor: Actor,
             copy_id: str, ip: str | None) -> tuple[bytes, str]:
    """The stored PDF of a copy, checked against its recorded SHA-256. Members with a read role of the case."""
    from ..investigate import checkpoints

    if not qr.COPY_ID_RE.match(copy_id):
        raise ApiError(404, "copy_not_found", "No such copy.")
    with sf() as s:
        c = s.scalar(select(QrCopy).where(QrCopy.copy_id == copy_id))
        if c is None:
            raise ApiError(404, "copy_not_found", "No such copy.")
        v = s.get(DocumentVersion, c.document_version_id)
        doc = s.get(Document, v.document_id)  # type: ignore[union-attr]
        require_member(s, actor, doc.case_id, READ_ROLES)  # type: ignore[union-attr]
        so = s.get(StorageObject, c.storage_object_id)
        key, storage_version, sha = so.object_key, so.version_id, c.pdf_sha256  # type: ignore[union-attr]
        case_id, doc_id, version_id = doc.case_id, doc.id, v.id  # type: ignore[union-attr]
    try:
        data = store.read(key, storage_version)
    except IntegrityError_:
        raise ApiError(409, "copy_changed", "The stored copy failed its integrity check (changed or swapped in storage).") from None
    except StorageError:
        raise ApiError(503, "storage_unavailable", "Storage is not available.") from None
    if hashlib.sha256(data).hexdigest() != sha:
        raise ApiError(409, "copy_changed", "The stored copy does not match its recorded SHA-256.")
    live = live_check(sf, store, ks, settings, version_id)
    with sf() as s, s.begin():
        ev = record(s, "qr_copy.downloaded", actor, case_id=case_id, document_id=doc_id, version_id=version_id,
                    client_ip=ip, details={"copy_id": copy_id, "original_check": live.result})
        s.flush()
        checkpoints.record_live(s, kind="download", version_id=version_id, copy_id=copy_id, live=live, event_id=ev.id)
    return data, f"qr-sealed-copy-{copy_id}.pdf"
