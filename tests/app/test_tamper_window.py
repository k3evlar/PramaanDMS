"""Phase 24: integrity checkpoints and the tamper window.

The scripted scenario has 3 people (an IO, a Supervisor, a Court Clerk), 2 QR-sealed copies and a sequence of good and bad
checks. Times are set by hand after each step (an UPDATE in the test database, outside the app), so the expected window is
exact. The sequencer runs at the end and every event in the window must have a log proof that checks out.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import select, update

from app.cases.models import CaseMember
from app.custody.models import CustodyEvent
from app.evidence.models import DocumentVersion, StorageObject
from app.evidence.storage import StorageError
from app.investigate import checkpoints
from app.investigate.models import IntegrityCheckpoint
from app.investigate.recheck import recheck_batch
from app.investigate.tamper_window import find_bounds
from app.ledger.sequencer import sequence_new
from app.seal.models import Seal

from .test_qr_copy import AUDITOR, CLERK, IO, SHO, World, check, issue, issued_pdf, world  # noqa: F401
from .test_verify_api import ORIGINAL, LinesEngine, copy_png, send, work

T0 = datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc)  # in the past, so the re-check sees the checks as old
CHANGED = LinesEngine({"0142/2026": "0143/2026"})


def iso(minute: float) -> str:
    return (T0 + timedelta(minutes=minute)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


@pytest.fixture(autouse=True)
def _checkpoints_are_never_updated():  # type: ignore[no-untyped-def]
    """The app role has no UPDATE on integrity_checkpoints (migration 0017); SQLite does not enforce that, so check here."""
    from sqlalchemy import event
    from sqlalchemy.orm import Session

    def check_(session, *_):  # type: ignore[no-untyped-def]
        changed = [o for o in session.dirty if isinstance(o, IntegrityCheckpoint) and session.is_modified(o)]
        assert not changed, "a checkpoint row was changed after it was added"

    event.listen(Session, "before_flush", check_)
    yield
    event.remove(Session, "before_flush", check_)


class Timeline:
    """Sets the time of everything the last step added: custody events and checkpoints."""

    def __init__(self, w: World) -> None:
        self.w = w
        self.events = 0
        self.seen: set[Any] = set()

    def stamp(self, minute: float, seal_time: bool = False) -> None:
        t = T0 + timedelta(minutes=minute)
        with self.w.api.sf() as s, s.begin():
            s.execute(update(CustodyEvent).where(CustodyEvent.id > self.events).values(occurred_at=t))
            new = [c.id for c in s.scalars(select(IntegrityCheckpoint)) if c.id not in self.seen]
            if new:
                s.execute(update(IntegrityCheckpoint).where(IntegrityCheckpoint.id.in_(new)).values(checked_at=t))
            if seal_time:
                s.execute(update(Seal).values(created_at=t))
                s.execute(update(DocumentVersion).values(uploaded_at=t))
                s.execute(update(CaseMember).values(added_at=t))
            self.events = s.scalars(select(CustodyEvent.id).order_by(CustodyEvent.id.desc()).limit(1)).first() or 0
            self.seen = {c.id for c in s.scalars(select(IntegrityCheckpoint))}


def window(w: World, user: tuple[str, str] = CLERK, copy_id: str | None = None, doc: str | None = None) -> Any:
    q = f"?copy_id={copy_id}" if copy_id else ""
    return w.api.client.get(f"/documents/{doc or w.doc}/tamper-window{q}", headers=w.api.as_user(*user))


def ids_between(w: World, a: float, b: float) -> set[int]:
    with w.api.sf() as s:
        return {e.id for e in s.scalars(select(CustodyEvent)) if T0 + timedelta(minutes=a) <= e.occurred_at <= T0 + timedelta(minutes=b)
                and e.event_type != "tamper_window.viewed"}


@pytest.fixture
def story(world: World) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    """3 users, 2 copies, good and bad checks, at known times (minutes after 09:00)."""
    w, api, t = world, world.api, Timeline(world)
    api.account("clerk.a", "CLERK")
    t.stamp(0, seal_time=True)  # case, members, upload, seal, reading
    copy_a = issue(w).json()["copy_id"]  # the Supervisor issues copy A
    t.stamp(5)
    pdf_a = api.client.get(f"/qr-copies/{copy_a}/download", headers=api.as_user(*CLERK)).content  # the Clerk downloads it
    t.stamp(6)
    copy_b = issue(w).json()["copy_id"]  # copy B
    t.stamp(10)
    pdf_b = api.client.get(f"/qr-copies/{copy_b}/download", headers=api.as_user(*SHO)).content
    t.stamp(11)
    assert api.client.get(f"/qr-copies/{copy_a}/download", headers=api.as_user(*CLERK)).status_code == 200
    t.stamp(15)
    assert check(w, pdf_a)["outcome"] == "match"  # public, good
    t.stamp(20)
    r = send(api, w.doc, [copy_png(3)])  # IO, staff verify, good
    assert r.status_code == 202
    from app.legalhash.models import DONE
    assert work(api) == DONE
    t.stamp(25)
    assert api.client.get(f"/documents/{w.doc}/custody", headers=api.as_user(*IO)).status_code == 200
    t.stamp(30)
    assert api.client.get(f"/documents/{w.doc}", headers=api.as_user(*CLERK)).status_code == 200
    t.stamp(35)
    assert check(w, pdf_b, CHANGED)["outcome"] == "critical_change"  # public, B, first bad
    t.stamp(40)
    assert check(w, pdf_a, CHANGED)["outcome"] == "critical_change"  # public, A, bad again
    t.stamp(45)
    assert api.client.get(f"/documents/{w.doc}", headers=api.as_user(*SHO)).status_code == 200
    t.stamp(50)
    return {"w": w, "t": t, "A": copy_a, "B": copy_b, "pdf_a": pdf_a, "pdf_b": pdf_b}


# ---- the checkpoints themselves --------------------------------------------------------------------------------

def test_every_kind_of_check_records_a_checkpoint(story: dict[str, Any]) -> None:
    w: World = story["w"]
    with w.api.sf() as s:
        rows = list(s.scalars(select(IntegrityCheckpoint).order_by(IntegrityCheckpoint.checked_at, IntegrityCheckpoint.id)))
    got = [(c.kind, c.result, c.copy_id) for c in rows]
    A, B = story["A"], story["B"]
    assert got == [("copy_issue", "equivalent", A), ("download", "equivalent", A), ("copy_issue", "equivalent", B),
                   ("download", "equivalent", B), ("download", "equivalent", A), ("public_verify", "equivalent", A),
                   ("staff_verify", "equivalent", None), ("public_verify", "tampered", B), ("public_verify", "tampered", A)]  # by time
    assert all(c.custody_event_id is not None for c in rows)  # each points at the custody event that recorded it
    with w.api.sf() as s:
        events = {e.id: e.event_type for e in s.scalars(select(CustodyEvent))}
    kinds = {c.kind: events[c.custody_event_id] for c in rows}
    assert kinds == {"copy_issue": "qr_copy.issued", "download": "qr_copy.downloaded", "public_verify": "public.verified",
                     "staff_verify": "verify.completed"}
    assert all(c.verification_id is not None for c in rows if c.kind in ("staff_verify", "public_verify"))


def test_an_identical_copy_and_a_declared_redacted_copy_also_record_checkpoints(world: World) -> None:
    api = world.api
    assert api.client.post(f"/documents/{world.doc}/versions/1/verify", headers=api.as_user(*IO),
                           files=[("files", ("o.png", ORIGINAL, "image/png"))]).status_code == 201  # Identical at once
    assert api.client.post(f"/documents/{world.doc}/versions/1/verify", headers=api.as_user(*IO), data={"redacted": "true"},
                           files=[("files", ("c.png", copy_png(), "image/png"))]).status_code == 201
    with api.sf() as s:
        got = [(c.kind, c.result, c.detail.get("verdict")) for c in s.scalars(select(IntegrityCheckpoint))]
    assert sorted(got) == [("staff_verify", "equivalent", "Identical"), ("staff_verify", "inconclusive", "Not supported")]


def test_a_refused_issue_is_a_checkpoint_too(world: World) -> None:
    so = world.api.sf().scalars(select(StorageObject)).first()
    world.api.store._objects[so.object_key][0].data = b"changed in storage"
    assert issue(world).status_code == 409
    with world.api.sf() as s:
        [c] = list(s.scalars(select(IntegrityCheckpoint)))
    assert (c.kind, c.result) == ("copy_issue", "tampered") and "SHA-256" in str(c.detail)


# ---- the window ------------------------------------------------------------------------------------------------

def test_the_document_window_and_its_people(story: dict[str, Any]) -> None:
    w: World = story["w"]
    r = window(w)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "window" and out["copy_id"] is None
    win = out["window"]
    # the last equivalent check before the first tampered one is the staff verify at minute 25; the first tampered is B at 40
    assert (win["start"], win["end"], win["start_kind"]) == (iso(25), iso(40), "checkpoint")
    assert (win["start_check"]["kind"], win["start_check"]["result"]) == ("staff_verify", "equivalent")
    assert (win["end_check"]["kind"], win["end_check"]["result"], win["end_check"]["copy_id"]) == ("public_verify", "tampered", story["B"])
    # events: exactly those in [25, 40] for this document and its case; the checks at 20 and 45 and the Supervisor's at 10 and 11 are out
    assert {e["id"] for e in out["events"]} == ids_between(w, 25, 40)
    assert {e["occurred_at"][:16] for e in out["events"]} <= {iso(m)[:16] for m in (25, 30, 35, 40)}
    assert [(u["user_id"], u["role"]) for u in out["users"]] == [("clerk.a", "CLERK"), ("io.sharma", "IO")]
    assert [(o["actor_id"], o["kind"]) for o in out["other_actors"]] == [("public", "public"), ("worker", "system")]
    assert "sho.a" not in [u["user_id"] for u in out["users"]]
    # who could have opened it even without an event: every member of the case by the end of the window
    assert {m["user_id"] for m in out["members_with_access"]} == {"io.sharma", "sho.a", "clerk.a", "aud.a"}
    assert out["checks_total"] == 9 and len(out["checks"]) == 9


def test_a_window_per_copy(story: dict[str, Any]) -> None:
    w: World = story["w"]
    b = window(w, copy_id=story["B"]).json()
    # copy B: its last good check before the bad one (40) is the Supervisor's download at 11
    assert (b["window"]["start"], b["window"]["end"]) == (iso(11), iso(40))
    assert b["window"]["start_check"]["kind"] == "download" and b["copy_id"] == story["B"]
    assert [u["user_id"] for u in b["users"]] == ["clerk.a", "io.sharma", "sho.a"]  # the Supervisor's download at minute 11 is inside
    assert {e["id"] for e in b["events"]} == ids_between(w, 11, 40)
    assert [(c["kind"], c["result"]) for c in b["checks"]] == [("copy_issue", "equivalent"), ("download", "equivalent"), ("public_verify", "tampered")]
    # copy A: its last good check before its bad one (45) is the public check at 20
    a = window(w, copy_id=story["A"]).json()
    assert (a["window"]["start"], a["window"]["end"]) == (iso(20), iso(45))
    assert a["window"]["start_check"]["kind"] == "public_verify"
    assert {e["id"] for e in a["events"]} == ids_between(w, 20, 45)
    assert [u["user_id"] for u in a["users"]] == ["clerk.a", "io.sharma"]
    # a copy that is not this document's: 404, and the copy ID format is checked
    assert window(w, copy_id="QC-ZZZZ-ZZZZ").status_code == 404 and window(w, copy_id="not-a-copy").status_code == 404


def test_no_good_check_before_the_first_bad_one_starts_the_window_at_the_seal(world: World) -> None:
    w = world
    t = Timeline(w)
    t.stamp(0, seal_time=True)
    so = w.api.sf().scalars(select(StorageObject)).first()
    w.api.store._objects[so.object_key][0].data = b"changed in storage"
    ks_store = w.api.store
    res = recheck_batch(w.api.sf, ks_store, w.ks, w.api.client.app.state.settings, batch=10, min_age_hours=0)
    assert (res.checked, res.tampered) == (1, 1)
    t.stamp(12)
    out = window(w).json()
    assert out["status"] == "window" and out["window"]["start_kind"] == "sealing" and out["window"]["start_check"] is None
    assert (out["window"]["start"], out["window"]["end"]) == (iso(0), iso(12))
    assert "starts when the version was sealed" in out["window"]["note"]
    assert any(e["event_type"] == "seal.created" for e in out["events"])


def test_only_bad_checks_after_each_other_end_at_the_first(world: World) -> None:
    w, t = world, Timeline(world)
    t.stamp(0, seal_time=True)
    so = w.api.sf().scalars(select(StorageObject)).first()
    w.api.store._objects[so.object_key][0].data = b"changed in storage"
    for minute in (10, 20):
        recheck_batch(w.api.sf, w.api.store, w.ks, w.api.client.app.state.settings, batch=10, min_age_hours=0)
        t.stamp(minute)
    out = window(w).json()
    assert (out["window"]["start_kind"], out["window"]["end"]) == ("sealing", iso(10)) and out["checks_total"] == 2


def test_no_bad_check_means_no_window_and_says_how_stale_the_last_good_check_is(story: dict[str, Any]) -> None:
    w: World = story["w"]
    api = w.api
    r = api.client.post(f"/documents/{w.doc}/versions/1/verify", headers=api.as_user(*IO), files=[("files", ("o.png", ORIGINAL, "image/png"))])
    assert r.status_code == 201
    with api.sf() as s, s.begin():
        s.execute(update(IntegrityCheckpoint).where(IntegrityCheckpoint.result == "tampered").values(result="inconclusive"))
    out = window(w).json()  # the tampered ones were turned into "could not check": they never bound a window
    assert out["status"] == "no_tampering_found" and out["window"] is None and out["events"] == []
    assert "No check has found a change" in out["note"] and out["checks_total"] == 10


def test_a_document_nobody_checked_has_no_window(world: World) -> None:
    out = window(world).json()
    assert out["status"] == "no_tampering_found" and out["checks_total"] == 0 and "No check has been made yet" in out["note"]


def _cp(result: str, minute: int) -> Any:
    return SimpleNamespace(result=result, minute=minute)


@pytest.mark.parametrize("results, expected", [
    (["equivalent", "tampered"], (0, 1)),
    (["equivalent", "inconclusive", "tampered"], (0, 2)),  # inconclusive never bounds
    (["inconclusive", "tampered"], (None, 1)),
    (["tampered", "tampered"], (None, 0)),
    (["equivalent", "tampered", "equivalent", "tampered"], (0, 1)),  # a later good check does not close it
    (["equivalent", "equivalent", "tampered"], (1, 2)),  # the last good one
    (["equivalent", "inconclusive"], (None, None)),
    ([], (None, None))])
def test_the_bounds_rule(results: list[str], expected: tuple[int | None, int | None]) -> None:
    checks = [_cp(r, i) for i, r in enumerate(results)]
    good, bad = find_bounds(checks)  # type: ignore[arg-type]
    assert (good.minute if good else None, bad.minute if bad else None) == expected


# ---- log proofs --------------------------------------------------------------------------------------------------

def test_every_event_in_the_window_has_a_log_proof_once_sequenced(story: dict[str, Any]) -> None:
    w: World = story["w"]
    api = w.api
    before = window(w).json()
    assert {e["log"]["status"] for e in before["events"]} == {"not_yet_in_the_log"}  # nothing is sequenced yet
    first = before["events"][0]["id"]
    assert api.client.get(f"/documents/{w.doc}/tamper-window/proofs/{first}", headers=api.as_user(*CLERK)).status_code == 409
    sequence_new(api.sf, w.ks, immediate=True)  # the worker's sequencer, run now
    out = window(w).json()
    assert out["events"] and {e["log"]["status"] for e in out["events"]} == {"proof_available"}
    for e in out["events"]:
        assert e["log"]["tree_size"] > e["log"]["leaf_index"] >= 0
        p = api.client.get(f"/documents/{w.doc}/tamper-window/proofs/{e['id']}", headers=api.as_user(*CLERK))
        assert p.status_code == 200, p.text
        proof = p.json()
        assert proof["verified"]["ok"] is True, proof["verified"]
        assert proof["index"] == e["log"]["leaf_index"] and proof["tree_size"] == e["log"]["tree_size"]
        assert proof["event_id"] == e["id"] and f'"id":{e["id"]},' in proof["leaf_data"]
    # the proof is in the shape of GET /ledger/proof/inclusion, so tools/verify_ledger.py reads it
    assert set(proof) >= {"index", "tree_size", "leaf_data", "leaf_hash", "proof", "root_hash", "tree_head"}


def test_a_proof_is_only_given_for_an_event_of_this_document_or_case(story: dict[str, Any]) -> None:
    w: World = story["w"]
    sequence_new(w.api.sf, w.ks, immediate=True)
    w.api.account("io.z", "IO")
    other = w.api.client.post("/cases", json={"title": "Other case"}, headers=w.api.as_user("io.z", "IO"))
    assert other.status_code == 201
    with w.api.sf() as s:
        foreign = s.scalars(select(CustodyEvent).where(CustodyEvent.case_id == uuid.UUID(other.json()["id"]))).first().id
    assert w.api.client.get(f"/documents/{w.doc}/tamper-window/proofs/{foreign}", headers=w.api.as_user(*CLERK)).status_code == 404


# ---- who may read it ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("user, status", [(IO, 200), (SHO, 200), (CLERK, 200), (AUDITOR, 200), (("io.other", "IO"), 403),
                                          (("adm.a", "ADMIN"), 403)])
def test_who_reads_a_window(story: dict[str, Any], user: tuple[str, str], status: int) -> None:
    w: World = story["w"]
    w.api.account(*user)
    assert window(w, user).status_code == status
    assert w.api.client.get(f"/documents/{w.doc}/tamper-window/proofs/1", headers=w.api.as_user(*user)).status_code in (
        (404, 409) if status == 200 else (403,))


def test_reading_a_window_is_a_custody_event(story: dict[str, Any]) -> None:
    w: World = story["w"]
    window(w, copy_id=story["B"])
    ev = w.api.events("tamper_window.viewed")[-1]
    assert ev.actor_id == "clerk.a" and ev.details["copy_id"] == story["B"] and ev.details["status"] == "window"
    assert ev.document_id is not None


# ---- the periodic re-check -------------------------------------------------------------------------------------------

def test_the_periodic_recheck_adds_a_checkpoint_and_an_event_per_version(world: World) -> None:
    w = world
    st = w.api.client.app.state.settings
    res = recheck_batch(w.api.sf, w.api.store, w.ks, st, batch=10, min_age_hours=24)
    assert (res.checked, res.equivalent) == (1, 1)
    with w.api.sf() as s:
        [c] = list(s.scalars(select(IntegrityCheckpoint)))
    assert (c.kind, c.result) == ("periodic_recheck", "equivalent")
    assert [e.details["result"] for e in w.api.events("integrity.rechecked")] == ["equivalent"]
    # a version checked within the minimum age is left alone; with 0 hours it is checked again
    assert recheck_batch(w.api.sf, w.api.store, w.ks, st, batch=10, min_age_hours=24).checked == 0
    assert recheck_batch(w.api.sf, w.api.store, w.ks, st, batch=10, min_age_hours=0).checked == 1


def test_a_storage_outage_in_a_recheck_is_inconclusive_never_tampered(world: World) -> None:
    class Down:
        bucket = "b"

        def read(self, key: str, version_id: str) -> bytes:
            raise StorageError("down")

    res = recheck_batch(world.api.sf, Down(), world.ks, world.api.client.app.state.settings, batch=5, min_age_hours=0)  # type: ignore[arg-type]
    assert (res.checked, res.inconclusive, res.tampered) == (1, 1, 0)
    with world.api.sf() as s:
        assert [c.result for c in s.scalars(select(IntegrityCheckpoint))] == ["inconclusive"]


def test_the_recheck_batch_is_bounded_and_takes_the_longest_unchecked_first(make_api) -> None:  # type: ignore[no-untyped-def]
    from app.crypto.keys import LocalKeyService
    from .test_intake_api import new_case, upload

    ks = LocalKeyService()
    api = make_api(key_service=ks, seal_at_intake=True, max_upload_bytes=4 * 1024 * 1024, max_image_pixels=4_000_000)
    case = new_case(api, IO)
    docs = [upload(api, case, ORIGINAL, name=f"f{i}.png").json()["document_id"] for i in range(4)]
    st = api.client.app.state.settings
    assert recheck_batch(api.sf, api.store, ks, st, batch=3, min_age_hours=24).checked == 3
    assert recheck_batch(api.sf, api.store, ks, st, batch=3, min_age_hours=24).checked == 1  # the one left over
    with api.sf() as s:
        assert {c.document_id.hex for c in s.scalars(select(IntegrityCheckpoint))} == {d.replace("-", "") for d in docs}


# ---- the schedule -------------------------------------------------------------------------------------------------

def test_the_worker_schedules_the_recheck_only_when_it_is_turned_on(make_settings) -> None:  # type: ignore[no-untyped-def]
    from app.worker import make_celery

    off = make_celery(make_settings())
    assert "integrity-recheck" not in (off.conf.beat_schedule or {})
    on = make_celery(make_settings(integrity_recheck_enabled=True, integrity_recheck_batch=7, integrity_recheck_hours=12))
    entry = on.conf.beat_schedule["integrity-recheck"]
    assert entry["task"] == "pramaan.integrity_recheck" and entry["options"]["expires"] < 3600  # an hour apart, never queued up
    assert "pramaan.integrity_recheck" in on.tasks
    both = make_celery(make_settings(integrity_recheck_enabled=True, ledger_enabled=True))
    assert {"integrity-recheck", "ledger-sequence", "ledger-check", "ledger-export"} <= set(both.conf.beat_schedule)


def test_the_recheck_settings_have_safe_bounds(make_settings) -> None:  # type: ignore[no-untyped-def]
    from pydantic import ValidationError

    s = make_settings()
    assert (s.integrity_recheck_batch, s.integrity_recheck_hours, s.integrity_recheck_enabled) == (25, 24.0, False)
    for bad in ({"integrity_recheck_batch": 0}, {"integrity_recheck_batch": 5000}, {"integrity_recheck_hours": -1}):
        with pytest.raises(ValidationError):
            make_settings(**bad)
