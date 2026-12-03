"""Custody events (schema v1, Phase 5).

One row per action on evidence: uploads, rejected uploads, views. Rows are append-only:
the migration revokes UPDATE and DELETE on this table from the app role (threat T14,
T16). Phase 20 adds the Merkle transparency log over these events.

Events hold IDs, hashes and metadata only, never document content (REQUIREMENTS.md 4.8).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, ForeignKey, Identity, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, JSONType, UTCDateTime, utcnow

EVENT_TYPES = ("case.created", "case.member_added", "document.uploaded", "document.version_added", "document.viewed",
               "document.listed", "upload.rejected", "storage.orphaned",
               "ocr.requested",  # Phase 6: a user asked for OCR of a stored version
               "document.page_viewed",  # web UI: a page preview of a stored version was shown
               # Phase 8: a copy sent for checking, refused, re-run, or its result read
               "verify.requested", "verify.rejected", "verify.rerun_requested", "verdict.viewed",
               # Phase 9 change view: a copy's values or a page of a copy was shown
               "verdict.values_viewed", "candidate.page_viewed",
               # Phase 16 sign-in: every step, with the user name and never a password or a code
               "auth.password_ok", "auth.login_failed", "auth.login_blocked", "auth.locked", "auth.mfa_failed",
               "auth.mfa_enrolled", "auth.backup_code_used", "auth.login_succeeded", "auth.session_expired",
               "auth.logout", "auth.logout_all", "auth.user_created", "auth.unlocked",
               "auth.password_changed", "auth.password_change_failed", "auth.user_reset", "auth.user_disabled",
               "auth.user_enabled", "auth.sessions_ended", "auth.backup_codes_replaced",
               # Phase 17: refused access, custody log reads, account administration, two-person approvals
               "access.denied", "custody.searched", "admin.users_listed", "auth.role_changed",
               "approval.requested", "approval.approved", "approval.rejected", "approval.cancelled",
               "approval.executed",
               # Phase 18: the key-encryption key was rotated (through an approved request)
               "key.rotated",
               # Phase 19: an intake record was signed, its time-stamp stored, or a seal read
               "seal.created", "seal.timestamped", "seal.viewed",
               # Phase 20: an Auditor read the transparency log or ran its checker
               "ledger.viewed", "ledger.checked",
               # Phase 21: legal holds, archive, and a read of a document's custody timeline
               "legal_hold.placed", "legal_hold.released", "document.archived", "document.custody_viewed",
               # Phase 22: a file refused by the virus scan (kept in quarantine); one session ended by its owner
               "upload.quarantined", "auth.session_ended",
               # Phase 23: QR-sealed copies (request, decline, issue, download) and a check made on the public page
               "qr_copy.requested", "qr_copy.declined", "qr_copy.issued", "qr_copy.downloaded", "public.verified",
               # Phase 24: a tamper window was read; the worker re-checked stored originals
               "tamper_window.viewed", "integrity.rechecked",
               # Phase 24: the worker finished a staff verify (its time is a checkpoint)
               "verify.completed",
               # Phase 26: a signed report or Section 63 draft was made, downloaded, or refused
               "report.generated", "report.downloaded", "report.refused",
               # Phase 25: date checks (backdating flags) of a document were read
               "backdating.viewed")


class CustodyEvent(Base):
    __tablename__ = "custody_events"

    # BIGINT identity on PostgreSQL; plain INTEGER on SQLite, which only auto-increments that type.
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), Identity(always=False),
                                    primary_key=True)
    event_type: Mapped[str] = mapped_column(String(48), index=True)
    actor_id: Mapped[str] = mapped_column(String(64))
    actor_role: Mapped[str] = mapped_column(String(16))
    case_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cases.id"), nullable=True, index=True)
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("documents.id"), nullable=True, index=True)
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("document_versions.id"), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    client_ip: Mapped[str | None] = mapped_column(String(45), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)

