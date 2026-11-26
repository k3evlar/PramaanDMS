"""The sequencer (Phase 20): turns custody events into signed log leaves, in the background.

It runs in the worker (task `pramaan.ledger_sequence`), never in the request path. One run, in one
transaction (and under one database lock, so two runs cannot overlap):

1. Take custody events with an id above the last sequenced one, in id order, that are older than
   the settle window (`settle_seconds`), stopping at the first one that is too new. Database ids
   can commit out of order, so the window gives a slow transaction time to commit first.
2. Build each leaf (app/ledger/entries.py), hash it, sign all entries in one Transit batch call.
3. Add the leaves, compute the new root over all leaves, sign a tree head, store it. Commit.

If signing fails, nothing is stored and the next run tries again (fail closed for the log, never
for the request). `sequence_late` finds committed events with an id below the last sequenced one
and no leaf (a slow commit, or a row inserted by hand), and gives them the next index, marked
`late`. A late leaf is recorded in the open, not treated as tampering.

Limit (docs/TRANSPARENCY_LOG.md): a custody event can still be edited in the seconds before it is
sequenced. After that the leaf pins it. Each run reads all leaf hashes to build the new root, so a
run costs time in proportion to the log size (fine for this project's scale).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from ..crypto.keys import LEDGER_KEY_NAME, KeyError_, KeyService
from ..custody.models import CustodyEvent
from ..db import utcnow
from .entries import entry_message, event_dict, hash_of, head_message, leaf_data
from .merkle import MerkleTree
from .models import LedgerLeaf, TreeHead

log = logging.getLogger("pramaan.ledger")
BATCH = 500
LOCK_ID = 7_020_001  # advisory lock number for sequencing (PostgreSQL)


@dataclass
class SequenceResult:
    added: int = 0
    late: int = 0
    tree_size: int = 0
    status: str = "idle"  # idle, sequenced, busy, signing_failed, conflict


def _lock(s: Session) -> bool:
    """One sequencer at a time. PostgreSQL: a transaction-level advisory lock; other databases (tests): none."""
    if s.get_bind().dialect.name != "postgresql":
        return True
    return bool(s.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": LOCK_ID}).scalar())


def _append(s: Session, ks: KeyService, events: list[CustodyEvent], late: bool, now: datetime) -> int:
    """Add leaves for `events` (already ordered) and a signed tree head. Returns the new tree size."""
    hashes_hex = list(s.scalars(select(LedgerLeaf.leaf_hash).order_by(LedgerLeaf.leaf_index)))
    start = len(hashes_hex)
    rows: list[tuple[int, CustodyEvent, str, str]] = []
    for i, e in enumerate(events):
        data = leaf_data(start + i, event_dict(e), late).decode("ascii")
        rows.append((start + i, e, data, hash_of(data.encode("ascii"))))
    sigs, version = ks.sign_batch(LEDGER_KEY_NAME, [entry_message(i, h) for i, _, _, h in rows])
    for (i, e, data, h), sig in zip(rows, sigs, strict=True):
        s.add(LedgerLeaf(leaf_index=i, custody_event_id=e.id, leaf_data=data, leaf_hash=h, signature=sig,
                         key_name=LEDGER_KEY_NAME, key_version=version, late=late, sequenced_at=now))
    size = start + len(rows)
    tree = MerkleTree([bytes.fromhex(h) for h in hashes_hex] + [bytes.fromhex(h) for _, _, _, h in rows])
    root = tree.root(size).hex()
    sig, hv = ks.sign(LEDGER_KEY_NAME, head_message(size, root, now))
    s.add(TreeHead(tree_size=size, root_hash=root, head_time=now, key_name=LEDGER_KEY_NAME, key_version=hv,
                   signature=sig))
    s.flush()
    return size


def sequence_new(sf: sessionmaker[Session], ks: KeyService, *, settle_seconds: float = 5.0,
                 now: datetime | None = None, batch: int = BATCH) -> SequenceResult:
    """Sequence settled events above the last sequenced id, in batches, until none are left."""
    result = SequenceResult()
    while True:
        now_ = now or utcnow()
        try:
            with sf() as s, s.begin():
                if not _lock(s):
                    result.status = "busy"
                    return result
                last = s.scalar(select(func.max(LedgerLeaf.custody_event_id))) or 0
                events = list(s.scalars(select(CustodyEvent).where(CustodyEvent.id > last)
                                        .order_by(CustodyEvent.id).limit(batch)))
                cutoff = now_ - timedelta(seconds=settle_seconds)
                settled: list[CustodyEvent] = []
                for e in events:
                    if e.occurred_at > cutoff:
                        break  # keep the order: nothing after a too-new event is taken
                    settled.append(e)
                if not settled:
                    result.tree_size = s.scalar(select(func.count()).select_from(LedgerLeaf)) or 0
                    return result
                result.tree_size = _append(s, ks, settled, False, now_)
                result.added += len(settled)
                result.status = "sequenced"
        except KeyError_:
            log.error("ledger: the log key could not sign; nothing was sequenced",
                      extra={"event": "ledger.signing_failed"})
            result.status = "signing_failed"
            return result
        except IntegrityError:
            log.error("ledger: another sequencer took the same index; trying again next run",
                      extra={"event": "ledger.conflict"})
            result.status = "conflict"
            return result
        if len(settled) < batch:
            return result


def sequence_late(sf: sessionmaker[Session], ks: KeyService, *, now: datetime | None = None) -> SequenceResult:
    """Give leaves to committed events that sit below the last sequenced id and have none."""
    result = SequenceResult()
    now_ = now or utcnow()
    try:
        with sf() as s, s.begin():
            if not _lock(s):
                result.status = "busy"
                return result
            last = s.scalar(select(func.max(LedgerLeaf.custody_event_id))) or 0
            has_leaf = select(LedgerLeaf.custody_event_id).where(
                LedgerLeaf.custody_event_id == CustodyEvent.id).exists()
            events = list(s.scalars(select(CustodyEvent).where(CustodyEvent.id < last, ~has_leaf)
                                    .order_by(CustodyEvent.id).limit(BATCH)))
            if not events:
                return result
            result.tree_size = _append(s, ks, events, True, now_)
            result.late = result.added = len(events)
            result.status = "sequenced"
            for e in events:
                log.warning("ledger: a custody event below the last sequenced id was sequenced late",
                            extra={"event": "ledger.late_entry", "custody_event_id": e.id})
    except KeyError_:
        log.error("ledger: the log key could not sign; late events were not sequenced",
                  extra={"event": "ledger.signing_failed"})
        result.status = "signing_failed"
    except IntegrityError:
        result.status = "conflict"
    return result
