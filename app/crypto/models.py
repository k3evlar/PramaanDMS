"""Wrapped data keys and the key-use log (Phase 18).

object_keys: one row per encrypted stored object, holding its data key wrapped by the KEK. A
rotation adds a new row with the key re-wrapped under the new KEK version; the latest row for an
object is the one used. Rows are never changed or deleted (the app role may only add them).
The stored location can differ from the reference location: the migration of files stored before
Phase 18 writes the encrypted copy under a new key, and the row points from the old reference to it.

key_usage: every wrap, unwrap and re-wrap of a stored file's data key, every KEK rotation and every
read of a legacy plaintext file, append-only. Key uses for encrypted database rows and the reads of
named secrets at start-up are recorded by OpenBao's audit log only.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Identity, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, UTCDateTime, utcnow


class ObjectKey(Base):
    __tablename__ = "object_keys"
    __table_args__ = (Index("ix_object_keys_ref", "bucket", "object_key", "version_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    # The reference the rest of the app uses (storage_objects, or a derived image key; "-" = unversioned)
    bucket: Mapped[str] = mapped_column(String(63))
    object_key: Mapped[str] = mapped_column(String(512))
    version_id: Mapped[str] = mapped_column(String(128))
    # Where the ciphertext is
    stored_key: Mapped[str] = mapped_column(String(512))
    stored_version: Mapped[str] = mapped_column(String(128))
    wrapped_key: Mapped[str] = mapped_column(String(512))
    kek_name: Mapped[str] = mapped_column(String(64))
    kek_version: Mapped[int] = mapped_column(Integer)
    alg: Mapped[str] = mapped_column(String(16))
    ciphertext_sha256: Mapped[str] = mapped_column(String(64))
    ciphertext_size: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(String(16))  # stored, rotated, migrated
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class KeyUsage(Base):
    __tablename__ = "key_usage"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), Identity(always=False),
                                    primary_key=True)
    operation: Mapped[str] = mapped_column(String(16), index=True)  # wrap, unwrap, rewrap, rotate, secret, plaintext
    key_name: Mapped[str] = mapped_column(String(64))
    key_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bucket: Mapped[str | None] = mapped_column(String(63), nullable=True)
    object_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    purpose: Mapped[str] = mapped_column(String(32))
    actor: Mapped[str | None] = mapped_column(String(64), nullable=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
