"""The custody log for Auditors (Phase 17). nginx serves it under /api/custody/.

    GET /custody/events?event_type=&actor=&case_id=&document_id=&since=&until=&limit=&offset=

Only the Auditor role reads it (separation of duties, SECURITY_FORENSICS.md C1): an Admin manages
accounts and cannot read the log of what people did with evidence; officers see their own cases.
Events hold IDs, hashes and metadata only, never document content. Every search is itself a
custody event. Phase 21 adds the per-document timeline screen on top of this.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import AUDIT_ROLES, READ_ROLES, UPLOAD_ROLES, Actor, current_actor
from ..auth.api import now
from ..deps import client_ip, session_factory
from ..errors import AccessDenied
from . import holds
from ..ledger.models import LedgerLeaf
from .events import record
from .models import CustodyEvent
from .timeline import timeline

router = APIRouter(prefix="/custody", tags=["custody"])
ActorDep = Annotated[Actor, Depends(current_actor)]
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]


def event_out(e: CustodyEvent) -> dict[str, Any]:
    return {"id": e.id, "event_type": e.event_type, "actor_id": e.actor_id, "actor_role": e.actor_role,
            "case_id": str(e.case_id) if e.case_id else None,
            "document_id": str(e.document_id) if e.document_id else None,
            "version_id": str(e.version_id) if e.version_id else None, "request_id": e.request_id,
            "client_ip": e.client_ip, "reason": e.reason, "details": e.details, "occurred_at": e.occurred_at}


@router.get("/events")
def search_events(request: Request, actor: ActorDep, sf: SessionsDep,
                  event_type: Annotated[str | None, Query(max_length=48, pattern=r"^[a-z_.]+$")] = None,
                  actor_id: Annotated[str | None, Query(alias="actor", max_length=64)] = None,
                  case_id: uuid.UUID | None = None, document_id: uuid.UUID | None = None,
                  since: datetime | None = None, until: datetime | None = None,
                  limit: Annotated[int, Query(ge=1, le=500)] = 100,
                  offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0) -> dict[str, Any]:
    if actor.role not in AUDIT_ROLES:
        raise AccessDenied("role_not_allowed", "Only an Auditor reads the custody log.", actor)
    q = select(CustodyEvent)
    if event_type:
        # "auth." matches every sign-in event; a full name matches one type
        q = q.where(CustodyEvent.event_type.startswith(event_type) if event_type.endswith(".")
                    else CustodyEvent.event_type == event_type)
    if actor_id:
        q = q.where(CustodyEvent.actor_id == actor_id)
    if case_id:
        q = q.where(CustodyEvent.case_id == case_id)
    if document_id:
        q = q.where(CustodyEvent.document_id == document_id)
    if since:
        q = q.where(CustodyEvent.occurred_at >= since)
    if until:
        q = q.where(CustodyEvent.occurred_at < until)
    filters = {k: str(v) for k, v in {"event_type": event_type, "actor": actor_id, "case_id": case_id,
                                      "document_id": document_id, "since": since, "until": until}.items() if v}
    with sf() as s, s.begin():
        rows = list(s.scalars(q.order_by(CustodyEvent.id).offset(offset).limit(limit + 1)))
        shown = rows[:limit]
        # Phase 26: the place of each event in the transparency log (None: not yet in the log), so the Auditor
        # screen can ask for the proof of one event.
        leaves = dict(s.execute(select(LedgerLeaf.custody_event_id, LedgerLeaf.leaf_index).where(
            LedgerLeaf.custody_event_id.in_([e.id for e in shown]))).all()) if shown else {}
        record(s, "custody.searched", actor, client_ip=client_ip(request),
               details={"filters": filters, "returned": len(shown), "offset": offset})
        return {"events": [{**event_out(e), "log_index": leaves.get(e.id)} for e in shown], "more": len(rows) > limit}


# -- per-document routes (Phase 21) ------------------------------------------------------------
doc_router = APIRouter(tags=["custody"])


def _timeline_actor(actor: ActorDep) -> Actor:
    if actor.role not in READ_ROLES | AUDIT_ROLES:
        raise AccessDenied("role_not_allowed", "Your role cannot read a document's custody timeline.", actor)
    return actor


def _hold_actor(actor: ActorDep) -> Actor:
    if actor.role not in UPLOAD_ROLES:
        raise AccessDenied("role_not_allowed", "Only an IO or Supervisor of the case can place a legal hold.", actor)
    return actor


class HoldIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


@doc_router.get("/documents/{document_id}/custody")
def document_custody(document_id: uuid.UUID, request: Request, actor: Annotated[Actor, Depends(_timeline_actor)],
                     sf: SessionsDep, limit: Annotated[int, Query(ge=1, le=1000)] = 500,
                     offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0) -> dict[str, Any]:
    return timeline(sf, actor, document_id, limit=limit, offset=offset, ip=client_ip(request))


@doc_router.post("/documents/{document_id}/legal-hold", status_code=201)
def place_legal_hold(document_id: uuid.UUID, body: HoldIn, request: Request,
                     actor: Annotated[Actor, Depends(_hold_actor)], sf: SessionsDep) -> dict[str, Any]:
    return holds.place(sf, actor, document_id, body.reason, now=now(request), ip=client_ip(request))
