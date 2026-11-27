"""Integrity checkpoints (Phase 24). Phase 23 only calls `record_live`; the table and the rest come in Phase 24."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session


def record_live(s: Session, *, kind: str, version_id: uuid.UUID, copy_id: str | None, live: Any, event_id: int | None) -> None:
    return None


def record_public(s: Session, *, version_id: uuid.UUID, copy_id: str, candidate_id: uuid.UUID, event_id: int) -> None:
    return None
