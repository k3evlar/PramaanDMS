"""QR-sealed copies and public checks (Phase 23, migration 0016). Every table is append-only for the app role.

qr_copies: one row per issued copy: the copy ID printed on it, the version, the short record hash and
signature in its QR, the stored PDF. qr_copy_requests: an IO asks a Supervisor for a copy.
qr_copy_decisions: the Supervisor's answer, one row per request (issued or declined); a request with no
decision is open. public_checks: one row per upload to the public page (the token is stored as a hash).
public_check_results: the one result of a public check (a fixed outcome code, and the copy and the
verification it led to, if any). Nothing is updated or deleted, so the status of a request or of a check
is the presence of its second row.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, UTCDateTime, utcnow


class QrCopy(Base):
    __tablename__ = "qr_copies"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    copy_id: Mapped[str] = mapped_column(String(16), unique=True)  # QC-XXXX-XXXX, printed on the copy
    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_versions.id"), index=True)
    record_sha256: Mapped[str] = mapped_column(String(64))  # SHA-256 of the signed intake record (the seal)
    key_version: Mapped[int] = mapped_column(Integer)  # version of the Transit key `pramaan-seal` that signed the QR
    signature: Mapped[str] = mapped_column(String(200))  # base64
    payload: Mapped[str] = mapped_column(String(400))  # the exact text in the QR
    storage_object_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("storage_objects.id"))
    pdf_sha256: Mapped[str] = mapped_column(String(64))
    issued_by: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(String(500))
    request_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("qr_copy_requests.id"), nullable=True)
    custody_event_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    issued_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class QrCopyRequest(Base):
    __tablename__ = "qr_copy_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    document_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_versions.id"), index=True)
    requested_by: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(String(500))
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class QrCopyDecision(Base):
    __tablename__ = "qr_copy_decisions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    request_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("qr_copy_requests.id"), unique=True)
    decision: Mapped[str] = mapped_column(String(8))  # issued, declined
    decided_by: Mapped[str] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    copy_ref: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("qr_copies.id"), nullable=True)
    decided_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class PublicCheck(Base):
    __tablename__ = "public_checks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # SHA-256 of the token the visitor holds
    ip_tag: Mapped[str] = mapped_column(String(16), index=True)  # keyed hash of the address, never the address
    file_count: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class PublicCheckResult(Base):
    __tablename__ = "public_check_results"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    check_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("public_checks.id"), unique=True)
    outcome: Mapped[str] = mapped_column(String(24))  # a code from the closed list in app/verify/public.py
    copy_ref: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("qr_copies.id"), nullable=True, index=True)
    candidate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("candidates.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
