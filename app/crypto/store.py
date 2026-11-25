"""Encrypting wrappers around the object stores (Phase 18).

`EncryptingObjectStore` wraps the write-once originals store (originals and verify copies);
`EncryptingDerivedStore` wraps the derived store (cleaned page images, which show the same content).
Both keep the plain stores' interfaces, so callers do not change: callers still give and receive
plaintext, and the database still records the plaintext SHA-256 (the evidence hash taken at intake).

Every stored object gets a fresh 256-bit data key; the data key is wrapped by the KEK in OpenBao
and recorded in `object_keys`; every wrap and unwrap is recorded in `key_usage`. Reads fail closed:
an object that does not decrypt, or a key service that does not answer, is an error, never a
fallback to plaintext. The one exception is an object stored before Phase 18 (no encryption header
and no key row): it is returned as stored and the read is recorded as `plaintext` in `key_usage`,
so the migration (app/crypto/migrate.py) can be checked as complete.
"""

from __future__ import annotations

import hashlib
import io
import os
from datetime import datetime
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..evidence.storage import ObjectStore, StoredObject, b64
from . import envelope
from .keys import KeyService
from .models import KeyUsage, ObjectKey

UNVERSIONED = "-"


class KeyLog:
    """Writes key_usage rows in their own short transaction (a failure to log blocks the use)."""

    def __init__(self, sf: sessionmaker[Session]) -> None:
        self.sf = sf

    def record(self, operation: str, key_name: str, key_version: int | None, purpose: str, *,
               bucket: str | None = None, object_key: str | None = None, actor: str | None = None) -> None:
        with self.sf() as s, s.begin():
            s.add(KeyUsage(operation=operation, key_name=key_name, key_version=key_version, purpose=purpose,
                           bucket=bucket, object_key=object_key, actor=actor))


def latest_key_row(s: Session, bucket: str, ref_key: str, version_id: str) -> ObjectKey | None:
    return s.scalar(select(ObjectKey).where(ObjectKey.bucket == bucket, ObjectKey.object_key == ref_key,
                                            ObjectKey.version_id == version_id)
                    .order_by(ObjectKey.created_at.desc(), ObjectKey.kek_version.desc()).limit(1))


class _Envelope:
    def __init__(self, ks: KeyService, sf: sessionmaker[Session], log: KeyLog) -> None:
        self.ks, self.sf, self.log = ks, sf, log

    def encrypt(self, data: bytes, bucket: str, ref_key: str, purpose: str) -> tuple[bytes, str, int]:
        dek = os.urandom(32)
        wrapped, version = self.ks.wrap(dek)
        self.log.record("wrap", self.ks.kek_name, version, purpose, bucket=bucket, object_key=ref_key)
        blob = envelope.seal(data, dek, wrapped=wrapped, kek=self.ks.kek_name, kek_version=version,
                             assoc=envelope.aad(bucket, ref_key))
        return blob, wrapped, version

    def record_key(self, *, bucket: str, ref_key: str, version_id: str, stored_key: str, stored_version: str,
                   wrapped: str, version: int, blob: bytes, reason: str) -> None:
        with self.sf() as s, s.begin():
            s.add(ObjectKey(bucket=bucket, object_key=ref_key, version_id=version_id, stored_key=stored_key,
                            stored_version=stored_version, wrapped_key=wrapped, kek_name=self.ks.kek_name,
                            kek_version=version, alg=envelope.ALG,
                            ciphertext_sha256=hashlib.sha256(blob).hexdigest(), ciphertext_size=len(blob),
                            reason=reason))

    def decrypt(self, blob: bytes, wrapped: str, bucket: str, ref_key: str, purpose: str) -> bytes:
        dek = self.ks.unwrap(wrapped)
        from .keys import wrapped_version

        self.log.record("unwrap", self.ks.kek_name, wrapped_version(wrapped), purpose, bucket=bucket, object_key=ref_key)
        return envelope.open_blob(blob, dek, envelope.aad(bucket, ref_key))


