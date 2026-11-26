"""Phase 21: custody timeline, legal hold, archive. Real app on SQLite, real approvals, no stand-ins."""

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest
from sqlalchemy import delete, insert, select, update

from app.access.models import ApprovalRequest
from app.custody.holds_models import ArchiveRecord, LegalHold, LegalHoldRelease
from app.custody.labels import LABELS
from app.custody.models import EVENT_TYPES, CustodyEvent
from app.crypto.keys import LocalKeyService
from app.ledger.sequencer import sequence_new

from . import samples
from .conftest import Api

IO, SHO, CLK, AUD = ("io.rao", "IO"), ("sho.patel", "SUPERVISOR"), ("clerk.mehta", "CLERK"), ("aud.nair", "AUDITOR")
ADM, SHO2, IO2 = ("adm.one", "ADMIN"), ("sho.other", "SUPERVISOR"), ("io.other", "IO")
REASON = "Court order received for this case"


class World:
    def __init__(self, api: Api) -> None:
        self.api = api
        for u in (IO, SHO, CLK, AUD, ADM, SHO2, IO2):
            api.account(*u)
        self.case = self.post("/cases", IO, json={"title": "Theft at Hill Road"}).json()["id"]
        for u in (SHO, CLK):
            assert self.post(f"/cases/{self.case}/members", IO, json={"user_id": u[0], "role": u[1]}).status_code == 201
        r = api.client.post(f"/cases/{self.case}/documents", headers=api.as_user(*IO),
                            data={"doc_type": "FIR", "title": "FIR 1/2026"},
                            files={"file": ("fir.pdf", samples.pdf(), "application/pdf")})
        assert r.status_code == 201, r.text
        self.doc = r.json()["document_id"]

    def post(self, path: str, who: tuple[str, str], **kw: Any) -> Any:
        return self.api.client.post(path, headers=self.api.as_user(*who), **kw)

    def get(self, path: str, who: tuple[str, str]) -> Any:
        return self.api.client.get(path, headers=self.api.as_user(*who))

    def hold(self, who: tuple[str, str] = IO) -> Any:
        return self.post(f"/documents/{self.doc}/legal-hold", who, json={"reason": REASON})

    def ask(self, action: str, target: str, who: tuple[str, str] = IO) -> Any:
        return self.post("/approvals", who, json={"action": action, "target": target, "case_id": self.case,
                                                  "reason": "Needed for the investigation file"})

    def decide(self, rid: str, who: tuple[str, str], verb: str = "approve") -> Any:
        return self.post(f"/approvals/{rid}/{verb}", who, json={"note": "checked"})

    def detail(self, who: tuple[str, str] = IO) -> dict[str, Any]:
        return self.get(f"/documents/{self.doc}", who).json()  # type: ignore[no-any-return]

    def release_hold(self) -> str:
        hold_id = self.detail()["legal_hold_id"]
        rid = self.ask("legal_hold.release", hold_id).json()["id"]
        assert self.decide(rid, SHO).status_code == 200
        assert self.post(f"/approvals/{rid}/execute", IO).status_code == 200
        return hold_id  # type: ignore[no-any-return]

    def archive(self) -> None:
        rid = self.ask("document.archive", self.doc).json()["id"]
        assert self.decide(rid, SHO).status_code == 200
        assert self.post(f"/approvals/{rid}/execute", IO).status_code == 200


@pytest.fixture
def w(make_api) -> World:  # type: ignore[no-untyped-def]
    return World(make_api(auth_secret_key="test-only-auth-key-" + "x" * 32, key_service=LocalKeyService()))


# ---- labels ---------------------------------------------------------------------------------

def test_every_custody_event_type_has_a_label() -> None:
    assert [t for t in EVENT_TYPES if not LABELS.get(t)] == []
    assert set(LABELS) <= set(EVENT_TYPES)  # no label for a type that does not exist


# ---- timeline -------------------------------------------------------------------------------

