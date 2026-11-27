"""Integrity checkpoints (Phase 24): one row each time something checked a document or one of its copies.

Writers (all inside the transaction of the action they describe, so the checkpoint and the custody event commit
together or not at all):

- a staff verify: `record_verdict` when the verdict is stored (the worker, app/verify/task.py), or at once for an
  Identical or declared-redacted copy (the API, app/verify/service.py);
- a public check: `record_public` (the worker, app/verify/public_task.py);
- the issue of a QR-sealed copy and the download of one: `record_live`, the live check of the stored original
  (its SHA-256 and its seal, app/seal/live.py);
- the periodic re-check: `app/investigate/recheck.py`, which calls `record_live` too.

`export` is a kind the table accepts for the reports of Phase 26; nothing writes it yet because no route exports
evidence today (the QR-sealed copy download is the only file that leaves the system, kind `download`).

The window finder (tamper_window.py) reads these rows. Results use the verdict names in lower case.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..evidence.models import DocumentVersion, Verdict
from ..seal.live import EQUIVALENT, INCONCLUSIVE, TAMPERED, LiveResult
from .models import IntegrityCheckpoint


def result_for_verdict(verdict: str) -> str:
    """Identical and Equivalent are equivalent; Tampered is tampered; Inconclusive and Not supported could not be checked."""
    if verdict in ("Identical", "Equivalent"):
        return EQUIVALENT
    if verdict == "Tampered":
        return TAMPERED
    return INCONCLUSIVE


def record(s: Session, *, kind: str, version_id: uuid.UUID, result: str, copy_id: str | None = None,
           detail: dict[str, Any] | None = None, event_id: int | None = None,
           verification_id: uuid.UUID | None = None, at: datetime | None = None) -> IntegrityCheckpoint:
    v = s.get(DocumentVersion, version_id)
    assert v is not None
    cp = IntegrityCheckpoint(document_id=v.document_id, document_version_id=version_id, copy_id=copy_id, kind=kind,
                             result=result, detail=detail or {}, custody_event_id=event_id,
                             verification_id=verification_id)
    if at is not None:
        cp.checked_at = at
    s.add(cp)
    return cp


def record_live(s: Session, *, kind: str, version_id: uuid.UUID, copy_id: str | None, live: LiveResult,
                event_id: int | None) -> IntegrityCheckpoint:
    """The result of the live check of a stored original (hash and seal)."""
    return record(s, kind=kind, version_id=version_id, copy_id=copy_id, result=live.result,
                  detail={"reasons": live.reasons[:4]} if live.reasons else {}, event_id=event_id)


def record_verdict(s: Session, *, kind: str, version_id: uuid.UUID, verdict: str, severity: str,
                   candidate_id: uuid.UUID | None, copy_id: str | None = None,
                   event_id: int | None = None) -> IntegrityCheckpoint:
    return record(s, kind=kind, version_id=version_id, copy_id=copy_id, result=result_for_verdict(verdict),
                  detail={"verdict": verdict, "severity": severity}, event_id=event_id, verification_id=candidate_id)


def record_public(s: Session, *, version_id: uuid.UUID, copy_id: str, candidate_id: uuid.UUID,
                  event_id: int) -> IntegrityCheckpoint | None:
    """The checkpoint of a public check, from the first verdict of its candidate (None if the check made none)."""
    v = s.scalar(select(Verdict).where(Verdict.candidate_id == candidate_id, Verdict.rerun_of.is_(None)))
    if v is None:
        return None
    return record_verdict(s, kind="public_verify", version_id=version_id, verdict=v.verdict, severity=v.severity,
                          candidate_id=candidate_id, copy_id=copy_id, event_id=event_id)