class EncryptingObjectStore:
    """The originals store, encrypting on the way in and decrypting on the way out."""

    def __init__(self, inner: ObjectStore, ks: KeyService, sf: sessionmaker[Session]) -> None:
        self.inner, self.bucket = inner, inner.bucket
        self._env = _Envelope(ks, sf, KeyLog(sf))
        self.sf = sf

    def put_original(self, key: str, fp: BinaryIO, *, size: int, sha256: str, md5_b64: str,
                     media_type: str, retain_until: datetime) -> StoredObject:
        fp.seek(0)
        data = fp.read()
        if len(data) != size or hashlib.sha256(data).hexdigest() != sha256:
            from ..evidence.storage import StorageError

            raise StorageError("content does not match its length or SHA-256")
        blob, wrapped, version = self._env.encrypt(data, self.bucket, key, "store")
        obj = self.inner.put_original(
            key, io.BytesIO(blob), size=len(blob), sha256=hashlib.sha256(blob).hexdigest(),
            md5_b64=b64(hashlib.md5(blob, usedforsecurity=False).digest()),
            media_type="application/octet-stream", retain_until=retain_until)
        try:
            self._env.record_key(bucket=self.bucket, ref_key=key, version_id=obj.version_id, stored_key=key,
                                 stored_version=obj.version_id, wrapped=wrapped, version=version, blob=blob,
                                 reason="stored")
        except Exception:  # noqa: BLE001 - the object is stored and locked; its header still opens it
            import logging

            logging.getLogger("pramaan.crypto").exception("key row not recorded", extra={"object_key": key})
        # Callers record the plaintext hash and size: the evidence as received.
        return StoredObject(obj.bucket, obj.key, obj.version_id, sha256, size, obj.lock_mode, obj.retain_until)

    def read(self, key: str, version_id: str) -> bytes:
        with self.sf() as s:
            row = latest_key_row(s, self.bucket, key, version_id)
            stored = (row.stored_key, row.stored_version, row.wrapped_key) if row is not None else None
        if stored is not None:
            blob = self.inner.read(stored[0], stored[1])
            return self._env.decrypt(blob, stored[2], self.bucket, key, "read")
        blob = self.inner.read(key, version_id)
        if envelope.is_encrypted(blob):
            header, _ = envelope.parse(blob)  # no row (database restored without it): use the header's wrapping
            return self._env.decrypt(blob, header.wrapped, self.bucket, key, "read")
        self._env.log.record("plaintext", self._env.ks.kek_name, None, "read_legacy", bucket=self.bucket, object_key=key)
        return blob


class EncryptingDerivedStore:
    """The derived store (cleaned page images), encrypted the same way. Unversioned: the latest key
    row for a key belongs to the latest write."""

    def __init__(self, inner, ks: KeyService, sf: sessionmaker[Session]) -> None:  # type: ignore[no-untyped-def]
        self.inner, self.bucket = inner, inner.bucket
        self._env = _Envelope(ks, sf, KeyLog(sf))
        self.sf = sf

    def put(self, key: str, data: bytes, content_type: str) -> None:
        blob, wrapped, version = self._env.encrypt(data, self.bucket, key, "store_derived")
        self.inner.put(key, blob, "application/octet-stream")
        self._env.record_key(bucket=self.bucket, ref_key=key, version_id=UNVERSIONED, stored_key=key,
                             stored_version=UNVERSIONED, wrapped=wrapped, version=version, blob=blob, reason="stored")

    def read(self, key: str) -> bytes:
        blob = self.inner.read(key)
        with self.sf() as s:
            row = latest_key_row(s, self.bucket, key, UNVERSIONED)
            row_wrapped = row.wrapped_key if row is not None else None
        if not envelope.is_encrypted(blob):
            if row_wrapped is not None:  # written encrypted, now plain: replaced in storage (review finding 3)
                raise envelope.IntegrityError_("a page image written encrypted is now plain")
            self._env.log.record("plaintext", self._env.ks.kek_name, None, "read_legacy", bucket=self.bucket,
                                 object_key=key)
            return blob
        header_wrapped = envelope.parse(blob)[0].wrapped
        try:
            return self._env.decrypt(blob, row_wrapped or header_wrapped, self.bucket, key, "read_derived")
        except envelope.IntegrityError_:
            # The image was re-written while a rotation re-wrapped the previous one (review finding 4):
            # the object's own header holds the right wrapping. A real change still fails here.
            if row_wrapped is None or row_wrapped == header_wrapped:
                raise
            return self._env.decrypt(blob, header_wrapped, self.bucket, key, "read_derived")
