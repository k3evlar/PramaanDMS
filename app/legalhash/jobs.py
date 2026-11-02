"""OCR job requests and status (API side, Phase 6). Imports no image or OCR library.

request_ocr creates a job (or returns the existing one for the same version, engine and
settings), then hands its id to `enqueue` AFTER the database commit, so the worker never
sees a job that does not exist yet. The work itself runs in the worker (ocr_task.py); the
API never waits for it.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import READ_ROLES, UPLOAD_ROLES, Actor
from ..cases.service import require_member
from ..custody.events import record
from ..errors import ApiError
from ..evidence.models import Document, DocumentVersion
from .models import FAILED, QUEUED, FieldMap, OcrResult, ProcessingJob
from .ocr_config import PreprocessConfig, ocr_input_key

Enqueue = Callable[[uuid.UUID], None]


@dataclass(frozen=True)
class JobView:
    id: uuid.UUID
    kind: str
    document_version_id: uuid.UUID
    engine: str
    status: str
    attempts: int
    error: str | None
    created_by: str
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    queued_now: bool = False  # this request put the job on the queue

    @classmethod
    def of(cls, j: ProcessingJob, queued_now: bool = False) -> "JobView":
        return cls(j.id, j.kind, j.document_version_id, j.engine, j.status, j.attempts, j.error, j.created_by,
                   j.created_at, j.started_at, j.finished_at, queued_now)


def _version(s: Session, document_id: uuid.UUID, version_no: int) -> tuple[Document, DocumentVersion]:
    doc = s.get(Document, document_id)
    if doc is None:
        raise ApiError(404, "document_not_found", "No such document.")
    v = s.scalar(select(DocumentVersion).where(DocumentVersion.document_id == document_id,
                                               DocumentVersion.version_no == version_no))
    return doc, v  # type: ignore[return-value]


def request_ocr(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID, version_no: int, engine: str,
                enqueue: Enqueue, client_ip: str | None) -> JobView:
    for attempt in (1, 2):  # a second try covers two identical requests racing to create the job
        try:
            with sf() as s, s.begin():
                doc, v = _version(s, document_id, version_no)
                require_member(s, actor, doc.case_id, UPLOAD_ROLES)
                if v is None:
                    raise ApiError(404, "version_not_found", "No such version.")
                key = ocr_input_key(v.sha256, engine, PreprocessConfig())
                job = s.scalar(select(ProcessingJob).where(ProcessingJob.kind == "ocr",
                                                           ProcessingJob.document_version_id == v.id,
                                                           ProcessingJob.input_key == key))
                queue = False
                if job is None:
                    job = ProcessingJob(kind="ocr", document_version_id=v.id, input_key=key, engine=engine,
                                        status=QUEUED, attempts=0, created_by=actor.user_id)
                    s.add(job)
                    queue = True
                elif job.status == FAILED:
                    job.status, job.error = QUEUED, None  # a new request retries a failed job
                    queue = True
                record(s, "ocr.requested", actor, case_id=doc.case_id, document_id=doc.id, client_ip=client_ip,
                       details={"version_no": version_no, "engine": engine, "queued": queue})
                s.flush()
                view = JobView.of(job, queue)
            break
        except IntegrityError:
            if attempt == 2:
                raise
    if view.queued_now:
        enqueue(view.id)
    return view


def _job_for_reader(s: Session, actor: Actor, job_id: uuid.UUID) -> ProcessingJob:
    job = s.get(ProcessingJob, job_id)
    if job is None or job.kind != "ocr":  # verify jobs are read through /verifications (Phase 8)
        raise ApiError(404, "job_not_found", "No such job.")
    v = s.get(DocumentVersion, job.document_version_id)
    doc = s.get(Document, v.document_id)  # type: ignore[union-attr]
    require_member(s, actor, doc.case_id, READ_ROLES)  # type: ignore[union-attr]
    return job


def get_job(sf: sessionmaker[Session], actor: Actor, job_id: uuid.UUID) -> tuple[JobView, dict[str, Any] | None]:
    with sf() as s:
        job = _job_for_reader(s, actor, job_id)
        res = s.scalar(select(OcrResult).where(OcrResult.job_id == job.id))
        fm = s.scalar(select(FieldMap).where(FieldMap.job_id == job.id))
        summary = None if res is None else {
            "engine": res.engine, "engine_version": res.engine_version, "schema_version": res.schema_version,
            "status": res.status, "page_count": res.page_count, "word_count": res.word_count,
            "low_quality_pages": res.record.get("low_quality_pages", []),
            "field_map": None if fm is None else {
                "doc_type": fm.doc_type, "field_count": fm.field_count, "entity_count": fm.entity_count,
                "flags": fm.flags, "extractor_version": fm.extractor_version, "rules_version": fm.rules_version},
        }
        return JobView.of(job), summary


def get_fields(sf: sessionmaker[Session], actor: Actor, job_id: uuid.UUID) -> dict[str, Any]:
    """The field map of a finished job (Phase 7): values, boxes, flags and fingerprints."""
    with sf() as s:
        job = _job_for_reader(s, actor, job_id)
        fm = s.scalar(select(FieldMap).where(FieldMap.job_id == job.id))
        if fm is None:
            raise ApiError(409, "fields_not_ready", f"The job is {job.status}; no field map yet.")
        return fm.record


def list_jobs(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID) -> list[tuple[JobView, int]]:
    """OCR jobs of every version of a document, newest first, with each job's version number.
    Verify jobs (Phase 8) share the table but are not listed: the web UI takes the newest job of a
    version as its reading."""
    with sf() as s:
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        require_member(s, actor, doc.case_id, READ_ROLES)
        rows = s.execute(select(ProcessingJob, DocumentVersion.version_no)
                         .join(DocumentVersion, DocumentVersion.id == ProcessingJob.document_version_id)
                         .where(DocumentVersion.document_id == document_id, ProcessingJob.kind == "ocr")
                         .order_by(ProcessingJob.created_at.desc())).all()
        return [(JobView.of(j), n) for j, n in rows]


def get_result(sf: sessionmaker[Session], actor: Actor, job_id: uuid.UUID) -> dict[str, Any]:
    with sf() as s:
        job = _job_for_reader(s, actor, job_id)
        res = s.scalar(select(OcrResult).where(OcrResult.job_id == job.id))
        if res is None:
            raise ApiError(409, "result_not_ready", f"The job is {job.status}; no result yet.")
        return res.record
