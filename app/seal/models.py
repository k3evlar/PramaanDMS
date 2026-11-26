"""Seals and their time-stamps (Phase 19). Both tables are append-only for the app role.

seals: one row per stored document version: the canonical intake record, its SHA-256, the Ed25519
signature from the Transit key `pramaan-seal`, and which key version signed it.

seal_timestamps: one row per time-stamp attempt (status stamped or failed). A seal with no
`stamped` row is "timestamp pending". Rows are never updated: a retry adds a row.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Identity, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, JSONType, UTCDateTime, utcnow

STAMPED, FAILED = "stamped", "failed"


class Seal(Base):
    __tablename__ = "seals"
    __table_args__ = (UniqueConstraint("document_version_id", name="seal_document_version"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_versions.id"))
    record: Mapped[dict] = mapped_column(JSONType)  # type: ignore[type-arg]
    record_sha256: Mapped[str] = mapped_column(String(64), index=True)
    signature: Mapped[str] = mapped_column(String(200))  # base64
    algorithm: Mapped[str] = mapped_column(String(16))
    key_name: Mapped[str] = mapped_column(String(64))
    key_version: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class SealTimestamp(Base):
    __tablename__ = "seal_timestamps"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), Identity(always=False),
                                    primary_key=True)
    seal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("seals.id"), index=True)
    status: Mapped[str] = mapped_column(String(8))  # stamped, failed
    tsa_name: Mapped[str] = mapped_column(String(200))
    tsa_url: Mapped[str] = mapped_column(String(300))
    token: Mapped[str | None] = mapped_column(Text, nullable=True)  # DER, base64
    gen_time: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    tsa_cert_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
