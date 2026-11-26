"""Legal hold and archive (Phase 21, REQUIREMENTS.md 4.2, ASVS V2.2.3).

- Placing a hold: one person, an IO or Supervisor member of the case, with a reason.
- Releasing a hold and archiving a document: only through the two-person approvals
  (app/access/approvals.py calls `release` and `archive` as executors).
- Archive is refused while a hold is active. A hold cannot be placed while an archive request for
  the document is open. An archived document stays readable and verifiable but takes no new versions.
- Nothing is deleted. There is no un-archive in this version.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import UPLOAD_ROLES, Actor
from ..access.models import APPROVED, PENDING, ApprovalRequest
from ..cases.service import require_member
from ..errors import ApiError
from ..evidence.models import Document
from ..validation import InvalidText, clean_text
from .events import record
from .holds_models import ArchiveRecord, LegalHold, LegalHoldRelease


@dataclass(frozen=True)
class DocStatus:
    hold_id: uuid.UUID | None = None
    hold_since: datetime | None = None
    archived_at: datetime | None = None

    @property
    def hold_active(self) -> bool:
        return self.hold_id is not None

    @property
    def archived(self) -> bool:
        return self.archived_at is not None


def statuses(s: Session, doc_ids: list[uuid.UUID]) -> dict[uuid.UUID, DocStatus]:
    """Hold and archive status for each document id."""
    if not doc_ids:
        return {}
    released = set(s.scalars(select(LegalHoldRelease.hold_id)))
    active: dict[uuid.UUID, LegalHold] = {}
    for h in s.scalars(select(LegalHold).where(LegalHold.document_id.in_(doc_ids)).order_by(LegalHold.placed_at)):
        if h.id not in released:
            active[h.document_id] = h
    archived = {a.document_id: a.archived_at for a in
                s.scalars(select(ArchiveRecord).where(ArchiveRecord.document_id.in_(doc_ids)))}
    return {d: DocStatus(active[d].id if d in active else None, active[d].placed_at if d in active else None,
                         archived.get(d)) for d in doc_ids}


def status(s: Session, doc_id: uuid.UUID) -> DocStatus:
    return statuses(s, [doc_id])[doc_id]


def lock_document(s: Session, doc_id: uuid.UUID) -> Document | None:
    """Lock the document row (SELECT ... FOR UPDATE) until the transaction ends (M4 review fix). A new version,
    a hold, a release and an archive each take this lock first and then check the state again, so two of them
    cannot both pass their check and both write (for example a new version added while the document is being
    archived). SQLite, used in the tests, has no row locks and ignores the clause."""
    return s.execute(select(Document).where(Document.id == doc_id).with_for_update()).scalar_one_or_none()


def is_archived(s: Session, doc_id: uuid.UUID) -> bool:
    return s.scalar(select(ArchiveRecord.id).where(ArchiveRecord.document_id == doc_id)) is not None


def open_archive_request(s: Session, doc_id: uuid.UUID, now: datetime) -> bool:
    return s.scalar(select(ApprovalRequest.id).where(
        ApprovalRequest.action == "document.archive", ApprovalRequest.target == str(doc_id),
        ApprovalRequest.status.in_((PENDING, APPROVED)), ApprovalRequest.expires_at > now)) is not None


def hold_out(h: LegalHold) -> dict[str, Any]:
    return {"id": str(h.id), "document_id": str(h.document_id), "placed_by": h.placed_by, "role": h.role,
            "reason": h.reason, "placed_at": h.placed_at}


def place(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID, reason: str, *, now: datetime,
          ip: str | None) -> dict[str, Any]:
    with sf() as s, s.begin():
        doc = lock_document(s, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        require_member(s, actor, doc.case_id, UPLOAD_ROLES)  # access first, then the input
        try:
            reason = clean_text(reason, field="reason", max_len=500)
        except InvalidText as e:
            raise ApiError(422, "invalid_request", str(e)) from None
        if len(reason) < 10:
            raise ApiError(422, "invalid_request", "Give a reason of at least 10 characters.")
        if status(s, document_id).hold_active:
            raise ApiError(409, "already_on_hold", "This document already has an active legal hold.")
        if open_archive_request(s, document_id, now):
            raise ApiError(409, "archive_request_open",
                           "An archive request for this document is open. Ask for it to be rejected or withdrawn first.")
        hold = LegalHold(document_id=document_id, placed_by=actor.user_id, role=actor.role, reason=reason,
                         placed_at=now)
        s.add(hold)
        s.flush()
        record(s, "legal_hold.placed", actor, case_id=doc.case_id, document_id=document_id, client_ip=ip,
               reason=reason, details={"hold": str(hold.id)})
        return hold_out(hold)


# -- targets and executors for the two-person rule ----------------------------------------------

def check_release_target(s: Session, case_id: uuid.UUID, target: str) -> LegalHold:
    try:
        hold_id = uuid.UUID(target)
    except ValueError:
        raise ApiError(422, "invalid_request", "target must be the id of a legal hold.") from None
    hold = s.get(LegalHold, hold_id)
    doc = s.get(Document, hold.document_id) if hold else None
    if hold is None or doc is None or doc.case_id != case_id:
        raise ApiError(404, "hold_not_found", "No such legal hold in this case.")
    if s.scalar(select(LegalHoldRelease.id).where(LegalHoldRelease.hold_id == hold.id)) is not None:
        raise ApiError(409, "hold_already_released", "This legal hold is already released.")
    return hold


def check_archive_target(s: Session, case_id: uuid.UUID, target: str) -> Document:
    try:
        doc_id = uuid.UUID(target)
    except ValueError:
        raise ApiError(422, "invalid_request", "target must be the id of a document.") from None
    doc = s.get(Document, doc_id)
    if doc is None or doc.case_id != case_id:
        raise ApiError(404, "document_not_found", "No such document in this case.")
    st = status(s, doc_id)
    if st.archived:
        raise ApiError(409, "already_archived", "This document is already archived.")
    if st.hold_active:
        raise ApiError(409, "legal_hold_active", "This document has an active legal hold. Release it first.")
    return doc


def release(s: Session, req: ApprovalRequest, actor: Actor, now: datetime) -> dict[str, Any]:
    assert req.case_id is not None
    try:
        first = s.get(LegalHold, uuid.UUID(req.target))
    except ValueError:
        first = None
    if first is not None:
        lock_document(s, first.document_id)  # then the checks below see the committed state
    hold = check_release_target(s, req.case_id, req.target)
    s.add(LegalHoldRelease(hold_id=hold.id, approval_id=req.id, released_by=actor.user_id, released_at=now))
    s.flush()
    record(s, "legal_hold.released", actor, case_id=req.case_id, document_id=hold.document_id, reason=req.reason,
           details={"hold": str(hold.id), "approval": str(req.id), "approved_by": req.decided_by})
    return {"hold_id": str(hold.id), "document_id": str(hold.document_id), "released": True}


def archive(s: Session, req: ApprovalRequest, actor: Actor, now: datetime) -> dict[str, Any]:
    assert req.case_id is not None
    try:
        lock_document(s, uuid.UUID(req.target))
    except ValueError:
        pass  # check_archive_target refuses it
    doc = check_archive_target(s, req.case_id, req.target)  # re-checked: a hold may have been placed since
    s.add(ArchiveRecord(document_id=doc.id, approval_id=req.id, archived_by=actor.user_id, reason=req.reason,
                        archived_at=now))
    s.flush()
    record(s, "document.archived", actor, case_id=req.case_id, document_id=doc.id, reason=req.reason,
           details={"approval": str(req.id), "approved_by": req.decided_by})
    return {"document_id": str(doc.id), "archived": True}
