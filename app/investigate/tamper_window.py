"""The tamper window (Phase 24): when a change was found, show when it can have happened and who had access then.

Input: the integrity checkpoints of a document (app/investigate/checkpoints.py), oldest first. For a document, or
for one QR-sealed copy of it (the checks that name that copy ID).

- The END of the window is the first checkpoint whose result is `tampered`.
- The START is the last `equivalent` checkpoint before it. If there is none, the window starts when the version
  was sealed (the seal's time; the version's upload time if it has no seal) and the answer says so.
- `inconclusive` checkpoints never bound a window: they did not show that nothing had changed.
- A later `equivalent` after the first `tampered` does not close the window; the first finding is what is reported.
- With no `tampered` checkpoint there is no window: the answer lists the checks made, so a reader can see how old
  the last good one is.

In the window (both ends included, so the checks' own events show) the answer lists every custody event of the
document, of its case and of that copy, with who acted, in which role, when, and its transparency log status:
`proof_available` with the leaf index and a tree size it can be proven in (check it with the proof route or with
`tools/verify_ledger.py inclusion`), or `not_yet_in_the_log` while the sequencer has not reached it. It also lists the
distinct people in those events and the people who were members of the case by the end of the window (they could
have opened the document even if the log shows nothing from them).

Reading a window is a custody event (`tamper_window.viewed`), like reading a custody timeline.
"""

from __future__ import annotations

import bisect
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import AUDIT_ROLES, READ_ROLES, Actor
from ..cases.models import CaseMember
from ..cases.service import require_member
from ..custody.events import record
from ..custody.labels import label_for
from ..custody.models import CustodyEvent
from ..errors import ApiError
from ..evidence.models import Document, DocumentVersion
from ..ledger.entries import iso
from ..ledger.models import LedgerLeaf, TreeHead
from ..seal.live import TAMPERED
from ..seal.models import Seal
from ..verify.copies_models import QrCopy
from .models import IntegrityCheckpoint

MAX_EVENTS = 500
MAX_CHECKS = 200
SYSTEM_ROLES = {"SYSTEM": "system", "PUBLIC": "public"}


def check_out(c: IntegrityCheckpoint) -> dict[str, Any]:
    return {"id": str(c.id), "kind": c.kind, "result": c.result, "checked_at": iso(c.checked_at), "copy_id": c.copy_id,
            "version_id": str(c.document_version_id), "custody_event_id": c.custody_event_id,
            "verification_id": str(c.verification_id) if c.verification_id else None, "detail": c.detail}


def find_bounds(checks: list[IntegrityCheckpoint]) -> tuple[IntegrityCheckpoint | None, IntegrityCheckpoint | None]:
    """(last equivalent before the first tampered, the first tampered); (None, None) when nothing is tampered.
    `checks` must be in time order."""
    for i, c in enumerate(checks):
        if c.result == TAMPERED:
            good = next((g for g in reversed(checks[:i]) if g.result == "equivalent"), None)
            return good, c
    return None, None


def _sealing_time(s: Session, version_id: uuid.UUID) -> tuple[datetime, str]:
    seal = s.scalar(select(Seal).where(Seal.document_version_id == version_id))
    if seal is not None:
        return seal.created_at, "the version was sealed"
    v = s.get(DocumentVersion, version_id)
    return v.uploaded_at, "the version was uploaded (it has no seal)"  # type: ignore[union-attr]


def log_status(s: Session, event_ids: list[int]) -> dict[int, dict[str, Any]]:
    """Transparency log status of each event: a leaf index and the smallest signed tree size that holds it, or not yet."""
    leaves = {eid: idx for eid, idx in s.execute(select(LedgerLeaf.custody_event_id, LedgerLeaf.leaf_index).where(
        LedgerLeaf.custody_event_id.in_(event_ids)))} if event_ids else {}
    sizes = sorted(s.scalars(select(TreeHead.tree_size)))
    out: dict[int, dict[str, Any]] = {}
    for eid in event_ids:
        idx = leaves.get(eid)
        pos = bisect.bisect_right(sizes, idx) if idx is not None else len(sizes)
        if idx is None or pos >= len(sizes):  # no leaf, or a leaf not yet in any signed tree head
            out[eid] = {"status": "not_yet_in_the_log"}
        else:
            out[eid] = {"status": "proof_available", "leaf_index": idx, "tree_size": sizes[pos]}
    return out


