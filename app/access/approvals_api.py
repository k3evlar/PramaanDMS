"""Two-person approval endpoints (Phase 17). nginx serves them under /api/approvals/.

    POST /approvals                 {action, target, reason, params?, case_id?}  ask
    GET  /approvals?status=         requests you asked for, and requests you may decide
    GET  /approvals/{id}
    POST /approvals/{id}/approve    {note?}   a second, different person
    POST /approvals/{id}/reject     {note?}
    POST /approvals/{id}/cancel     the person who asked
    POST /approvals/{id}/execute    the person who asked, once, before it expires

Rules are in app/access/approvals.py. The screen comes in Phase 26 (owner choice).
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from ..auth.api import now
from ..deps import client_ip, session_factory
from . import approvals
from .identity import Actor, current_actor

router = APIRouter(prefix="/approvals", tags=["approvals"])
ActorDep = Annotated[Actor, Depends(current_actor)]
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]


def _server_secret(request: Request) -> str:
    key = request.app.state.settings.auth_secret_key
    return key.get_secret_value() if key is not None else ""


class RequestIn(BaseModel):
    action: str = Field(min_length=3, max_length=32)
    target: str = Field(min_length=1, max_length=64)
    reason: str = Field(min_length=1, max_length=500)
    params: dict[str, str] | None = None
    case_id: uuid.UUID | None = None


class NoteIn(BaseModel):
    note: str = Field("", max_length=500)


@router.post("", status_code=201)
def ask(body: RequestIn, request: Request, actor: ActorDep, sf: SessionsDep) -> dict[str, Any]:
    return approvals.request(sf, actor, body.action, body.target, body.reason, params=body.params,
                             case_id=body.case_id, hours=request.app.state.settings.approval_hours,
                             now=now(request), ip=client_ip(request))


@router.get("")
def list_requests(request: Request, actor: ActorDep, sf: SessionsDep,
                  status: Annotated[str | None, Query(pattern=r"^(pending|approved|rejected|cancelled|done|expired)$")] = None
                  ) -> list[dict[str, Any]]:
    return approvals.list_for(sf, actor, now=now(request), status=status)


@router.get("/{request_id}")
def get_request(request_id: uuid.UUID, request: Request, actor: ActorDep, sf: SessionsDep) -> dict[str, Any]:
    return approvals.get_for(sf, actor, request_id, now=now(request))


@router.post("/{request_id}/approve")
def approve(request_id: uuid.UUID, body: NoteIn, request: Request, response: Response, actor: ActorDep,
            sf: SessionsDep) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"  # a reset approval answers the approver's half, once
    return approvals.decide(sf, actor, request_id, True, body.note, now=now(request), ip=client_ip(request),
                            server_secret=_server_secret(request))


@router.post("/{request_id}/reject")
def reject(request_id: uuid.UUID, body: NoteIn, request: Request, actor: ActorDep, sf: SessionsDep) -> dict[str, Any]:
    return approvals.decide(sf, actor, request_id, False, body.note, now=now(request), ip=client_ip(request))


@router.post("/{request_id}/cancel")
def cancel(request_id: uuid.UUID, request: Request, actor: ActorDep, sf: SessionsDep) -> dict[str, Any]:
    return approvals.cancel(sf, actor, request_id, now=now(request), ip=client_ip(request))


@router.post("/{request_id}/execute")
def execute(request_id: uuid.UUID, request: Request, response: Response, actor: ActorDep,
            sf: SessionsDep) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"  # a reset answers a temporary password, once
    return approvals.execute(sf, actor, request_id, now=now(request), ip=client_ip(request),
                             server_secret=_server_secret(request), key_service=request.app.state.key_service)
