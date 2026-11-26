"""Check a seal offline (Phase 19). No server, no database, no network.

    python tools/verify_seal.py --record record.json --signature SIG_BASE64 --public-key key.pem
    python tools/verify_seal.py --record record.json --signature SIG_BASE64 --public-key key.pem \
        --token token.b64 --tsa-cert tsa.pem [--root-cert ca.pem]
    python tools/verify_seal.py --seal seal.json --public-key key.pem [--tsa-cert tsa.pem --root-cert ca.pem]

`--seal` is the JSON from GET /documents/{id}/versions/{n}/seal. The public key comes from
GET /seal/public-keys (PEM, or the base64 text). `--token` is the time-stamp token, base64 or DER.
Prints OK or the reason and exits 0 or 1. The record is checked exactly as stored: the signature is
over its canonical JSON (sorted keys, no spaces), so one changed byte fails.
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.seal.record import record_sha256  # noqa: E402
from app.seal.verify import verify_signature, verify_token  # noqa: E402

LOCAL_NOTE = "Note: a time-stamp from the local test TSA is not from a trusted authority."


def read_public_key(text: str) -> bytes:
    """Raw 32-byte Ed25519 key from PEM (SubjectPublicKeyInfo) or base64."""
    from cryptography.hazmat.primitives import serialization

    if "BEGIN PUBLIC KEY" in text:
        return serialization.load_pem_public_key(text.encode()).public_bytes(  # type: ignore[no-any-return,union-attr]
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64decode(text.strip(), validate=True)


def read_token(raw: bytes) -> bytes:
    """A DER token, or its base64 text."""
    if raw[:1] == b"\x30":
        return raw
    return base64.b64decode(raw.strip(), validate=True)


def run(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check a Pramaan seal offline.")
    ap.add_argument("--seal", type=Path, help="JSON from the seal endpoint")
    ap.add_argument("--record", type=Path)
    ap.add_argument("--signature")
    ap.add_argument("--public-key", type=Path, required=True)
    ap.add_argument("--key-version", type=int, default=None, help="default: the version named in the seal, else 1")
    ap.add_argument("--token", type=Path)
    ap.add_argument("--tsa-cert", type=Path)
    ap.add_argument("--root-cert", type=Path)
    a = ap.parse_args(argv)
    try:
        token_text: bytes | None = a.token.read_bytes() if a.token else None
        if a.seal:
            seal = json.loads(a.seal.read_text(encoding="utf-8"))
            record, signature = seal["record"], seal["signature"]
            version = a.key_version or seal.get("key", {}).get("version", 1)
            if token_text is None and seal.get("timestamp", {}).get("token"):
                token_text = seal["timestamp"]["token"].encode()
        else:
            if not (a.record and a.signature):
                print("FAILED: give --seal, or --record and --signature")
                return 1
            record, signature, version = json.loads(a.record.read_text(encoding="utf-8")), a.signature, a.key_version or 1
        key = read_public_key(a.public_key.read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, binascii.Error) as e:
        print(f"FAILED: an input could not be read ({type(e).__name__})")
        return 1

    sig = verify_signature(record, signature, {version: key}, version)
    if not sig.ok:
        print("FAILED: " + "; ".join(sig.reasons))
        return 1
    print(f"signature OK (Ed25519, key version {version}); record SHA-256 {record_sha256(record)}")
    if token_text is None:
        print("no time-stamp token given: signature only")
        return 0
    if not a.tsa_cert:
        print("FAILED: a token needs --tsa-cert")
        return 1
    try:
        token = read_token(token_text)
        res = verify_token(token, record_sha256(record), tsa_cert_pem=a.tsa_cert.read_bytes(),
                           root_pem=a.root_cert.read_bytes() if a.root_cert else None)
    except (OSError, ValueError, binascii.Error):
        print("FAILED: the token or the certificate could not be read")
        return 1
    if not res.ok:
        print("FAILED: " + "; ".join(res.reasons))
        return 1
    print(f"time-stamp OK: {res.gen_time.isoformat() if res.gen_time else '?'} (TSA certificate SHA-256 {res.tsa_cert_sha256})")
    from cryptography import x509

    subject = x509.load_pem_x509_certificate(a.tsa_cert.read_bytes()).subject.rfc4514_string()
    print(f"TSA certificate: {subject}")
    if "LOCAL TEST" in subject:
        print(LOCAL_NOTE)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(run())