def test_timeline_has_labels_actor_reason_and_log_index(w: World) -> None:
    w.get(f"/documents/{w.doc}", IO)
    assert w.hold().status_code == 201
    r = w.get(f"/documents/{w.doc}/custody", IO)
    assert r.status_code == 200, r.text
    ev = r.json()["events"]
    types = [e["event_type"] for e in ev]
    assert types[0] == "document.uploaded" and "document.viewed" in types and "legal_hold.placed" in types
    placed = next(e for e in ev if e["event_type"] == "legal_hold.placed")
    assert placed["label"] == "Legal hold placed" and placed["actor_id"] == IO[0] and placed["actor_role"] == "IO"
    assert placed["reason"] == REASON and placed["log_index"] is None and placed["log_status"] == "not yet in the log"
    assert all(e["label"] for e in ev)


def test_sequenced_events_show_their_log_index(w: World) -> None:
    ks = LocalKeyService()
    w.get(f"/documents/{w.doc}", IO)
    sequence_new(w.api.sf, ks, settle_seconds=0)
    ev = w.get(f"/documents/{w.doc}/custody", IO).json()["events"]
    up = next(e for e in ev if e["event_type"] == "document.uploaded")
    assert isinstance(up["log_index"], int) and up["log_status"] == "in the log"
    with w.api.sf() as s:
        from app.ledger.models import LedgerLeaf
        assert s.scalar(select(LedgerLeaf.custody_event_id).where(LedgerLeaf.leaf_index == up["log_index"])) == up["id"]


def test_who_may_read_the_timeline(w: World) -> None:
    for who in (IO, SHO, CLK, AUD):
        assert w.get(f"/documents/{w.doc}/custody", who).status_code == 200, who
    assert w.get(f"/documents/{w.doc}/custody", ADM).status_code == 403
    assert w.get(f"/documents/{w.doc}/custody", IO2).status_code == 403  # an IO of another case
    assert w.api.client.get(f"/documents/{w.doc}/custody").status_code == 401


def test_reading_the_timeline_is_a_custody_event(w: World) -> None:
    w.get(f"/documents/{w.doc}/custody", AUD)
    ev = [e for e in w.api.events("document.custody_viewed")]
    assert len(ev) == 1 and ev[0].actor_id == AUD[0] and str(ev[0].document_id) == w.doc
    again = w.get(f"/documents/{w.doc}/custody", IO).json()["events"]
    assert any(e["event_type"] == "document.custody_viewed" and e["actor_id"] == AUD[0] for e in again)


def test_timeline_holds_no_document_content(w: World) -> None:
    text = w.get(f"/documents/{w.doc}/custody", AUD).text
    assert "FIR 1/2026" not in text  # the title is document data; events hold ids, hashes and sizes


# ---- legal hold -----------------------------------------------------------------------------

def test_hold_shows_in_detail_and_list(w: World) -> None:
    assert w.detail()["legal_hold_active"] is False and w.detail()["archived"] is False
    r = w.hold()
    assert r.status_code == 201 and r.json()["placed_by"] == IO[0]
    d = w.detail(CLK)
    assert d["legal_hold_active"] is True and d["legal_hold_id"] == r.json()["id"] and d["legal_hold_since"]
    lst = w.get(f"/cases/{w.case}/documents", IO).json()
    assert lst[0]["legal_hold_active"] is True and lst[0]["archived"] is False
    assert w.hold().status_code == 409  # one active hold at a time


def test_hold_needs_a_reason_and_an_io_or_supervisor_member(w: World) -> None:
    path = f"/documents/{w.doc}/legal-hold"
    assert w.post(path, IO, json={"reason": "short"}).status_code == 422
    assert w.post(path, IO, json={}).status_code == 422
    assert w.post(path, CLK, json={"reason": REASON}).status_code == 403
    assert w.post(path, AUD, json={"reason": REASON}).status_code == 403
    assert w.post(path, ADM, json={"reason": REASON}).status_code == 403
    r = w.post(path, IO2, json={"reason": REASON})
    assert r.status_code == 403 and r.json()["error"] == "not_a_member"
    assert w.post(path, SHO, json={"reason": REASON}).status_code == 201  # a Supervisor member may


def test_a_hold_blocks_archive(w: World) -> None:
    assert w.hold().status_code == 201
    r = w.ask("document.archive", w.doc)
    assert r.status_code == 409 and r.json()["error"] == "legal_hold_active"