def window(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID, copy_id: str | None, ip: str | None) -> dict[str, Any]:
    with sf() as s, s.begin():
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        if actor.role not in AUDIT_ROLES:
            require_member(s, actor, doc.case_id, READ_ROLES)
        if copy_id is not None:
            owned = s.scalar(select(QrCopy.id).join(DocumentVersion, DocumentVersion.id == QrCopy.document_version_id)
                             .where(QrCopy.copy_id == copy_id, DocumentVersion.document_id == document_id))
            if owned is None:
                raise ApiError(404, "copy_not_found", "No such copy of this document.")
        q = select(IntegrityCheckpoint).where(IntegrityCheckpoint.document_id == document_id)
        if copy_id is not None:
            q = q.where(IntegrityCheckpoint.copy_id == copy_id)
        checks = list(s.scalars(q.order_by(IntegrityCheckpoint.checked_at, IntegrityCheckpoint.id)))
        good, bad = find_bounds(checks)
        out: dict[str, Any] = {"document_id": str(document_id), "copy_id": copy_id, "checks_total": len(checks),
                               "checks": [check_out(c) for c in checks[-MAX_CHECKS:]]}
        if bad is None:
            out.update({"status": "no_tampering_found", "window": None, "events": [], "users": [], "other_actors": [],
                        "members_with_access": [], "events_truncated": False,
                        "note": ("No check has found a change." if checks else "No check has been made yet.")
                        + (" The last check that found the document unchanged is listed above." if checks else "")})
        else:
            if good is not None:
                start, start_kind, start_note = good.checked_at, "checkpoint", None
            else:
                start, start_why = _sealing_time(s, bad.document_version_id)
                start_kind = "sealing"
                start_note = f"No earlier check found the document unchanged, so the window starts when {start_why}."
            end = bad.checked_at
            rows = list(s.scalars(select(CustodyEvent).where(
                CustodyEvent.occurred_at >= start, CustodyEvent.occurred_at <= end,
                or_(CustodyEvent.document_id == document_id, CustodyEvent.case_id == doc.case_id))
                .order_by(CustodyEvent.id).limit(MAX_EVENTS + 1)))
            events = rows[:MAX_EVENTS]
            status = log_status(s, [e.id for e in events])
            people: dict[tuple[str, str], int] = {}
            others: dict[tuple[str, str], int] = {}
            for e in events:
                (others if e.actor_role in SYSTEM_ROLES else people)[(e.actor_id, e.actor_role)] = \
                    (others if e.actor_role in SYSTEM_ROLES else people).get((e.actor_id, e.actor_role), 0) + 1
            members = list(s.scalars(select(CaseMember).where(CaseMember.case_id == doc.case_id,
                                                               CaseMember.added_at <= end).order_by(CaseMember.user_id)))
            out.update({
                "status": "window",
                "window": {"start": iso(start), "end": iso(end), "start_kind": start_kind, "start_check": check_out(good) if good else None,
                           "end_check": check_out(bad), "note": start_note},
                "events": [{"id": e.id, "event_type": e.event_type, "label": label_for(e.event_type), "actor_id": e.actor_id,
                            "actor_role": e.actor_role, "occurred_at": iso(e.occurred_at),
                            "document_id": str(e.document_id) if e.document_id else None,
                            "copy_id": (e.details or {}).get("copy_id"), "log": status[e.id]} for e in events],
                "events_truncated": len(rows) > MAX_EVENTS,
                "users": [{"user_id": u, "role": r, "events": n} for (u, r), n in sorted(people.items())],
                "other_actors": [{"actor_id": u, "kind": SYSTEM_ROLES[r], "events": n} for (u, r), n in sorted(others.items())],
                "members_with_access": [{"user_id": m.user_id, "role": m.role, "since": iso(m.added_at)} for m in members],
                "note": None})
        record(s, "tamper_window.viewed", actor, case_id=doc.case_id, document_id=document_id, client_ip=ip,
               details={"copy_id": copy_id, "status": out["status"], "events": len(out["events"])})
        return out
