"""Background processing jobs, OCR results (Phase 6, migration 0003) and field maps (Phase 7, 0004).

A job is identified by (kind, document version, input_key): asking again for the same work on
the same version with the same engine, settings and versions returns the existing job
(idempotent).
OCR results are append-only for the app's database role; jobs can change state but are
never deleted.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..crypto.dbfield import EncryptedJSON
from ..db import Base, JSONType, UTCDateTime, utcnow

JOB_KINDS = ("ocr", "verify")
QUEUED, RUNNING, DONE, FAILED, LOW_QUALITY_INPUT = "queued", "running", "done", "failed", "low_quality_input"
JOB_STATES = (QUEUED, RUNNING, DONE, FAILED, LOW_QUALITY_INPUT)
FINISHED = (DONE, LOW_QUALITY_INPUT)


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    # One job per document version and content key: the same bytes uploaded as two versions get
    # two jobs, so each version finds its own result.
    __table_args__ = (UniqueConstraint("kind", "document_version_id", "input_key", name="job_input"),
                      CheckConstraint(f"kind IN {JOB_KINDS}", name="kind"),
                      CheckConstraint(f"status IN {JOB_STATES}", name="status"))

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(16))
    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_versions.id"), index=True)
    # Verify jobs (Phase 8): the copy being checked against document_version_id.
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("candidates.id"), nullable=True, index=True)
    input_key: Mapped[str] = mapped_column(String(64))  # sha256 of file, engine, settings and versions
    engine: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(24), default=QUEUED)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)  # a fixed, data-free message
    created_by: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class OcrResult(Base):
    __tablename__ = "ocr_results"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("processing_jobs.id"), unique=True)
    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_versions.id"), index=True)
    engine: Mapped[str] = mapped_column(String(32))
    engine_version: Mapped[str] = mapped_column(String(200))
    schema_version: Mapped[str] = mapped_column(String(8))
    status: Mapped[str] = mapped_column(String(24))  # ok or low_quality_input
    page_count: Mapped[int] = mapped_column(Integer)
    word_count: Mapped[int] = mapped_column(Integer)
    derived_keys: Mapped[list[str]] = mapped_column(JSONType)  # cleaned page images in the derived bucket
    record: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON("ocr_results"))  # run_ocr output; encrypted (Phase 18)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class FieldMap(Base):
    """Critical fields and narrative entities of one OCR result, with HMAC fingerprints (Phase 7,
    migration 0004). Append-only for the app role. Field values are stored as read, like the OCR
    text; Phase 18 encrypts both (threat T15)."""

    __tablename__ = "field_maps"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("processing_jobs.id"), unique=True)
    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_versions.id"), index=True)
    doc_type: Mapped[str | None] = mapped_column(String(16), nullable=True)  # None: not recognised
    extractor_version: Mapped[str] = mapped_column(String(8))
    rules_version: Mapped[str] = mapped_column(String(8))
    fingerprint_version: Mapped[str] = mapped_column(String(8))
    key_id: Mapped[str] = mapped_column(String(32))  # which field key made the fingerprints
    field_count: Mapped[int] = mapped_column(Integer)
    entity_count: Mapped[int] = mapped_column(Integer)
    flags: Mapped[list[str]] = mapped_column(JSONType)  # homoglyph, zero_width_removed, ...
    record: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON("field_maps"))  # fields.extract output; encrypted (Phase 18)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
