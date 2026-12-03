"""Tamper window endpoints (Phase 24). nginx serves them under /api/.

GET /documents/{document_id}/tamper-window?copy_id=QC-XXXX-XXXX
GET /documents/{document_id}/tamper-window/proofs/{event_id}
GET /documents/{document_id}/backdating?version_no=N   (Phase 25, case members with a read role)

The window is open to the people who may read the document's custody timeline: IO, Supervisor and Court Clerk members of
the case, and Auditors (app/investigate/tamper_window.py). The proof route gives an inclusion proof for one custody event in
the same shape as `GET /ledger/proof/inclusion` (which only Auditors may call), together with the answer of the server's own
check of it, so a case member can check a proof without the Auditor routes. Save the JSON and run
`python tools/verify_ledger.py inclusion --proof proof.json --pubkey key.json` to check it without trusting the server.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import AUDIT_ROLES, READ_ROLES, Actor, current_actor
from ..cases.service import require_member
from ..crypto.keys import LEDGER_KEY_NAME, KeyError_
from ..custody.events import record
from ..custody.models import CustodyEvent
from ..deps import client_ip, session_factory
from ..errors import AccessDenied, ApiError
from ..evidence.models import Document
from ..ledger.api import _tree
from ..ledger.checker import verify_signature
from ..ledger.entries import head_message
from ..ledger.export import head_out
from ..ledger.merkle import leaf_hash, verify_inclusion
from ..ledger.models import LedgerLeaf, TreeHead
from ..verify.qr import COPY_ID_RE
from . import backdating, tamper_window

router = APIRouter(tags=["investigate"])
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]


def _reader(actor: Annotated[Actor, Depends(current_actor)]) -> Actor:
    if actor.role not in READ_ROLES | AUDIT_ROLES:
        raise AccessDenied("role_not_allowed", "Your role cannot read a tamper window.", actor)
    return actor


ReaderDep = Annotated[Actor, Depends(_reader)]


@router.get("/documents/{document_id}/tamper-window")
def get_window(document_id: uuid.UUID, request: Request, actor: ReaderDep, sf: SessionsDep,
               copy_id: Annotated[str | None, Query(max_length=16)] = None) -> dict[str, Any]:
    if copy_id is not None and not COPY_ID_RE.match(copy_id):
        raise ApiError(404, "copy_not_found", "No such copy of this document.")
    return tamper_window.window(sf, actor, document_id, copy_id, client_ip(request))


@router.get("/documents/{document_id}/tamper-window/proofs/{event_id}")
def get_proof(document_id: uuid.UUID, event_id: int, request: Request, actor: ReaderDep, sf: SessionsDep) -> dict[str, Any]:
    ks = request.app.state.key_service
    with sf() as s, s.begin():
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        if actor.role not in AUDIT_ROLES:
            require_member(s, actor, doc.case_id, READ_ROLES)
        ev = s.get(CustodyEvent, event_id)
        if ev is None or (ev.document_id != document_id and ev.case_id != doc.case_id):
            raise ApiError(404, "event_not_found", "No such event for this document.")
        leaf = s.scalar(select(LedgerLeaf).where(LedgerLeaf.custody_event_id == event_id))
        sizes = sorted(s.scalars(select(TreeHead.tree_size)))
        size = next((n for n in sizes if leaf is not None and n > leaf.leaf_index), None)
        if leaf is None or size is None:
            raise ApiError(409, "not_yet_in_the_log", "This event is not in a signed tree head yet. Try again in a minute.")
        head = s.scalar(select(TreeHead).where(TreeHead.tree_size == size))
        tree = _tree(s, size)
        proof = [h.hex() for h in tree.inclusion_proof(leaf.leaf_index, size)]
        checks: dict[str, bool] = {
            "leaf_hash_matches_leaf_data": leaf_hash(leaf.leaf_data.encode("ascii")).hex() == leaf.leaf_hash,
            "proof_leads_to_the_root": verify_inclusion(bytes.fromhex(leaf.leaf_hash), leaf.leaf_index, size,
                                                        [bytes.fromhex(p) for p in proof], bytes.fromhex(head.root_hash)),  # type: ignore[union-attr]
        }
        signed = None
        if ks is not None:
            try:
                keys = ks.public_keys(LEDGER_KEY_NAME)
                signed = verify_signature(keys.get(head.key_version), head.signature,  # type: ignore[union-attr]
                                          head_message(head.tree_size, head.root_hash, head.head_time))  # type: ignore[union-attr]
            except KeyError_:
                signed = None
        checks["tree_head_signature_valid"] = bool(signed)
        out = {"event_id": event_id, "index": leaf.leaf_index, "tree_size": size, "leaf_data": leaf.leaf_data,
               "leaf_hash": leaf.leaf_hash, "proof": proof, "root_hash": head.root_hash,  # type: ignore[union-attr]
               "tree_head": head_out(head),  # type: ignore[arg-type]
               "verified": {"ok": all(checks.values()), "checks": checks,
                            "message": (f"Entry {leaf.leaf_index} is in the tree of size {size}, and its head is signed." if all(checks.values())
                                        else "The proof did not check out." + ("" if signed is not None else " The key service could not be reached so the signature was not checked."))}}
        record(s, "tamper_window.viewed", actor, case_id=doc.case_id, document_id=document_id, client_ip=client_ip(request),
               details={"proof_for_event": event_id, "ok": out["verified"]["ok"]})  # type: ignore[index]
        return out



@router.get("/documents/{document_id}/backdating")
def get_backdating(document_id: uuid.UUID, request: Request, actor: Annotated[Actor, Depends(current_actor)], sf: SessionsDep,
                   version_no: Annotated[int | None, Query(ge=1)] = None) -> dict[str, Any]:
    """Date checks of one version (the latest by default). Case members with a read role only (Phase 25)."""
    return backdating.read(sf, actor, document_id, version_no, request.app.state.settings.backdating_max_days, client_ip(request))
