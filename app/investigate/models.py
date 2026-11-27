"""Integrity checkpoints (Phase 24, migration 0017). Append-only for the app role.

One row each time something checked a document or one of its copies: a staff verify, a public check, the issue or
a download of a QR-sealed copy, or the periodic re-check of the stored original. `result` uses the verdict names
in lower case: `equivalent` (nothing changed), `tampered`, `inconclusive` (could not be checked). The row points at
the custody event that recorded the action and, for a verify, at the verification. The window finder
(tamper_window.py) reads these rows. Nothing here is updated or deleted.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, JSONType, UTCDateTime, utcnow

KINDS = ("staff_verify", "public_verify", "copy_issue", "download", "export", "periodic_recheck")
RESULTS = ("equivalent", "tampered", "inconclusive")


class IntegrityCheckpoint(Base):
    __tablename__ = "integrity_checkpoints"
    __table_args__ = (CheckConstraint(f"kind IN {KINDS}", name="kind"),
                      CheckConstraint(f"result IN {RESULTS}", name="result"))

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id"), index=True)
    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_versions.id"))
    copy_id: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)  # the QR-sealed copy it names, if any
    kind: Mapped[str] = mapped_column(String(16))
    result: Mapped[str] = mapped_column(String(12))
    detail: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)  # short reasons, never document content
    custody_event_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"),
                                                         ForeignKey("custody_events.id"), nullable=True)
    verification_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("candidates.id"), nullable=True)
    checked_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
