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


class LedgerState(Base):
    """One row (id 1): what the sequencer needs to remember between runs (M4 review fix).

    `prev_max_id`: the highest custody event id the previous run saw. A run sequences events up to
    that id, so every event has had one full run interval to commit before it is taken (ids can
    commit out of order). It does not depend on the clock or on `occurred_at`.
    `last_clean_at`: the last time a run finished with nothing waiting.
    `signing_failed_since`: when signing started to fail; cleared by the next good run.
    Not part of the proof: the checkpoint and the tree heads are.
    """

    __tablename__ = "ledger_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    prev_max_id: Mapped[int] = mapped_column(BIGINT, default=0)
    last_clean_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    signing_failed_since: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
