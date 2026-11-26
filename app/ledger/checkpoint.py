"""The checkpoint kept outside the database (M4 review fix, D179).

Problem: someone with write access to the database but not to the signing key could delete the end of
`ledger_leaves` and `tree_heads`, edit those custody rows, and wait. The sequencer would sign the
edited rows as new events and every check would pass, because everything it looks at is in the
database. So after every new signed tree head the worker also keeps a checkpoint in two places the
database administrator does not control:

1. OpenBao KV `pramaan-kv/data/ledger_checkpoint` (only the worker token may write it);
2. one JSON line appended to `heads.jsonl` in the host folder `data/sth_exports` (mounted into the
   worker).

A checkpoint is the tree size, the root hash, the last custody event id in the tree, and the head's
time, key version and signature. Before sequencing and in every check, `check_checkpoints` asks:
does the database still hold a tree head with that size and root, all the leaves up to that size,
the same last event id, and is the current tree consistent with it (a consistency proof)? If not,
the sequencer stops (fail closed) and a `log_truncated` or `log_rewritten` alert is written. Every
checkpoint that exists is checked, so hiding a rewrite needs the database and both places.

What it does not catch: a rewrite of events that are not yet in a checkpointed head (the first one
or two sequencer runs), and an attacker who can change the database, OpenBao and the host folder.
Recovery after a hit: restore the database from a backup that contains the checkpointed head. The
alert stays. See docs/TRANSPARENCY_LOG.md.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ..crypto.keys import KeyService
from .alerts import Problem
from .entries import head_message, iso
from .merkle import MerkleTree, verify_consistency
from .models import LedgerLeaf, TreeHead

log = logging.getLogger("pramaan.ledger")
JSONL_NAME = "heads.jsonl"
LINE_FORMAT = "pramaan-sth-line-v1"
_TIME = "%Y-%m-%dT%H:%M:%S.%fZ"


@dataclass(frozen=True)
class Checkpoint:
    tree_size: int
    root_hash: str
    last_event_id: int
    head_time: str  # ISO, the time inside the signed head message
    key_name: str
    key_version: int
    signature: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(d: Any) -> Checkpoint | None:
        try:
            cp = Checkpoint(int(d["tree_size"]), str(d["root_hash"]), int(d["last_event_id"]), str(d["head_time"] if "head_time" in d else d["timestamp"]),
                            str(d["key_name"]), int(d["key_version"]), str(d["signature"]))
            bytes.fromhex(cp.root_hash)
            datetime.strptime(cp.head_time, _TIME)
        except (KeyError, TypeError, ValueError):
            return None
        return cp if cp.tree_size >= 1 and len(cp.root_hash) == 64 else None


class Checkpoints:
    """Reads and writes the two places. `jsonl` is the full path of heads.jsonl, or None (tests)."""

    def __init__(self, ks: KeyService, jsonl: Path | None) -> None:
        self.ks, self.jsonl = ks, jsonl

    def _last_line(self) -> Checkpoint | None:
        if self.jsonl is None or not self.jsonl.exists():
            return None
        last: Checkpoint | None = None
        for line in self.jsonl.read_text(encoding="utf-8").splitlines():
            try:
                cp = Checkpoint.from_dict(json.loads(line))
            except ValueError:
                continue
            if cp is not None:
                last = cp
        return last

    def read(self) -> list[Checkpoint]:
        """Every checkpoint that exists (OpenBao first). Raises KeyError_ if OpenBao cannot be read."""
        out: list[Checkpoint] = []
        kv = self.ks.checkpoint_read()
        if kv is not None:
            cp = Checkpoint.from_dict(kv)
            out.append(cp if cp is not None else Checkpoint(0, "", 0, "", "", 0, ""))  # unreadable: flagged
        if (line := self._last_line()) is not None:
            out.append(line)
        return out

    def write(self, cp: Checkpoint) -> None:
        """Bring both places up to `cp` (never backwards)."""
        have_kv = self.ks.checkpoint_read()
        kv_size = 0
        if have_kv is not None:
            try:
                kv_size = int(have_kv.get("tree_size", 0))
            except (TypeError, ValueError):
                kv_size = 0
        if kv_size < cp.tree_size:
            self.ks.checkpoint_write(cp.to_dict())
        if self.jsonl is not None:
            last = self._last_line()
            if last is None or last.tree_size < cp.tree_size:
                self.jsonl.parent.mkdir(parents=True, exist_ok=True)
                line = {"format": LINE_FORMAT, "timestamp": cp.head_time, "tree_size": cp.tree_size,
                        "root_hash": cp.root_hash, "last_event_id": cp.last_event_id, "key_name": cp.key_name,
                        "key_version": cp.key_version, "algorithm": "Ed25519", "signature": cp.signature}
                fd = os.open(self.jsonl, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
                with os.fdopen(fd, "a", encoding="utf-8") as f:
                    f.write(json.dumps(line, sort_keys=True) + "\n")

    def sync(self, sf: sessionmaker[Session]) -> Checkpoint | None:
        """Write a checkpoint for the newest tree head in the database, if it is newer than what is kept."""
        with sf() as s:
            head = s.scalar(select(TreeHead).order_by(TreeHead.tree_size.desc()).limit(1))
            if head is None:
                return None
            last_event = s.scalar(select(func.max(LedgerLeaf.custody_event_id))
                                  .where(LedgerLeaf.leaf_index < head.tree_size)) or 0
            cp = Checkpoint(head.tree_size, head.root_hash, last_event, iso(head.head_time), head.key_name,
                            head.key_version, head.signature)
        self.write(cp)
        return cp


def _parse_time(text: str) -> datetime:
    return datetime.strptime(text, _TIME).replace(tzinfo=timezone.utc)


def check_checkpoints(sf: sessionmaker[Session], cps: list[Checkpoint],
                      keys: dict[int, bytes] | None) -> list[Problem]:
    """Compare the database with the kept checkpoints. Empty list: all consistent."""
    from .checker import verify_signature  # late import: checker imports this module

    problems: list[Problem] = []
    if not cps:
        return problems
    with sf() as s:
        hashes: list[bytes] = []
        for h in s.scalars(select(LedgerLeaf.leaf_hash).order_by(LedgerLeaf.leaf_index)):
            try:
                hashes.append(bytes.fromhex(h))
            except ValueError:
                hashes.append(b"\x00" * 32)
        tree = MerkleTree(hashes)
        latest = s.scalar(select(TreeHead).order_by(TreeHead.tree_size.desc()).limit(1))
        for cp in cps:
            fp = f"{cp.tree_size}:{cp.root_hash[:16]}"
            if cp.tree_size < 1:
                problems.append(("checkpoint_invalid", "checkpoint_invalid:unreadable", {"where": "openbao"}))
                continue
            if keys is not None and not verify_signature(
                    keys.get(cp.key_version), cp.signature,
                    head_message(cp.tree_size, cp.root_hash, _parse_time(cp.head_time))):
                problems.append(("checkpoint_invalid", f"checkpoint_invalid:{fp}", {"tree_size": cp.tree_size}))
                continue
            details = {"checkpoint_size": cp.tree_size, "checkpoint_root": cp.root_hash, "leaves": tree.size}
            if tree.size < cp.tree_size:
                problems.append(("log_truncated", f"log_truncated:{fp}", details))
                continue
            head = s.scalar(select(TreeHead).where(TreeHead.tree_size == cp.tree_size))
            if head is None:
                problems.append(("log_truncated", f"log_truncated:{fp}", {**details, "reason": "tree head missing"}))
                continue
            if head.root_hash != cp.root_hash or tree.root(cp.tree_size).hex() != cp.root_hash:
                problems.append(("log_rewritten", f"log_rewritten:{fp}",
                                 {**details, "database_head_root": head.root_hash,
                                  "leaves_root": tree.root(cp.tree_size).hex()}))
                continue
            last_event = s.scalar(select(func.max(LedgerLeaf.custody_event_id))
                                  .where(LedgerLeaf.leaf_index < cp.tree_size)) or 0
            if last_event != cp.last_event_id:
                problems.append(("log_rewritten", f"log_rewritten:{fp}:event",
                                 {**details, "last_event_id": last_event,
                                  "checkpoint_last_event_id": cp.last_event_id}))
                continue
            if latest is not None and latest.tree_size > cp.tree_size:
                ok = False
                if latest.tree_size <= tree.size:
                    try:
                        ok = verify_consistency(cp.tree_size, latest.tree_size, bytes.fromhex(cp.root_hash),
                                                bytes.fromhex(latest.root_hash),
                                                tree.consistency_proof(cp.tree_size, latest.tree_size))
                    except ValueError:
                        ok = False
                if not ok:
                    problems.append(("log_rewritten", f"log_rewritten:{fp}:consistency",
                                     {**details, "latest_head_size": latest.tree_size}))
    return problems