def test_a_hold_that_arrives_before_execution_still_blocks_archive(w: World) -> None:
    rid = w.ask("document.archive", w.doc).json()["id"]
    assert w.decide(rid, SHO).status_code == 200
    with w.api.sf() as s, s.begin():  # a hold that slipped in past the request-time check
        s.add(LegalHold(document_id=uuid.UUID(w.doc), placed_by=IO[0], role="IO", reason=REASON))
    r = w.post(f"/approvals/{rid}/execute", IO)
    assert r.status_code == 409 and r.json()["error"] == "legal_hold_active"
    assert w.detail()["archived"] is False


def test_a_hold_cannot_be_placed_while_an_archive_request_is_open(w: World) -> None:
    rid = w.ask("document.archive", w.doc).json()["id"]
    r = w.hold()
    assert r.status_code == 409 and r.json()["error"] == "archive_request_open"
    assert w.post(f"/approvals/{rid}/cancel", IO).status_code == 200  # withdrawn: a hold may be placed
    assert w.hold().status_code == 201


# ---- release needs two people ---------------------------------------------------------------

def test_release_by_the_same_person_is_refused(w: World) -> None:
    w.hold()
    hold_id = w.detail()["legal_hold_id"]
    rid = w.ask("legal_hold.release", hold_id).json()["id"]
    assert w.decide(rid, IO).status_code == 403  # the one who asked, and an IO
    sup = w.ask("legal_hold.release", hold_id, SHO)
    assert sup.status_code == 409  # already requested by the IO: one open request per hold
    assert w.post(f"/approvals/{rid}/cancel", IO).status_code == 200
    rid2 = w.ask("legal_hold.release", hold_id, SHO).json()["id"]
    r = w.decide(rid2, SHO)  # a Supervisor approving their own request
    assert r.status_code == 403 and r.json()["error"] == "own_request"
    assert w.detail()["legal_hold_active"] is True


def test_release_without_approval_fails(w: World) -> None:
    w.hold()
    rid = w.ask("legal_hold.release", w.detail()["legal_hold_id"]).json()["id"]
    r = w.post(f"/approvals/{rid}/execute", IO)  # pending, never approved
    assert r.status_code == 409 and r.json()["error"] == "not_approved"
    assert w.detail()["legal_hold_active"] is True
    with w.api.sf() as s:
        assert s.scalars(select(LegalHoldRelease)).first() is None


def test_release_needs_a_supervisor_of_the_same_case(w: World) -> None:
    w.hold()
    rid = w.ask("legal_hold.release", w.detail()["legal_hold_id"]).json()["id"]
    assert w.decide(rid, SHO2).status_code == 403  # a Supervisor of another case
    assert w.decide(rid, ADM).status_code == 403
    assert w.decide(rid, CLK).status_code == 403
    assert w.ask("legal_hold.release", w.detail()["legal_hold_id"], IO2).status_code == 403


def test_release_by_two_people_works_and_is_in_the_timeline(w: World) -> None:
    w.hold()
    hold_id = w.release_hold()
    d = w.detail()
    assert d["legal_hold_active"] is False and d["legal_hold_id"] is None
    with w.api.sf() as s:
        rel = s.scalars(select(LegalHoldRelease)).one()
        assert str(rel.hold_id) == hold_id and rel.released_by == IO[0]
        approval = s.get(ApprovalRequest, rel.approval_id)
        assert approval is not None and approval.decided_by == SHO[0] and approval.requested_by == IO[0]
    types = [e["event_type"] for e in w.get(f"/documents/{w.doc}/custody", AUD).json()["events"]]
    for t in ("legal_hold.placed", "approval.requested", "approval.approved", "approval.executed", "legal_hold.released"):
        assert t in types, t
    assert w.hold().status_code == 201  # a new hold can be placed after a release


def test_release_target_must_be_a_hold_of_this_case(w: World) -> None:
    assert w.ask("legal_hold.release", w.doc).status_code == 404  # a document id is not a hold id
    assert w.ask("legal_hold.release", "00000000-0000-4000-8000-000000000000").status_code == 404
    assert w.ask("legal_hold.release", "doc-1").status_code == 422


# ---- archive ----------------------------------------------------------------------------------

