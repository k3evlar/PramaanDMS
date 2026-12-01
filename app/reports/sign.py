"""The manifest of a report and its signature (Phase 26, D199).

A report is a PDF plus a manifest. The manifest is canonical JSON (sorted keys, no spaces, UTF-8, the same rule as
the intake seal). It is signed with Ed25519 by the Transit key `pramaan-seal`, over a message that starts with its
own domain text, so a report signature can never be read as a seal signature or a QR signature, and the other way
round:

    b"pramaan-report-v1" + a new line + the canonical manifest bytes

The manifest holds the SHA-256 of the PDF, so one changed byte in the PDF or in the manifest fails the check.
This module has no database and no network: the server check, the offline tool and the tests all use it.
"""

from __future__ import annotations

import base64
import hashlib
import re
import secrets
from dataclasses import dataclass, field
from typing import Any

from ..seal.record import canonical

DOMAIN = b"pramaan-report-v1\n"
SCHEMA = "pramaan.report-manifest.v1"
KINDS = ("forensic", "section63")
ID_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"  # no 0, O, 1, I
REPORT_ID_RE = re.compile(r"^RP-[23456789A-HJ-NP-Z]{4}-[23456789A-HJ-NP-Z]{4}$")
MANIFEST_KEYS = ("schema", "report_id", "kind", "document_id", "version_no", "verification_id", "pdf_sha256",
                 "generated_at", "generated_by", "key_name", "key_version", "code_commit")


def new_report_id() -> str:
    def pick() -> str:
        return "".join(secrets.choice(ID_ALPHABET) for _ in range(4))
    return f"RP-{pick()}-{pick()}"


def build_manifest(*, report_id: str, kind: str, document_id: str, version_no: int, verification_id: str | None,
                   pdf_sha256: str, generated_at: str, generated_by: str, key_name: str, key_version: int,
                   code_commit: str) -> dict[str, Any]:
    return {"schema": SCHEMA, "report_id": report_id, "kind": kind, "document_id": document_id,
            "version_no": version_no, "verification_id": verification_id, "pdf_sha256": pdf_sha256,
            "generated_at": generated_at, "generated_by": generated_by, "key_name": key_name,
            "key_version": key_version, "code_commit": code_commit}


def signed_message(manifest: dict[str, Any]) -> bytes:
    return DOMAIN + canonical(manifest)


def manifest_sha256(manifest: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(manifest)).hexdigest()


@dataclass
class ReportCheck:
    ok: bool
    reasons: list[str] = field(default_factory=list)
    pdf_hash_ok: bool = False
    signature_ok: bool = False


def check_report(manifest: dict[str, Any], pdf: bytes, signature_b64: str, public_keys: dict[int, bytes]) -> ReportCheck:
    """True only if the manifest has the expected shape, names the SHA-256 of these PDF bytes, and the key version it
    names signed it. Every reason found is listed."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    reasons: list[str] = []
    if not isinstance(manifest, dict) or set(manifest) != set(MANIFEST_KEYS) or manifest.get("schema") != SCHEMA:
        return ReportCheck(False, ["the manifest does not have the expected shape"])
    pdf_ok = hashlib.sha256(pdf).hexdigest() == manifest["pdf_sha256"]
    if not pdf_ok:
        reasons.append("the PDF does not match the SHA-256 in the manifest")
    sig_ok = False
    raw = public_keys.get(manifest["key_version"]) if isinstance(manifest["key_version"], int) else None
    if raw is None:
        reasons.append("the public key of this key version is not known")
    else:
        try:
            Ed25519PublicKey.from_public_bytes(raw).verify(base64.b64decode(signature_b64, validate=True),
                                                           signed_message(manifest))
            sig_ok = True
        except (InvalidSignature, ValueError):
            reasons.append("the signature does not match the manifest")
    return ReportCheck(pdf_ok and sig_ok, reasons, pdf_ok, sig_ok)
