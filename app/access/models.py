"""Two-person approval requests (Phase 17, SECURITY_FORENSICS.md C1, D13).

One person asks for a sensitive action with a reason; a second, different person who may approve it
approves or rejects; then the person who asked carries it out, once, before the request expires.
Rows are never deleted: the status moves pending -> approved -> done, or to rejected or cancelled.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, JSONType, UTCDateTime, utcnow

PENDING, APPROVED, REJECTED, CANCELLED, DONE = "pending", "approved", "rejected", "cancelled", "done"


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    action: Mapped[str] = mapped_column(String(32), index=True)
    target: Mapped[str] = mapped_column(String(64))  # a user name, or a case or document id
    case_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.id"), nullable=True, index=True)
    params: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)  # never a secret
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(12), default=PENDING, index=True)
    requested_by: Mapped[str] = mapped_column(String(64))
    requested_role: Mapped[str] = mapped_column(String(16))
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decided_role: Mapped[str | None] = mapped_column(String(16), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    executed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    # account.reset only: the approver's half of the temporary password, sealed with the server
    # secret, kept from approval until the request is carried out, then cleared (migration 0010).
    sealed_secret: Mapped[str | None] = mapped_column(String(255), nullable=True)
