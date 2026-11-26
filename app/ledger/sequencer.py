"""The sequencer (Phase 20): turns custody events into signed log leaves, in the background.

It runs in the worker (task `pramaan.ledger_sequence`), never in the request path. One run, in one
transaction (and under one database lock, so two runs cannot overlap):

0. Check the database against the checkpoint kept outside it (app/ledger/checkpoint.py). If the log
   was truncated or rewritten, write an alert and stop (status `halted`): nothing is signed until an
   operator restores the database.
1. Take custody events with an id above the last sequenced one, in id order, up to the highest id the
   PREVIOUS run saw (`ledger_state.prev_max_id`). Database ids can commit out of order, so every event
   has had one full run interval to commit before it is taken. The clock and `occurred_at` play no
   part: a row with a far-future time cannot block the queue (the checker raises `future_timestamp`).
2. Build each leaf (app/ledger/entries.py), hash it, sign all entries in one Transit batch call.
3. Add the leaves, compute the new root over all leaves, sign a tree head, store it. Commit. Then
   write the checkpoint to OpenBao and heads.jsonl.

If signing fails, nothing is stored, the time it started to fail is kept, and the next run tries
again (fail closed for the log, never for the request; the checker alerts when it lasts too long).
`sequence_late` finds committed events with an id below the last sequenced one and no leaf (a slow
commit, or a row inserted by hand), and gives them the next index, marked `late`. A late leaf is
recorded in the open, not treated as tampering. It runs the same checkpoint check first, so a
truncated log is never "caught up" by re-signing the removed events.

Limit (docs/TRANSPARENCY_LOG.md): a custody event can still be edited until it is sequenced: one to
two run intervals (10 to 20 seconds with the default schedule). After that the leaf pins it, and
once the checkpoint is written, removing the leaf is caught too. Each run reads all leaf hashes to
build the new root, so a run costs time in proportion to the log size (fine for this project's scale).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from ..crypto.keys import LEDGER_KEY_NAME, KeyError_, KeyService
from ..custody.models import CustodyEvent
from ..db import utcnow
from .alerts import store_alerts
from .checkpoint import JSONL_NAME, Checkpoints, check_checkpoints
from .entries import entry_message, event_dict, hash_of, head_message, leaf_data
from .merkle import MerkleTree
from .models import LedgerLeaf, LedgerState, TreeHead

log = logging.getLogger("pramaan.ledger")
BATCH = 500
LOCK_ID = 7_020_001  # advisory lock number for sequencing (PostgreSQL)


@dataclass
class SequenceResult:
    added: int = 0
    late: int = 0
    tree_size: int = 0
    # idle, sequenced, busy, signing_failed, conflict, halted (checkpoint mismatch), checkpoint_unavailable
    status: str = "idle"


def _lock(s: Session) -> bool:
    """One sequencer at a time. PostgreSQL: a transaction-level advisory lock; other databases (tests): none."""
    if s.get_bind().dialect.name != "postgresql":
        return True
    return bool(s.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": LOCK_ID}).scalar())


def _state(s: Session, now: datetime) -> LedgerState:
    st = s.get(LedgerState, 1)
    if st is None:
        st = LedgerState(id=1, prev_max_id=0, last_clean_at=now)
        s.add(st)
        s.flush()
    return st


def checkpoint_store(ks: KeyService, export_dir: str | Path | None) -> Checkpoints:
    """The checkpoint places for the worker: OpenBao KV and `heads.jsonl` in the export folder."""
    return Checkpoints(ks, Path(export_dir) / JSONL_NAME if export_dir else None)


def guard(sf: sessionmaker[Session], ks: KeyService, checkpoints: Checkpoints | None,
          result: SequenceResult, now: datetime) -> bool:
    """True when it is safe to sequence. False: the log does not match the checkpoint (alert written,
    status `halted`) or the checkpoint cannot be read (status `checkpoint_unavailable`, no alert)."""
    if checkpoints is None:
        return True
    try:
        cps = checkpoints.read()
        keys = ks.public_keys(LEDGER_KEY_NAME) if cps else None
    except KeyError_:
        log.error("ledger: the checkpoint could not be read; nothing was sequenced",
                  extra={"event": "ledger.checkpoint_unavailable"})
        result.status = "checkpoint_unavailable"
        return False
    problems = check_checkpoints(sf, cps, keys)
    if problems:
        store_alerts(sf, problems, now)
        log.error("ledger: the log does not match the checkpoint kept outside the database; sequencing is stopped",
                  extra={"event": "ledger.halted", "kinds": ",".join(sorted({k for k, _, _ in problems}))})
        result.status = "halted"
        return False
    return True


def _sync(sf: sessionmaker[Session], checkpoints: Checkpoints | None) -> None:
    """Keep the checkpoint up to date. A failure is logged; the next run tries again."""
    if checkpoints is None:
        return
    try:
        checkpoints.sync(sf)
    except (KeyError_, OSError):
        log.error("ledger: the checkpoint could not be written; the next run tries again",
                  extra={"event": "ledger.checkpoint_write_failed"})


def _unsequenced_exists(s: Session, limit: int) -> bool:
    has_leaf = select(LedgerLeaf.custody_event_id).where(LedgerLeaf.custody_event_id == CustodyEvent.id).exists()
    return s.scalar(select(CustodyEvent.id).where(CustodyEvent.id <= limit, ~has_leaf).limit(1)) is not None


def _note_signing_failed(sf: sessionmaker[Session], now: datetime) -> None:
    with sf() as s, s.begin():
        st = _state(s, now)
        if st.signing_failed_since is None:
            st.signing_failed_since = now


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


def sequence_new(sf: sessionmaker[Session], ks: KeyService, *, checkpoints: Checkpoints | None = None,
                 immediate: bool = False, now: datetime | None = None, batch: int = BATCH) -> SequenceResult:
    """Sequence events above the last sequenced id, up to the highest id the previous run saw, in
    batches, until none are left. `immediate` (tests, operator catch-up): take everything committed now."""
    result = SequenceResult()
    if not guard(sf, ks, checkpoints, result, now or utcnow()):
        return result
    limit: int | None = None
    run_max = 0
    while True:
        now_ = now or utcnow()
        try:
            with sf() as s, s.begin():
                if not _lock(s):
                    result.status = "busy"
                    return result
                st = _state(s, now_)
                if limit is None:
                    run_max = s.scalar(select(func.max(CustodyEvent.id))) or 0
                    limit = run_max if immediate else st.prev_max_id
                last = s.scalar(select(func.max(LedgerLeaf.custody_event_id))) or 0
                settled = list(s.scalars(select(CustodyEvent).where(CustodyEvent.id > last, CustodyEvent.id <= limit)
                                         .order_by(CustodyEvent.id).limit(batch)))
                if settled:
                    result.tree_size = _append(s, ks, settled, False, now_)
                    result.added += len(settled)
                    result.status = "sequenced"
                else:
                    result.tree_size = s.scalar(select(func.count()).select_from(LedgerLeaf)) or 0
                st.prev_max_id = max(st.prev_max_id, run_max)
                st.signing_failed_since = None
                if len(settled) < batch and not _unsequenced_exists(s, limit):
                    st.last_clean_at = now_
        except KeyError_:
            log.error("ledger: the log key could not sign; nothing was sequenced",
                      extra={"event": "ledger.signing_failed"})
            _note_signing_failed(sf, now_)
            result.status = "signing_failed"
            _sync(sf, checkpoints)
            return result
        except IntegrityError:
            log.error("ledger: another sequencer took the same index; trying again next run",
                      extra={"event": "ledger.conflict"})
            result.status = "conflict"
            return result
        if len(settled) < batch:
            _sync(sf, checkpoints)  # also brings up to date a checkpoint that failed to write last time
            return result


def sequence_late(sf: sessionmaker[Session], ks: KeyService, *, checkpoints: Checkpoints | None = None,
                  now: datetime | None = None) -> SequenceResult:
    """Give leaves to committed events that sit below the last sequenced id and have none."""
    result = SequenceResult()
    now_ = now or utcnow()
    if not guard(sf, ks, checkpoints, result, now_):
        return result  # a truncated log must not "catch up": events at or below the checkpoint are not re-signed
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
        _note_signing_failed(sf, now_)
        result.status = "signing_failed"
    except IntegrityError:
        result.status = "conflict"
    if result.status == "sequenced":
        _sync(sf, checkpoints)
    return result
