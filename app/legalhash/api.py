"""OCR endpoints (Phase 6). The API only queues work; the worker runs it.

POST /documents/{document_id}/versions/{version_no}/ocr   202 with the job (new or existing)
GET  /documents/{document_id}/ocr-jobs                     the document's jobs, newest first
GET  /ocr-jobs/{job_id}                                    status, error, result summary
GET  /ocr-jobs/{job_id}/result                             full OCR output (409 until finished)
GET  /ocr-jobs/{job_id}/fields                             field map, Phase 7 (409 until made)
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import Actor, current_actor
from ..deps import client_ip, session_factory
from . import jobs

router = APIRouter(tags=["ocr"])
ActorDep = Annotated[Actor, Depends(current_actor)]
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]


class JobOut(BaseModel):
    job_id: uuid.UUID
    kind: str
    document_version_id: uuid.UUID
    engine: str
    status: str  # queued, running, done, failed, low_quality_input
    attempts: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    result: dict[str, Any] | None = None
    version_no: int | None = None


def _out(v: jobs.JobView, summary: dict[str, Any] | None = None) -> JobOut:
    return JobOut(job_id=v.id, kind=v.kind, document_version_id=v.document_version_id, engine=v.engine,
                  status=v.status, attempts=v.attempts, error=v.error, created_at=v.created_at,
                  started_at=v.started_at, finished_at=v.finished_at, result=summary)


@router.post("/documents/{document_id}/versions/{version_no}/ocr", status_code=202)
def request_ocr(document_id: uuid.UUID, version_no: int, request: Request, actor: ActorDep,
                sf: SessionsDep) -> JobOut:
    view = jobs.request_ocr(sf, actor, document_id, version_no, request.app.state.settings.ocr_engine,
                            request.app.state.enqueue_ocr, client_ip(request))
    return _out(view)


@router.get("/documents/{document_id}/ocr-jobs")
def list_jobs(document_id: uuid.UUID, actor: ActorDep, sf: SessionsDep) -> list[JobOut]:
    return [_out(v).model_copy(update={"version_no": n}) for v, n in jobs.list_jobs(sf, actor, document_id)]


@router.get("/ocr-jobs/{job_id}")
def get_job(job_id: uuid.UUID, actor: ActorDep, sf: SessionsDep) -> JobOut:
    view, summary = jobs.get_job(sf, actor, job_id)
    return _out(view, summary)


@router.get("/ocr-jobs/{job_id}/result")
def get_result(job_id: uuid.UUID, actor: ActorDep, sf: SessionsDep) -> dict[str, Any]:
    return jobs.get_result(sf, actor, job_id)


@router.get("/ocr-jobs/{job_id}/fields")
def get_fields(job_id: uuid.UUID, actor: ActorDep, sf: SessionsDep) -> dict[str, Any]:
    return jobs.get_fields(sf, actor, job_id)
