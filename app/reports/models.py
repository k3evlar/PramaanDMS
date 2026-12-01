"""Reports (Phase 26, migration 0018). Append-only for the app role.

One row per report: the manifest, its signature and the stored PDF. `subject` is unique, so there is one forensic
report per verification (FR-36) and one Section 63 draft per document version (FR-37). A report is never updated:
there is no status column. If a status is ever needed it is a new row in a new table, not an UPDATE (an UPDATE on
an insert-only table fails on PostgreSQL only, as it did in Phase 23).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, JSONType, UTCDateTime, utcnow
from .sign import KINDS


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (CheckConstraint(f"kind IN {KINDS}", name="kind"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    report_id: Mapped[str] = mapped_column(String(16), unique=True)  # RP-XXXX-XXXX, printed on every page
    kind: Mapped[str] = mapped_column(String(10))
    subject: Mapped[str] = mapped_column(String(64), unique=True)  # "forensic:<verification id>" or "section63:<version id>"
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), index=True)
    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_versions.id"), index=True)
    verification_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("candidates.id"), nullable=True, index=True)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSONType)
    manifest_sha256: Mapped[str] = mapped_column(String(64))
    signature: Mapped[str] = mapped_column(String(200))  # base64, Ed25519 over the domain-separated manifest
    key_name: Mapped[str] = mapped_column(String(64))
    key_version: Mapped[int] = mapped_column(Integer)
    storage_object_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("storage_objects.id"))
    pdf_sha256: Mapped[str] = mapped_column(String(64))
    generated_by: Mapped[str] = mapped_column(String(64), index=True)
    custody_event_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
