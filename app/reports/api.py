"""Report endpoints (Phase 26). nginx serves them under /api/.

POST /verifications/{verification_id}/report                        forensic report of one verification (201, or 200 if it exists)
POST /documents/{document_id}/versions/{version_no}/section-63-draft  Section 63 draft of one version (IO, Supervisor)
GET  /reports                                                       reports of my cases
GET  /documents/{document_id}/reports                               reports of one document
GET  /reports/{report_id}                                           the report's manifest and signature (for the offline tool)
GET  /reports/{report_id}/download                                  the PDF (a custody event)
GET  /reports/{report_id}/verify                                    the server's own check of the PDF and the signature

Small read routes for the role dashboards (metadata only, only the caller's own cases):

GET  /documents                                                     latest uploads
GET  /verifications                                                 latest checks, optionally one verdict
GET  /qr-copy-requests                                              QR-sealed copy requests still waiting

Who may do what is in app/access/matrix.py (D200, D204).
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import READ_ROLES, Actor, current_actor
from ..deps import client_ip, object_store, session_factory
from ..errors import AccessDenied
from ..evidence.storage import ObjectStore
from . import service

router = APIRouter(tags=["reports"])
ActorDep = Annotated[Actor, Depends(current_actor)]
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]
StoreDep = Annotated[ObjectStore, Depends(object_store)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post("/verifications/{verification_id}/report", status_code=201)
def forensic_report(verification_id: uuid.UUID, request: Request, response: Response, actor: ActorDep,
                    sf: SessionsDep, store: StoreDep) -> dict[str, Any]:
    st = request.app.state
    out, created = service.make_forensic(sf, store, st.key_service, st.settings, actor, verification_id, client_ip(request))
    if not created:
        response.status_code = 200
    return out


@router.post("/documents/{document_id}/versions/{version_no}/section-63-draft", status_code=201)
def section63_draft(document_id: uuid.UUID, version_no: int, request: Request, response: Response, actor: ActorDep,
                    sf: SessionsDep, store: StoreDep) -> dict[str, Any]:
    st = request.app.state
    out, created = service.make_section63(sf, store, st.key_service, st.settings, actor, document_id, version_no,
                                          client_ip(request))
    if not created:
        response.status_code = 200
    return out


@router.get("/reports")
def my_reports(actor: ActorDep, sf: SessionsDep, limit: Limit = 100) -> list[dict[str, Any]]:
    if actor.role not in READ_ROLES:
        raise AccessDenied("role_not_allowed", "Only staff who read documents can list reports.", actor)
    return service.list_mine(sf, actor, limit)


@router.get("/documents/{document_id}/reports")
def document_reports(document_id: uuid.UUID, actor: ActorDep, sf: SessionsDep) -> list[dict[str, Any]]:
    return service.list_for_document(sf, actor, document_id)


@router.get("/reports/{report_id}")
def report_detail(report_id: str, actor: ActorDep, sf: SessionsDep) -> dict[str, Any]:
    return service.get_report(sf, actor, report_id)


@router.get("/reports/{report_id}/download", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def report_download(report_id: str, request: Request, actor: ActorDep, sf: SessionsDep, store: StoreDep) -> Response:
    data, name = service.download(sf, store, actor, report_id, client_ip(request))
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/reports/{report_id}/verify")
def report_verify(report_id: str, request: Request, actor: ActorDep, sf: SessionsDep, store: StoreDep) -> dict[str, Any]:
    return service.verify(sf, store, request.app.state.key_service, actor, report_id)


@router.get("/documents")
def recent_documents(actor: ActorDep, sf: SessionsDep, limit: Limit = 20) -> list[dict[str, Any]]:
    if actor.role not in READ_ROLES:
        raise AccessDenied("role_not_allowed", "Only staff who read documents can list them.", actor)
    return service.recent_documents(sf, actor, limit)


@router.get("/verifications")
def recent_verifications(actor: ActorDep, sf: SessionsDep, limit: Limit = 20,
                         verdict: Annotated[str | None, Query(pattern=r"^(Identical|Equivalent|Tampered|Inconclusive|Not supported)$")] = None,
                         ) -> list[dict[str, Any]]:
    if actor.role not in READ_ROLES:
        raise AccessDenied("role_not_allowed", "Only staff who read documents can list checks.", actor)
    return service.recent_verifications(sf, actor, verdict, limit)


@router.get("/qr-copy-requests")
def open_qr_requests(actor: ActorDep, sf: SessionsDep, limit: Limit = 50) -> list[dict[str, Any]]:
    if actor.role not in ("IO", "SUPERVISOR"):
        raise AccessDenied("role_not_allowed", "Only an IO or a Supervisor can list copy requests.", actor)
    return service.open_qr_requests(sf, actor, limit)
