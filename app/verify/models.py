"""Candidate files sent for verification (Phase 8, migration 0005).

A candidate is the copy someone wants checked against one stored version: one PDF or TIFF, or
one image per page. Its files are kept write-once like originals (D113), each with its own
`storage_objects` row, so a stored verdict can always be re-run on the same bytes.
Append-only for the app's database role.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, JSONType, UTCDateTime, utcnow


class Candidate(Base):
    __tablename__ = "candidates"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_versions.id"), index=True)
    # SHA-256 of the file for a one-file candidate; for several images, of their SHA-256s in page order.
    sha256: Mapped[str] = mapped_column(String(64))
    files: Mapped[list[dict[str, Any]]] = mapped_column(JSONType)  # storage_object_id, sha256, media_type, pages
    page_count: Mapped[int] = mapped_column(Integer)
    declared_redacted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
