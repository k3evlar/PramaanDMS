"""The intake record that is signed (Phase 19).

It holds IDs, the plaintext SHA-256, sizes and storage references only, never document content.
The signed bytes are the canonical JSON (sorted keys, no spaces, UTF-8, the same rule as the
model registry), so anyone can rebuild them from the stored record.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

SCHEMA = "pramaan.intake-seal.v1"


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def record_sha256(record: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(record)).hexdigest()


def build_record(*, document_id: str, version_id: str, version_no: int, case_id: str, sha256: str, size_bytes: int,
                 media_type: str, uploader: str, uploaded_at: str, bucket: str, object_key: str,
                 storage_version: str) -> dict[str, Any]:
    return {"schema": SCHEMA, "document_id": document_id, "version_id": version_id, "version_no": version_no,
            "case_id": case_id, "sha256": sha256, "size_bytes": size_bytes, "media_type": media_type,
            "uploader": uploader, "uploaded_at": uploaded_at,
            "storage": {"bucket": bucket, "object_key": object_key, "version_id": storage_version}}
