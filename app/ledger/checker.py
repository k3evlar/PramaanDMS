"""The consistency checker (Phase 20). Read-only on the log tables except for adding alerts.

It re-derives everything from the current rows and the public keys, so a change made directly in
the database shows up. For every leaf:
- the leaf indices are contiguous from 0 (a missing leaf is a gap);
- the stored leaf data hashes to the stored leaf hash (an edited leaf);
- the entry signature verifies with the public key of its key version;
- the custody event row still exists (else: a deleted row) and rebuilding the leaf from the
  current row gives exactly the stored leaf data (else: an edited row).
For the tree heads:
- every head's signature verifies;
- the root recomputed from the current leaves for the head's size equals the head's root;
- each head is consistent with the one before it (a consistency proof from the current leaves,
  checked against the two stored roots);
- the leaves do not outnumber the latest head, and no head claims more leaves than exist.

Each problem becomes one row in `ledger_alerts` (once: the fingerprint is unique), is logged as an
error, and is returned. Alert details hold indices, event ids and hashes, never document content.
If the key service cannot be reached the signature checks cannot run: the result says so
(`complete` false) and no false alert is written.
"""

from __future__ import annotations

import base64
import binascii
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ..crypto.keys import LEDGER_KEY_NAME, KeyError_, KeyService
from ..custody.models import CustodyEvent
from ..db import utcnow
from .entries import entry_message, event_dict, hash_of, head_message, leaf_data
from .merkle import MerkleTree, verify_consistency
from .models import LedgerAlert, LedgerLeaf, TreeHead

log = logging.getLogger("pramaan.ledger")
CHUNK = 1000

KINDS = ("index_gap", "leaf_edited", "entry_signature_invalid", "row_deleted", "row_edited",
         "head_signature_invalid", "head_root_mismatch", "head_inconsistent", "leaves_missing",
         "leaves_beyond_head")


@dataclass
class CheckResult:
    ok: bool = True
    complete: bool = True
    leaves_checked: int = 0
    heads_checked: int = 0
    late_entries: int = 0
    new_alerts: int = 0
    alerts_total: int = 0
    problems: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def verify_signature(public: bytes | None, signature_b64: str, message: bytes) -> bool:
    if public is None:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(public).verify(base64.b64decode(signature_b64, validate=True), message)
        return True
    except (InvalidSignature, binascii.Error, ValueError):
        return False


def _hex_ok(s: str) -> bool:
    try:
        return len(bytes.fromhex(s)) == 32
    except ValueError:
        return False


