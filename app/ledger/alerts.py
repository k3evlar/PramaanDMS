"""Writing ledger alerts (Phase 20, shared by the checker, the sequencer and the checkpoint guard).

One row per problem: the fingerprint is unique, so a problem is written once (first seen) and not
again on every run. Details never hold document content.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from .models import LedgerAlert

log = logging.getLogger("pramaan.ledger")
Problem = tuple[str, str, dict[str, Any]]  # kind, fingerprint, details


def store_alerts(sf: sessionmaker[Session], problems: list[Problem], now: datetime) -> tuple[int, int]:
    """Write the problems that are not stored yet. Returns (new alerts, all alerts)."""
    new = 0
    with sf() as s, s.begin():
        known = set(s.scalars(select(LedgerAlert.fingerprint)))
        for kind, fp, details in problems:
            if fp in known:
                continue
            known.add(fp)
            s.add(LedgerAlert(kind=kind, fingerprint=fp, details=details, first_seen=now))
            new += 1
            log.error("ledger: the transparency log check found a problem",
                      extra={"event": "ledger.alert", "kind": kind, **{k: v for k, v in details.items()
                                                                       if isinstance(v, int | str)}})
        s.flush()
        total = s.scalar(select(func.count()).select_from(LedgerAlert)) or 0
    return new, total