def test_archive_needs_two_people(w: World) -> None:
    rid = w.ask("document.archive", w.doc).json()["id"]
    assert w.decide(rid, IO).status_code == 403
    assert w.post(f"/approvals/{rid}/execute", IO).status_code == 409
    assert w.detail()["archived"] is False
    assert w.ask("document.archive", w.doc, CLK).status_code == 403  # a Clerk may not ask
    assert w.decide(rid, SHO).status_code == 200
    assert w.post(f"/approvals/{rid}/execute", SHO).status_code == 403  # only the one who asked
    assert w.post(f"/approvals/{rid}/execute", IO).status_code == 200
    d = w.detail()
    assert d["archived"] is True and d["archived_at"]
    assert w.ask("document.archive", w.doc).status_code == 409  # already archived
    assert w.get(f"/cases/{w.case}/documents", CLK).json()[0]["archived"] is True


def test_an_archived_document_stays_readable_and_verifiable_but_takes_no_version(w: World) -> None:
    w.archive()
    api = w.api
    assert w.get(f"/documents/{w.doc}/versions/1/pages/1", IO).status_code == 200
    assert w.get(f"/documents/{w.doc}/versions/1/seal", CLK).status_code in (200, 404)  # sealing is optional in tests
    assert w.get(f"/documents/{w.doc}/custody", CLK).status_code == 200
    assert w.get(f"/documents/{w.doc}/verifications", IO).status_code == 200
    r = w.post(f"/documents/{w.doc}/versions", IO, data={"reason": "A clearer scan came in"},
               files={"file": ("fir.pdf", samples.pdf(2), "application/pdf")})
    assert r.status_code == 409 and r.json()["error"] == "document_archived"
    r = w.post(f"/documents/{w.doc}/versions/1/verify", IO,
               files=[("files", ("copy.pdf", samples.pdf(), "application/pdf"))])
    assert r.status_code != 403 and r.json().get("error") != "document_archived", r.text  # checking a copy is not blocked by the archive
    assert len(w.detail()["versions"]) == 1
    assert [e for e in api.events("upload.rejected") if e.details.get("code") == "document_archived"]


def test_a_hold_may_be_placed_on_an_archived_document_but_there_is_no_unarchive(w: World) -> None:
    w.archive()
    assert w.hold().status_code == 201
    assert w.detail()["archived"] is True
    assert not [r for r in w.api.client.app.routes if "unarchive" in getattr(r, "path", "")]


# ---- nothing is deleted -------------------------------------------------------------------------

def test_no_delete_route_exists_anywhere(w: World) -> None:
    from .test_access_matrix import api_routes

    routes = api_routes()
    assert not [(m, p) for m, p, _ in routes if m in ("DELETE", "PUT", "PATCH")]
    assert not [p for _, p, _ in routes if re.search(r"delete|remove|purge|destroy|erase|wipe", p, re.I)]
    for verb in ("delete", "put", "patch"):
        r = getattr(w.api.client, verb)(f"/documents/{w.doc}", headers=w.api.as_user(*IO))
        assert r.status_code in (404, 405), (verb, r.status_code)


def test_the_app_role_cannot_change_or_delete_hold_and_archive_rows(w: World) -> None:
    """The migration revokes UPDATE, DELETE and TRUNCATE (asserted in test_worker_and_migrations); here the
    code paths: no module issues an update or delete on these tables."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[2] / "app"
    text = "\n".join(p.read_text(encoding="utf-8") for p in root.rglob("*.py"))
    for model in ("LegalHold", "LegalHoldRelease", "ArchiveRecord"):
        assert not re.search(rf"(update|delete)\(\s*{model}\b", text), model
    assert update and delete and insert and ArchiveRecord  # imported for the check above


def test_hold_and_archive_events_have_the_new_types(w: World) -> None:
    w.hold()
    w.release_hold()
    w.archive()
    kinds = {e.event_type for e in w.api.events()}
    assert {"legal_hold.placed", "legal_hold.released", "document.archived"} <= kinds
    with w.api.sf() as s:
        assert s.scalars(select(ArchiveRecord)).one().archived_by == IO[0]
        assert s.scalar(select(CustodyEvent).where(CustodyEvent.event_type == "document.archived")).reason