def run_check(sf: sessionmaker[Session], ks: KeyService | None, *, now: datetime | None = None) -> CheckResult:
    res = CheckResult()
    now = now or utcnow()
    problems: list[tuple[str, str, dict[str, Any]]] = []  # kind, fingerprint, details

    def flag(kind: str, fingerprint: str, **details: Any) -> None:
        problems.append((kind, fingerprint, details))

    keys: dict[int, bytes] = {}
    if ks is None:
        res.complete = False
        res.errors.append("there is no key service, so signatures were not checked")
    else:
        try:
            keys = ks.public_keys(LEDGER_KEY_NAME)
        except KeyError_:
            res.complete = False
            res.errors.append("the key service could not be reached, so signatures were not checked")
    check_sigs = res.complete

    with sf() as s:
        hashes: list[bytes] = []
        expected = 0
        last_index = -1
        while True:
            leaves = list(s.scalars(select(LedgerLeaf).where(LedgerLeaf.leaf_index > last_index)
                                    .order_by(LedgerLeaf.leaf_index).limit(CHUNK)))
            if not leaves:
                break
            last_index = leaves[-1].leaf_index
            events = {e.id: e for e in s.scalars(select(CustodyEvent).where(
                CustodyEvent.id.in_([lf.custody_event_id for lf in leaves])))}
            for lf in leaves:
                if lf.leaf_index != expected:
                    flag("index_gap", f"index_gap:{expected}", expected_index=expected, found_index=lf.leaf_index)
                expected = lf.leaf_index + 1
                res.leaves_checked += 1
                if lf.late:
                    res.late_entries += 1
                try:
                    stored_hash_ok = _hex_ok(lf.leaf_hash) and hash_of(lf.leaf_data.encode("ascii")) == lf.leaf_hash
                except UnicodeEncodeError:
                    stored_hash_ok = False
                hashes.append(bytes.fromhex(lf.leaf_hash) if _hex_ok(lf.leaf_hash) else b"\x00" * 32)
                if not stored_hash_ok:
                    flag("leaf_edited", f"leaf_edited:{lf.leaf_index}:{lf.leaf_hash[:16]}", leaf_index=lf.leaf_index,
                         stored_hash=lf.leaf_hash)
                if check_sigs and not verify_signature(keys.get(lf.key_version), lf.signature,
                                                       entry_message(lf.leaf_index, lf.leaf_hash)):
                    flag("entry_signature_invalid", f"entry_signature_invalid:{lf.leaf_index}",
                         leaf_index=lf.leaf_index, key_version=lf.key_version)
                e = events.get(lf.custody_event_id)
                if e is None:
                    flag("row_deleted", f"row_deleted:{lf.custody_event_id}", leaf_index=lf.leaf_index,
                         custody_event_id=lf.custody_event_id, leaf_hash=lf.leaf_hash)
                    continue
                rebuilt = hash_of(leaf_data(lf.leaf_index, event_dict(e), lf.late))
                if rebuilt != lf.leaf_hash:
                    flag("row_edited", f"row_edited:{e.id}:{rebuilt[:16]}", leaf_index=lf.leaf_index,
                         custody_event_id=e.id, logged_hash=lf.leaf_hash, current_hash=rebuilt)

        tree = MerkleTree(hashes)
        heads = list(s.scalars(select(TreeHead).order_by(TreeHead.tree_size)))
        previous: TreeHead | None = None
        for h in heads:
            res.heads_checked += 1
            if check_sigs and not verify_signature(keys.get(h.key_version), h.signature,
                                                   head_message(h.tree_size, h.root_hash, h.head_time)):
                flag("head_signature_invalid", f"head_signature_invalid:{h.tree_size}", tree_size=h.tree_size,
                     key_version=h.key_version)
            if h.tree_size > tree.size:
                flag("leaves_missing", f"leaves_missing:{h.tree_size}", tree_size=h.tree_size, leaves=tree.size)
            elif h.tree_size >= 1 and _hex_ok(h.root_hash) and tree.root(h.tree_size).hex() != h.root_hash:
                flag("head_root_mismatch", f"head_root_mismatch:{h.tree_size}", tree_size=h.tree_size,
                     head_root=h.root_hash, leaves_root=tree.root(h.tree_size).hex())
            elif (previous is not None and previous.tree_size >= 1 and _hex_ok(h.root_hash)
                    and _hex_ok(previous.root_hash)):
                proof = tree.consistency_proof(previous.tree_size, h.tree_size)
                if not verify_consistency(previous.tree_size, h.tree_size, bytes.fromhex(previous.root_hash),
                                          bytes.fromhex(h.root_hash), proof):
                    flag("head_inconsistent", f"head_inconsistent:{previous.tree_size}:{h.tree_size}",
                         first=previous.tree_size, second=h.tree_size)
            previous = h
        if previous is not None and tree.size > previous.tree_size:
            flag("leaves_beyond_head", f"leaves_beyond_head:{tree.size}", leaves=tree.size,
                 latest_head_size=previous.tree_size)

    _store(sf, problems, res, now)
    return res


def _store(sf: sessionmaker[Session], problems: list[tuple[str, str, dict[str, Any]]], res: CheckResult,
           now: datetime) -> None:
    with sf() as s, s.begin():
        known = set(s.scalars(select(LedgerAlert.fingerprint)))
        for kind, fp, details in problems:
            res.problems.append({"kind": kind, "details": details})
            if fp in known:
                continue
            known.add(fp)
            s.add(LedgerAlert(kind=kind, fingerprint=fp, details=details, first_seen=now))
            res.new_alerts += 1
            log.error("ledger: the transparency log check found a problem",
                      extra={"event": "ledger.alert", "kind": kind, **{k: v for k, v in details.items()
                                                                       if isinstance(v, int | str)}})
        s.flush()
        res.alerts_total = s.scalar(select(func.count()).select_from(LedgerAlert)) or 0
    res.ok = not problems and res.complete
