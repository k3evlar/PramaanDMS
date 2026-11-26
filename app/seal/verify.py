"""Check functions for seals (Phase 19). Pure: no database, no network, no OpenBao.

`verify_signature`: the Ed25519 signature over the canonical intake record, with the public key of
the key version that signed it. One changed byte in the record or the signature fails.

`verify_token`: an RFC 3161 time-stamp token. It checks that: the token parses and holds a TSTInfo;
the TSTInfo hash is the SHA-256 we asked about; the signer certificate is the TSA certificate we
trust (matched by issuer and serial); the signed attributes match the TSTInfo; the signature over
the signed attributes verifies with the TSA certificate key; the certificate allows time-stamping
(critical timeStamping extended key usage) and was valid at the time in the token; and, when a root
certificate is given, the TSA certificate was signed by it.

Neither function raises on bad input: each returns a result with the reasons it failed. The
libraries do the cryptography (`cryptography` for signatures, `asn1crypto` to read the DER); nothing
here implements an algorithm.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from asn1crypto import cms
from asn1crypto import tsp as _tsp  # noqa: F401 - importing it registers the tst_info content type
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding
from cryptography.x509.oid import ExtendedKeyUsageOID

from .record import canonical


@dataclass
class Check:
    ok: bool
    reasons: list[str] = field(default_factory=list)


@dataclass
class TokenCheck(Check):
    gen_time: datetime | None = None
    tsa_cert_sha256: str | None = None


def verify_signature(record: dict[str, Any], signature_b64: str, public_keys: dict[int, bytes],
                     key_version: int) -> Check:
    """`public_keys` maps a key version to the raw 32-byte Ed25519 public key."""
    raw = public_keys.get(key_version)
    if raw is None:
        return Check(False, [f"no public key for key version {key_version}"])
    try:
        sig = base64.b64decode(signature_b64, validate=True)
        Ed25519PublicKey.from_public_bytes(raw).verify(sig, canonical(record))
    except (InvalidSignature, ValueError, binascii.Error, TypeError):
        return Check(False, ["the signature does not match the record"])
    return Check(True)


def _hash_for(name: str) -> hashes.HashAlgorithm:
    table: dict[str, Any] = {"sha256": hashes.SHA256, "sha384": hashes.SHA384, "sha512": hashes.SHA512}
    if name not in table:
        raise ValueError(f"unsupported hash {name}")
    return table[name]()  # type: ignore[no-any-return]


def _verify_with_cert(pub: Any, algo: str, sig: bytes, data: bytes, h: hashes.HashAlgorithm) -> None:
    if isinstance(pub, rsa.RSAPublicKey):
        if algo == "rsassa_pss":
            pub.verify(sig, data, padding.PSS(padding.MGF1(h), h.digest_size), h)
        else:
            pub.verify(sig, data, padding.PKCS1v15(), h)
    elif isinstance(pub, ec.EllipticCurvePublicKey):
        pub.verify(sig, data, ec.ECDSA(h))
    else:
        raise ValueError("unsupported key type")


def _issuer_serial_match(cert: x509.Certificate, sid: Any) -> bool:
    if sid.name != "issuer_and_serial_number":
        return False
    return (int(sid.chosen["serial_number"].native) == cert.serial_number
            and sid.chosen["issuer"].dump() == cert.issuer.public_bytes())


def _check_chain(leaf: x509.Certificate, root: x509.Certificate, reasons: list[str]) -> None:
    try:
        if leaf.issuer != root.subject:
            raise ValueError("issuer differs")
        algo = "rsassa_pkcs1v15" if isinstance(root.public_key(), rsa.RSAPublicKey) else "ecdsa"
        _verify_with_cert(root.public_key(), algo, leaf.signature, leaf.tbs_certificate_bytes,
                          leaf.signature_hash_algorithm or hashes.SHA256())
    except (InvalidSignature, ValueError, TypeError):
        reasons.append("the TSA certificate was not signed by the root certificate")


def verify_token(token_der: bytes, record_sha256_hex: str, *, tsa_cert_pem: bytes,
                 root_pem: bytes | None = None) -> TokenCheck:
    reasons: list[str] = []
    try:
        cert = x509.load_pem_x509_certificate(tsa_cert_pem)
        content = cms.ContentInfo.load(token_der)
        if content["content_type"].native != "signed_data":
            return TokenCheck(False, ["the token is not a CMS signed-data object"])
        sd = content["content"]
        if sd["encap_content_info"]["content_type"].native != "tst_info":
            return TokenCheck(False, ["the token does not hold a TSTInfo"])
        econtent_obj = sd["encap_content_info"]["content"]
        econtent: bytes = econtent_obj.contents  # the signed bytes, exactly as in the token
        info = econtent_obj.parsed
        signers = sd["signer_infos"]
        if len(signers) != 1:
            return TokenCheck(False, ["the token must have exactly one signer"])
        signer = signers[0]
    except Exception:  # noqa: BLE001 - any parse failure is a failed check, never a crash
        return TokenCheck(False, ["the token or the certificate could not be read"])
    fp = hashlib.sha256(cert.public_bytes(Encoding.DER)).hexdigest()

    try:
        gen_time: datetime = info["gen_time"].native.astimezone(timezone.utc)
        imprint = info["message_imprint"]
        if imprint["hash_algorithm"]["algorithm"].native != "sha256":
            reasons.append("the token hash algorithm is not SHA-256")
        if imprint["hashed_message"].native != bytes.fromhex(record_sha256_hex):
            reasons.append("the token is for a different record (hash does not match)")

        if not _issuer_serial_match(cert, signer["sid"]):
            reasons.append("the token was not signed by the TSA certificate given")
        else:
            attrs = signer["signed_attrs"]
            if attrs.native is None or len(attrs) == 0:
                reasons.append("the token has no signed attributes")
            else:
                h = _hash_for(signer["digest_algorithm"]["algorithm"].native)
                digest = hashes.Hash(h)
                digest.update(econtent)
                wanted = digest.finalize()
                md = [a["values"][0].native for a in attrs if a["type"].native == "message_digest"]
                if not md or md[0] != wanted:
                    reasons.append("the signed attributes do not match the time-stamp data")
                to_sign = b"\x31" + attrs.dump(force=True)[1:]
                algo = signer["signature_algorithm"].signature_algo
                try:
                    _verify_with_cert(cert.public_key(), algo, signer["signature"].native, to_sign, h)
                except InvalidSignature:
                    reasons.append("the token signature does not verify with the TSA certificate")

        try:
            eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage)
            if ExtendedKeyUsageOID.TIME_STAMPING not in eku.value or not eku.critical:
                reasons.append("the TSA certificate is not limited to time-stamping (critical extension)")
        except x509.ExtensionNotFound:
            reasons.append("the TSA certificate has no extended key usage")
        if not (cert.not_valid_before_utc <= gen_time <= cert.not_valid_after_utc):
            reasons.append("the TSA certificate was not valid at the time in the token")
        if root_pem is not None:
            _check_chain(cert, x509.load_pem_x509_certificate(root_pem), reasons)
    except (ValueError, TypeError, KeyError, IndexError):
        reasons.append("the token could not be checked")
        return TokenCheck(False, reasons, None, fp)
    return TokenCheck(not reasons, reasons, gen_time, fp)
