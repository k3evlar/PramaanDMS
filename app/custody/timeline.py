"""Custody timeline of one document (Phase 21).

Case members with a read role (IO, Supervisor, Court Clerk) and Auditors (who need not be members)
read it. It shows event type, a plain-English label, who, when, from which address, why, safe
details (IDs, hashes, sizes: events never hold document content) and the leaf index in the
transparency log, or "not yet in the log". The read is itself a custody event.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import AUDIT_ROLES, READ_ROLES, Actor
from ..cases.service import require_member
from ..errors import ApiError
from ..evidence.models import Document
from ..ledger.models import LedgerLeaf
from .events import record
from .labels import label_for
from .models import CustodyEvent


def timeline(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID, *, limit: int, offset: int,
             ip: str | None) -> dict[str, Any]:
    with sf() as s, s.begin():
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        if actor.role not in AUDIT_ROLES:
            require_member(s, actor, doc.case_id, READ_ROLES)
        rows = list(s.scalars(select(CustodyEvent).where(CustodyEvent.document_id == document_id)
                              .order_by(CustodyEvent.id).offset(offset).limit(limit + 1)))
        shown = rows[:limit]
        leaves = {eid: idx for eid, idx in s.execute(select(LedgerLeaf.custody_event_id, LedgerLeaf.leaf_index).where(
            LedgerLeaf.custody_event_id.in_([e.id for e in shown])))}
        events = [{"id": e.id, "event_type": e.event_type, "label": label_for(e.event_type), "actor_id": e.actor_id,
                   "actor_role": e.actor_role, "occurred_at": e.occurred_at, "client_ip": e.client_ip,
                   "reason": e.reason, "details": e.details, "log_index": leaves.get(e.id),
                   "log_status": "in the log" if e.id in leaves else "not yet in the log"} for e in shown]
        record(s, "document.custody_viewed", actor, case_id=doc.case_id, document_id=document_id, client_ip=ip,
               details={"returned": len(events), "offset": offset})
        return {"document_id": str(document_id), "events": events, "more": len(rows) > limit}
