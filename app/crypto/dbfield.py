"""Encrypted JSON columns for document content kept in the database (Phase 18, threat T15).

OCR text, extracted field values and fingerprint records repeat what is in the document. With
encryption on, each such row is stored as `{"_enc": "PRMENC1", "v": <base64 envelope>}`: its own
256-bit data key, AES-256-GCM, the data key wrapped by the KEK in OpenBao, and associated data
naming the table, so a value copied into another table does not open. A database dump then shows
no document content. The column type stays JSON (no migration); with encryption off (tests, or
rows written before Phase 18) values pass through as plain JSON and are read as they are.

Binding is per table, not per row: an encrypted value copied into another row of the same table
still opens. Someone who can write to the database directly can do that, which the transparency log
(Phase 20) is there to detect; the stored files themselves are bound to their exact location.

The key service is set once per process (`set_key_service`) by the API and the worker. These rows
keep the KEK version they were written with: a rotation re-wraps the keys of stored files, not of
database rows, so old KEK versions must stay available for decryption (docs/KEY_MANAGEMENT.md).
Each use is recorded by OpenBao's audit log.
"""

from __future__ import annotations

import base64
import json
import os
from typing import Any

from sqlalchemy.types import TypeDecorator

from ..db import JSONType
from ..evidence.storage import StorageError
from . import envelope

MARK = "PRMENC1"
_state: dict[str, Any] = {"ks": None, "allow_plain": False}


def set_key_service(ks: Any, *, allow_plain_rows: bool = False) -> None:
    """Turn encryption of content columns on (a key service) or off (None) for this process. With
    encryption on, a row without the encryption mark is refused, unless `allow_plain_rows` is set
    for a deployment that still has rows written before Phase 18 (PRAMAAN_ALLOW_PLAIN_CONTENT_ROWS)."""
    _state["ks"] = ks
    _state["allow_plain"] = allow_plain_rows


def key_service() -> Any:
    return _state["ks"]


class EncryptedJSON(TypeDecorator[Any]):
    impl = JSONType
    cache_ok = True

    def __init__(self, table: str) -> None:
        super().__init__()
        self.table = table

    def _assoc(self) -> bytes:
        return f"pramaan-db-json:{self.table}".encode()

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        ks = _state["ks"]
        if ks is None or value is None:
            return value
        dek = os.urandom(32)
        wrapped, version = ks.wrap(dek)
        blob = envelope.seal(json.dumps(value, ensure_ascii=False).encode(), dek, wrapped=wrapped,
                             kek=ks.kek_name, kek_version=version, assoc=self._assoc())
        return {"_enc": MARK, "v": base64.b64encode(blob).decode()}

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        if not (isinstance(value, dict) and value.get("_enc") == MARK):
            if value is None or _state["ks"] is None or _state["allow_plain"]:
                return value  # plain JSON: encryption off, or rows written before Phase 18 allowed
            # Encryption is on and this row is plain: written behind the app's back (review finding 2).
            raise envelope.IntegrityError_(f"{self.table}: a plain row where an encrypted one was expected")
        ks = _state["ks"]
        if ks is None:
            raise StorageError(f"{self.table}: encrypted row but no key service in this process")
        blob = base64.b64decode(value["v"])
        header, _ = envelope.parse(blob)
        return json.loads(envelope.open_blob(blob, ks.unwrap(header.wrapped), self._assoc()))
