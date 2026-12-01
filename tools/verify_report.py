"""Check a signed report offline (Phase 26). No server, no database, no network.

    python tools/verify_report.py --pdf report.pdf --report report.json --public-keys keys.json
    python tools/verify_report.py --pdf report.pdf --report report.json --public-key key.pem

`--pdf` is the file from GET /reports/{id}/download. `--report` is the JSON from GET /reports/{id}: it holds the
manifest and the signature. The public key comes from GET /seal/public-keys (save its JSON as `--public-keys`; the
key version the manifest names is used), or as one PEM or base64 key with `--public-key` (then `--key-version` names
its version, default: the version in the manifest).

The check: the SHA-256 of the PDF equals the one in the manifest, and the signature is a good Ed25519 signature,
by the key version named in the manifest, over the domain text "pramaan-report-v1", a new line and the canonical
manifest. One changed byte in the PDF or in the manifest fails. Prints OK or the reasons and exits 0 or 1.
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

from app.reports.sign import check_report  # noqa: E402

LOCAL_NOTE = "Note: the report was signed with the key of this system. A signature supports the checking of the report. It is not a legal finding."


def read_public_key(text: str) -> bytes:
    """Raw 32-byte Ed25519 key from PEM (SubjectPublicKeyInfo) or base64."""
    from cryptography.hazmat.primitives import serialization

    if "BEGIN PUBLIC KEY" in text:
        return serialization.load_pem_public_key(text.encode()).public_bytes(  # type: ignore[no-any-return,union-attr]
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return base64.b64decode(text.strip(), validate=True)


def keys_from_json(doc: dict) -> dict[int, bytes]:  # type: ignore[type-arg]
    """{version: raw key} from the JSON of GET /seal/public-keys."""
    return {int(v["version"]): base64.b64decode(v["public_key_base64"], validate=True)
            for v in doc["seal_key"]["versions"]}


def run(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check a Pramaan report offline.")
    ap.add_argument("--pdf", type=Path, required=True)
    ap.add_argument("--report", type=Path, required=True, help="JSON from GET /reports/{id}")
    ap.add_argument("--public-keys", type=Path, help="JSON from GET /seal/public-keys")
    ap.add_argument("--public-key", type=Path, help="one key, PEM or base64")
    ap.add_argument("--key-version", type=int, default=None)
    a = ap.parse_args(argv)
    try:
        pdf = a.pdf.read_bytes()
        rep = json.loads(a.report.read_text(encoding="utf-8"))
        manifest, signature = rep["manifest"], rep["signature"]
        if a.public_keys:
            keys = keys_from_json(json.loads(a.public_keys.read_text(encoding="utf-8")))
        elif a.public_key:
            keys = {a.key_version or manifest["key_version"]: read_public_key(a.public_key.read_text(encoding="utf-8"))}
        else:
            print("FAILED: give --public-keys or --public-key")
            return 1
    except (OSError, ValueError, KeyError, TypeError, binascii.Error) as e:
        print(f"FAILED: an input could not be read ({type(e).__name__})")
        return 1
    res = check_report(manifest, pdf, signature, keys)
    if not res.ok:
        print("FAILED: " + "; ".join(res.reasons))
        return 1
    print(f"PDF SHA-256 matches the manifest ({manifest['pdf_sha256']})")
    print(f"signature OK (Ed25519, key {manifest['key_name']} version {manifest['key_version']})")
    print(f"report {manifest['report_id']} ({manifest['kind']}), document {manifest['document_id']}, "
          f"version {manifest['version_no']}, made {manifest['generated_at']} by {manifest['generated_by']}")
    print(LOCAL_NOTE)
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(run())
