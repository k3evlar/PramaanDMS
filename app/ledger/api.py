"""The transparency log for Auditors (Phase 20). nginx serves it under /api/ledger/.

    GET  /ledger/tree-head                           the latest signed tree head
    GET  /ledger/tree-heads?limit=&offset=           signed tree heads, oldest first
    GET  /ledger/entries?start=&end=                 leaf data and hashes, [start, end)
    GET  /ledger/proof/inclusion?index=&size=        inclusion proof against the tree head of that size
    GET  /ledger/proof/consistency?first=&second=    consistency proof between two tree heads
    GET  /ledger/alerts                              problems the checker found
    POST /ledger/check                               run the checker now
    GET  /ledger/public-keys                         public keys of the log key; no sign-in

Only the Auditor role reads the log (like GET /custody/events); a refused request is logged by the
AccessDenied handler. Proofs are given only for the sizes of signed tree heads, so each proof ties
to a signature. The API cannot sign with the log key: the worker's sequencer does.
`tools/verify_ledger.py` checks every response of this module without importing `app/`.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import AUDIT_ROLES, Actor, current_actor
from ..crypto.keys import LEDGER_KEY_NAME, KeyError_
from ..custody.events import record
from ..deps import client_ip, session_factory
from ..errors import AccessDenied, ApiError
from .checker import run_check
from .export import head_out, keys_out
from .merkle import MerkleTree
from .models import LedgerAlert, LedgerLeaf, TreeHead

router = APIRouter(prefix="/ledger", tags=["ledger"])
ActorDep = Annotated[Actor, Depends(current_actor)]
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]
MAX_ENTRIES = 500


def _auditor_only(actor: ActorDep) -> Actor:
    """Runs before the query parameters are checked, so a refused role gets a 403 (and a logged refusal),
    never a 422 that would show which parameters a route takes."""
    if actor.role not in AUDIT_ROLES:
        raise AccessDenied("role_not_allowed", "Only an Auditor reads the transparency log.", actor)
    return actor


AuditorDep = Annotated[Actor, Depends(_auditor_only)]


def _head_for_size(s: Session, size: int) -> TreeHead:
    h = s.scalar(select(TreeHead).where(TreeHead.tree_size == size))
    if h is None:
        raise ApiError(404, "no_tree_head_for_size", f"There is no signed tree head of size {size}. "
                                                     "Proofs are given for the sizes of signed tree heads.")
    return h


def _tree(s: Session, size: int) -> MerkleTree:
    hashes = list(s.scalars(select(LedgerLeaf.leaf_hash).where(LedgerLeaf.leaf_index < size)
                            .order_by(LedgerLeaf.leaf_index)))
    if len(hashes) != size:
        raise ApiError(409, "log_incomplete", "The log has fewer leaves than the tree head says. Run the check.")
    return MerkleTree([bytes.fromhex(h) for h in hashes])


def _view(s: Session, actor: Actor, request: Request, what: str, **details: Any) -> None:
    record(s, "ledger.viewed", actor, client_ip=client_ip(request), details={"what": what, **details})


@router.get("/public-keys")
def public_keys(request: Request) -> dict[str, Any]:
    ks = request.app.state.key_service
    if ks is None:
        raise ApiError(503, "key_service_unavailable", "There is no key service in this server.")
    try:
        return {"ledger_key": keys_out(ks.public_keys(LEDGER_KEY_NAME))}
    except KeyError_:
        raise ApiError(503, "key_service_unavailable", "The key service could not be reached.") from None


@router.get("/tree-head")
def tree_head(request: Request, actor: AuditorDep, sf: SessionsDep) -> dict[str, Any]:
    with sf() as s, s.begin():
        h = s.scalar(select(TreeHead).order_by(TreeHead.tree_size.desc()).limit(1))
        if h is None:
            raise ApiError(404, "no_tree_head", "The log has no signed tree head yet.")
        out = {"tree_head": head_out(h), "alerts_total": s.scalar(select(func.count()).select_from(LedgerAlert)),
               "leaves": s.scalar(select(func.count()).select_from(LedgerLeaf))}
        _view(s, actor, request, "tree-head")
        return out


@router.get("/tree-heads")
def tree_heads(request: Request, actor: AuditorDep, sf: SessionsDep,
               limit: Annotated[int, Query(ge=1, le=500)] = 100,
               offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0) -> dict[str, Any]:
    with sf() as s, s.begin():
        rows = list(s.scalars(select(TreeHead).order_by(TreeHead.tree_size).offset(offset).limit(limit + 1)))
        _view(s, actor, request, "tree-heads", offset=offset)
        return {"tree_heads": [head_out(h) for h in rows[:limit]], "more": len(rows) > limit}


@router.get("/entries")
def entries(request: Request, actor: AuditorDep, sf: SessionsDep,
            start: Annotated[int, Query(ge=0, le=10_000_000_000)] = 0,
            end: Annotated[int | None, Query(ge=0, le=10_000_000_000)] = None) -> dict[str, Any]:
    end = start + 100 if end is None else end
    if end < start or end - start > MAX_ENTRIES:
        raise ApiError(422, "invalid_range", f"end must be at least start and at most {MAX_ENTRIES} entries apart.")
    with sf() as s, s.begin():
        rows = list(s.scalars(select(LedgerLeaf).where(LedgerLeaf.leaf_index >= start, LedgerLeaf.leaf_index < end)
                              .order_by(LedgerLeaf.leaf_index)))
        _view(s, actor, request, "entries", start=start, end=end)
        return {"start": start, "end": end, "entries": [
            {"index": r.leaf_index, "custody_event_id": r.custody_event_id, "leaf_data": r.leaf_data,
             "leaf_hash": r.leaf_hash, "signature": r.signature, "key_name": r.key_name,
             "key_version": r.key_version, "late": r.late, "sequenced_at": r.sequenced_at} for r in rows]}


@router.get("/proof/inclusion")
def inclusion(request: Request, actor: AuditorDep, sf: SessionsDep,
              index: Annotated[int, Query(ge=0, le=10_000_000_000)],
              size: Annotated[int | None, Query(ge=1, le=10_000_000_000)] = None) -> dict[str, Any]:
    with sf() as s, s.begin():
        if size is None:
            latest = s.scalar(select(func.max(TreeHead.tree_size)))
            if latest is None:
                raise ApiError(404, "no_tree_head", "The log has no signed tree head yet.")
            size = int(latest)
        head = _head_for_size(s, size)
        if index >= size:
            raise ApiError(422, "invalid_index", "index must be smaller than size.")
        tree = _tree(s, size)
        leaf = s.get(LedgerLeaf, index)
        if leaf is None:
            raise ApiError(404, "no_such_entry", "No such entry.")
        _view(s, actor, request, "proof.inclusion", index=index, size=size)
        return {"index": index, "tree_size": size, "leaf_data": leaf.leaf_data, "leaf_hash": leaf.leaf_hash,
                "proof": [h.hex() for h in tree.inclusion_proof(index, size)], "root_hash": head.root_hash,
                "tree_head": head_out(head)}


@router.get("/proof/consistency")
def consistency(request: Request, actor: AuditorDep, sf: SessionsDep,
                first: Annotated[int, Query(ge=1, le=10_000_000_000)],
                second: Annotated[int, Query(ge=1, le=10_000_000_000)]) -> dict[str, Any]:
    if first > second:
        raise ApiError(422, "invalid_sizes", "first must not be larger than second.")
    with sf() as s, s.begin():
        h1, h2 = _head_for_size(s, first), _head_for_size(s, second)
        tree = _tree(s, second)
        _view(s, actor, request, "proof.consistency", first=first, second=second)
        return {"first": first, "second": second, "proof": [h.hex() for h in tree.consistency_proof(first, second)],
                "first_root": h1.root_hash, "second_root": h2.root_hash,
                "first_head": head_out(h1), "second_head": head_out(h2)}


@router.get("/alerts")
def alerts(request: Request, actor: AuditorDep, sf: SessionsDep,
           limit: Annotated[int, Query(ge=1, le=500)] = 100) -> dict[str, Any]:
    with sf() as s, s.begin():
        rows = list(s.scalars(select(LedgerAlert).order_by(LedgerAlert.id.desc()).limit(limit)))
        total = s.scalar(select(func.count()).select_from(LedgerAlert))
        _view(s, actor, request, "alerts")
        return {"total": total, "alerts": [{"id": a.id, "kind": a.kind, "details": a.details,
                                            "first_seen": a.first_seen} for a in rows]}


@router.post("/check")
def check(request: Request, actor: AuditorDep, sf: SessionsDep) -> dict[str, Any]:
    res = run_check(sf, request.app.state.key_service)
    with sf() as s, s.begin():
        record(s, "ledger.checked", actor, client_ip=client_ip(request),
               details={"ok": res.ok, "leaves_checked": res.leaves_checked, "heads_checked": res.heads_checked,
                        "new_alerts": res.new_alerts, "problems": len(res.problems)})
    return {"ok": res.ok, "complete": res.complete, "leaves_checked": res.leaves_checked,
            "heads_checked": res.heads_checked, "late_entries": res.late_entries, "new_alerts": res.new_alerts,
            "alerts_total": res.alerts_total, "problems": res.problems, "errors": res.errors}
