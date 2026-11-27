"""QR-sealed copy endpoints (Phase 23). nginx serves them under /api/.

POST /documents/{document_id}/versions/{version_no}/qr-copy-requests   an IO of the case asks for a copy
GET  /documents/{document_id}/qr-copy-requests                         requests of a document (IO, Supervisor)
POST /qr-copy-requests/{qr_request_id}/issue                           the Supervisor issues the requested copy
POST /qr-copy-requests/{qr_request_id}/decline                         the Supervisor declines it
POST /documents/{document_id}/versions/{version_no}/qr-copies          the Supervisor issues a copy at once
GET  /documents/{document_id}/qr-copies                                copies with the public checks of each
GET  /qr-copies/{copy_id}/download                                     the PDF (members with a read role)

Who may do what is in app/access/matrix.py (D50): only a Supervisor of the case issues.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import Actor, current_actor
from ..deps import client_ip, object_store, session_factory
from ..evidence.storage import ObjectStore
from . import copies

router = APIRouter(tags=["qr-copy"])
ActorDep = Annotated[Actor, Depends(current_actor)]
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]
StoreDep = Annotated[ObjectStore, Depends(object_store)]


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class IssueIn(BaseModel):
    reason: str | None = Field(None, max_length=500)


class NoteIn(BaseModel):
    note: str | None = Field(None, max_length=500)


@router.post("/documents/{document_id}/versions/{version_no}/qr-copy-requests", status_code=201)
def request_copy(document_id: uuid.UUID, version_no: int, body: ReasonIn, request: Request, actor: ActorDep,
                 sf: SessionsDep) -> dict[str, Any]:
    return copies.request_copy(sf, actor, document_id, version_no, body.reason, client_ip(request))


@router.get("/documents/{document_id}/qr-copy-requests")
def list_requests(document_id: uuid.UUID, actor: ActorDep, sf: SessionsDep) -> list[dict[str, Any]]:
    return copies.list_requests(sf, actor, document_id)


@router.post("/qr-copy-requests/{qr_request_id}/issue", status_code=201)
def issue_requested(qr_request_id: uuid.UUID, body: IssueIn, request: Request, actor: ActorDep, sf: SessionsDep,
                    store: StoreDep) -> dict[str, Any]:
    st = request.app.state
    return copies.issue(sf, store, st.key_service, st.settings, actor, uuid.UUID(int=0), 0, body.reason,
                        client_ip(request), request_id=qr_request_id)


@router.post("/qr-copy-requests/{qr_request_id}/decline")
def decline_request(qr_request_id: uuid.UUID, body: NoteIn, request: Request, actor: ActorDep,
                    sf: SessionsDep) -> dict[str, Any]:
    return copies.decline(sf, actor, qr_request_id, body.note, client_ip(request))


@router.post("/documents/{document_id}/versions/{version_no}/qr-copies", status_code=201)
def issue_copy(document_id: uuid.UUID, version_no: int, body: ReasonIn, request: Request, actor: ActorDep,
               sf: SessionsDep, store: StoreDep) -> dict[str, Any]:
    st = request.app.state
    return copies.issue(sf, store, st.key_service, st.settings, actor, document_id, version_no, body.reason,
                        client_ip(request))


@router.get("/documents/{document_id}/qr-copies")
def list_copies(document_id: uuid.UUID, actor: ActorDep, sf: SessionsDep) -> list[dict[str, Any]]:
    return copies.list_copies(sf, actor, document_id)


@router.get("/qr-copies/{copy_id}/download", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}}})
def download_copy(copy_id: str, request: Request, actor: ActorDep, sf: SessionsDep, store: StoreDep) -> Response:
    st = request.app.state
    data, name = copies.download(sf, store, st.key_service, st.settings, actor, copy_id, client_ip(request))
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
