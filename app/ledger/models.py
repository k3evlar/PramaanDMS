"""Transparency log tables (Phase 20). All three are append-only for the app role (migration 0013).

ledger_leaves: one row per custody event, in the order the sequencer took them. `leaf_index` is
contiguous from 0. `leaf_data` is the canonical JSON that is hashed (RFC 6962 leaf hash); the entry
signature is over the index and the leaf hash.

tree_heads: a signed tree head after each batch: tree size, root hash, time, key version, signature.

ledger_alerts: problems the checker found. `fingerprint` is unique, so a problem is written once
(first seen) and not again on every run. Details never hold document content.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, Identity, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, JSONType, UTCDateTime, utcnow

BIGINT = BigInteger().with_variant(Integer, "sqlite")


class LedgerLeaf(Base):
    __tablename__ = "ledger_leaves"

    leaf_index: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=False)
    # No foreign key on purpose: the log must not stop a deleted custody row from being noticed (the
    # checker flags it) and must not depend on the table it watches.
    custody_event_id: Mapped[int] = mapped_column(BIGINT, unique=True)
    leaf_data: Mapped[str] = mapped_column(Text)
    leaf_hash: Mapped[str] = mapped_column(String(64))
    signature: Mapped[str] = mapped_column(String(200))  # base64, over the entry message
    key_name: Mapped[str] = mapped_column(String(64))
    key_version: Mapped[int] = mapped_column(Integer)
    late: Mapped[bool] = mapped_column(Boolean, default=False)
    sequenced_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class TreeHead(Base):
    __tablename__ = "tree_heads"

    id: Mapped[int] = mapped_column(BIGINT, Identity(always=False), primary_key=True)
    tree_size: Mapped[int] = mapped_column(BIGINT, unique=True)
    root_hash: Mapped[str] = mapped_column(String(64))
    head_time: Mapped[datetime] = mapped_column(UTCDateTime)
    key_name: Mapped[str] = mapped_column(String(64))
    key_version: Mapped[int] = mapped_column(Integer)
    signature: Mapped[str] = mapped_column(String(200))


class LedgerAlert(Base):
    __tablename__ = "ledger_alerts"

    id: Mapped[int] = mapped_column(BIGINT, Identity(always=False), primary_key=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    fingerprint: Mapped[str] = mapped_column(String(200), unique=True)
    details: Mapped[dict] = mapped_column(JSONType, default=dict)  # type: ignore[type-arg]
    first_seen: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
