"""Periodic re-check of stored originals (Phase 24, the BUILD_PLAN fallback for wide windows).

A tamper window is only as narrow as the checks around it. Without this, a document that nobody opens has no
checkpoint after its sealing and a window would reach back to the day it was stored. The worker runs this task
every hour (Celery beat, D158): it takes a bounded batch of stored versions, the ones whose last live check is the
oldest (or that never had one), skips those checked within `integrity_recheck_hours`, runs the live check of
each (its SHA-256 and its seal, app/seal/live.py), and records a checkpoint and a custody event
`integrity.rechecked` for each. The event carries the result and the reasons, never content, and goes into the
transparency log like every event. With the defaults (batch 25, 24 hours) one run an hour covers 600 versions a day.

A temporary failure (storage or the key service did not answer) is recorded as `inconclusive`, never as `tampered`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import Actor
from ..config import Settings
from ..crypto.keys import KeyService
from ..custody.events import record as custody
from ..db import utcnow
from ..evidence.models import Document, DocumentVersion
from ..evidence.storage import ObjectStore
from ..seal.live import EQUIVALENT, TAMPERED, live_check
from . import checkpoints
from .models import IntegrityCheckpoint

log = logging.getLogger("pramaan.recheck")
WORKER = Actor("worker", "SYSTEM")
LIVE_KINDS = ("periodic_recheck", "copy_issue", "download")  # the kinds that checked the stored original itself


@dataclass
class RecheckResult:
    checked: int = 0
    equivalent: int = 0
    tampered: int = 0
    inconclusive: int = 0


def due_versions(s: Session, batch: int, min_age_hours: float) -> list[DocumentVersion]:
    """Versions never live-checked first, then the ones checked longest ago; none checked within `min_age_hours`."""
    last = (select(IntegrityCheckpoint.document_version_id.label("vid"), func.max(IntegrityCheckpoint.checked_at).label("at"))
            .where(IntegrityCheckpoint.kind.in_(LIVE_KINDS)).group_by(IntegrityCheckpoint.document_version_id).subquery())
    cutoff = utcnow() - timedelta(hours=min_age_hours)
    q = (select(DocumentVersion).outerjoin(last, last.c.vid == DocumentVersion.id)
         .where((last.c.at.is_(None)) | (last.c.at < cutoff))
         .order_by(last.c.at.is_(None).desc(), last.c.at, DocumentVersion.uploaded_at).limit(batch))
    return list(s.scalars(q))


def recheck_batch(sf: sessionmaker[Session], store: ObjectStore, ks: KeyService | None, settings: Settings,
                  batch: int | None = None, min_age_hours: float | None = None) -> RecheckResult:
    batch = settings.integrity_recheck_batch if batch is None else batch
    min_age = settings.integrity_recheck_hours if min_age_hours is None else min_age_hours
    out = RecheckResult()
    with sf() as s:
        todo = [(v.id, v.document_id) for v in due_versions(s, batch, min_age)]
    for version_id, document_id in todo:
        live = live_check(sf, store, ks, settings, version_id)
        with sf() as s, s.begin():
            case_id = s.get(Document, document_id).case_id  # type: ignore[union-attr]
            ev = custody(s, "integrity.rechecked", WORKER, case_id=case_id, document_id=document_id,
                         version_id=version_id,
                         details={"result": live.result, "reasons": live.reasons[:4]})
            s.flush()
            checkpoints.record_live(s, kind="periodic_recheck", version_id=version_id, copy_id=None, live=live,
                                    event_id=ev.id)
        out.checked += 1
        if live.result == EQUIVALENT:
            out.equivalent += 1
        elif live.result == TAMPERED:
            out.tampered += 1
            log.error("a stored original failed its re-check", extra={"version_id": str(version_id)})
        else:
            out.inconclusive += 1
    return out
