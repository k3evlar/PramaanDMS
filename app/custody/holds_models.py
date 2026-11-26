"""Legal hold and archive tables (Phase 21). All three are append-only for the app role (migration 0014).

legal_holds: one row per hold placed. A hold is active while it has no row in legal_hold_releases.
legal_hold_releases: one row per release. It points at the approved two-person request that allowed it.
archive_records: one row per archived document (unique on the document). There is no un-archive in
this version. Nothing here is ever updated or deleted.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, UTCDateTime, utcnow


class LegalHold(Base):
    __tablename__ = "legal_holds"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), index=True)
    placed_by: Mapped[str] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(String(500))
    placed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class LegalHoldRelease(Base):
    __tablename__ = "legal_hold_releases"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    hold_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("legal_holds.id"), unique=True)
    approval_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("approval_requests.id"))
    released_by: Mapped[str] = mapped_column(String(64))
    released_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class ArchiveRecord(Base):
    __tablename__ = "archive_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), unique=True)
    approval_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("approval_requests.id"))
    archived_by: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(String(500))
    archived_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
