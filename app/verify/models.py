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

from ..crypto.dbfield import EncryptedJSON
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


class CandidateFieldMap(Base):
    """The copy's field map from one verify job (Phase 9, migration 0006): the same output as an
    original's field map (fields.extract), so the change view can show what the copy says next to
    what the original says. The verdict record itself stays free of values. Not made for a copy
    that is not compared (redacted). Append-only for the app role; Phase 18 encrypts it with the
    other OCR text (threat T15)."""

    __tablename__ = "candidate_field_maps"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("processing_jobs.id"), unique=True)
    candidate_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("candidates.id"), index=True)
    key_id: Mapped[str] = mapped_column(String(32))
    record: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON("candidate_field_maps"))  # encrypted (Phase 18)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
