"""Verify endpoints (Phase 8). The API checks, stores and queues; the worker compares.

POST /documents/{document_id}/versions/{version_no}/verify   202 (or 201 when settled at once)
GET  /documents/{document_id}/verifications                   the document's verifications
GET  /verifications/{verification_id}                         status, verdict and re-runs
POST /verifications/{verification_id}/rerun                   run it again (FR-23)
GET  /verifications/{verification_id}/values                  old and new text of each change
GET  /verifications/{verification_id}/pages/{page_no}         a page of the copy (PNG)

The verdict record schema is described in docs/VERIFY_API.md.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import Actor, current_actor
from ..deps import client_ip, object_store, session_factory
from ..evidence.pages import preview_response
from ..evidence.storage import ObjectStore
from . import service

router = APIRouter(tags=["verify"])
ActorDep = Annotated[Actor, Depends(current_actor)]
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]
StoreDep = Annotated[ObjectStore, Depends(object_store)]


@router.post("/documents/{document_id}/versions/{version_no}/verify", status_code=202)
def request_verify(document_id: uuid.UUID, version_no: int, request: Request, response: Response, actor: ActorDep,
                   sf: SessionsDep, store: StoreDep, files: Annotated[list[UploadFile], File()],
                   redacted: Annotated[bool, Form()] = False) -> dict[str, Any]:
    """Send a copy to check: one PDF or TIFF, or one image per page in page order."""
    svc = service.VerifyService(sf, store, request.app.state.settings, request.app.state.quarantine)
    cid = svc.request(actor, document_id, version_no, [service.CandidateFile(f.file, f.filename) for f in files],
                      redacted, request.app.state.enqueue_verify, client_ip(request))
    out = service.get_verification(sf, actor, cid, client_ip(request))
    if out["status"] == "done":
        response.status_code = 201  # Identical or Not supported: no background work
    return out


@router.get("/documents/{document_id}/verifications")
def list_verifications(document_id: uuid.UUID, actor: ActorDep, sf: SessionsDep) -> list[dict[str, Any]]:
    return service.list_verifications(sf, actor, document_id)


@router.get("/verifications/{verification_id}")
def get_verification(verification_id: uuid.UUID, request: Request, actor: ActorDep,
                     sf: SessionsDep) -> dict[str, Any]:
    return service.get_verification(sf, actor, verification_id, client_ip(request))


@router.post("/verifications/{verification_id}/rerun", status_code=202)
def rerun(verification_id: uuid.UUID, request: Request, response: Response, actor: ActorDep,
          sf: SessionsDep) -> dict[str, Any]:
    job = service.rerun(sf, actor, verification_id, request.app.state.enqueue_verify,
                        request.app.state.settings.build_commit, client_ip(request))
    if job is None:
        response.status_code = 201
    return service.get_verification(sf, actor, verification_id, client_ip(request))


@router.get("/verifications/{verification_id}/values")
def get_values(verification_id: uuid.UUID, request: Request, actor: ActorDep, sf: SessionsDep) -> dict[str, Any]:
    return service.get_values(sf, actor, verification_id, client_ip(request))


@router.get("/verifications/{verification_id}/pages/{page_no}", response_class=Response,
            responses={200: {"content": {"image/png": {}}}})
def candidate_page(verification_id: uuid.UUID, page_no: int, request: Request, actor: ActorDep, sf: SessionsDep,
                   store: StoreDep) -> Response:
    return preview_response(service.render_candidate_page(sf, store, actor, verification_id, page_no,
                                                          client_ip(request)))
