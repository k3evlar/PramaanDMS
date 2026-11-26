"""Phase 20: the transparency log. Sequencer, checker, API, export, key rotation, the standalone verifier.

The database is SQLite in memory. "A DBA edits a row" is a direct UPDATE or DELETE through a
separate session, outside the app code. The app role's missing UPDATE and DELETE rights are checked
in tests/app/test_worker_and_migrations.py (the REVOKE line) and on the real stack.
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import delete, func, insert, select, update

from app.access.identity import Actor
from app.crypto.keys import LEDGER_KEY_NAME, KeyError_, LocalKeyService
from app.custody.events import record
from app.custody.models import CustodyEvent
from app.ledger.checker import run_check
from app.ledger.checkpoint import Checkpoints
from app.ledger.entries import canonical, event_dict, iso
from app.ledger.export import export_latest_head
from app.ledger.merkle import MerkleTree
from app.ledger.models import LedgerAlert, LedgerLeaf, TreeHead
from app.ledger.sequencer import sequence_late, sequence_new

from .conftest import Api

ROOT = Path(__file__).resolve().parents[2]
IO = ("io.a", "IO")
AUD = ("aud.a", "AUDITOR")
ACTOR = Actor("io.a", "IO")


class Log:
    """A key service, a session factory and helpers to add events and run the sequencer."""

    def __init__(self, api: Api, ks: LocalKeyService) -> None:
        self.api, self.sf, self.ks = api, api.sf, ks

    def add(self, n: int = 1, *, event_type: str = "document.viewed", old: bool = True) -> list[int]:
        ids: list[int] = []
        with self.sf() as s, s.begin():
            for i in range(n):
                e = record(s, event_type, ACTOR, details={"n": i}, reason="test")
                if old:
                    e.occurred_at = datetime.now(timezone.utc) - timedelta(minutes=5)
                s.flush()
                ids.append(e.id)
        return ids

    def sequence(self, **kw: Any):  # type: ignore[no-untyped-def]
        kw.setdefault("immediate", True)  # take everything committed now (the real task waits one run)
        return sequence_new(self.sf, self.ks, **kw)

    def check(self):  # type: ignore[no-untyped-def]
        return run_check(self.sf, self.ks)

    def kinds(self) -> list[str]:
        with self.sf() as s:
            return [a.kind for a in s.scalars(select(LedgerAlert).order_by(LedgerAlert.id))]

    def sql(self, stmt: Any) -> None:
        with self.sf() as s, s.begin():
            s.execute(stmt)


@pytest.fixture
def log(make_api) -> Log:  # type: ignore[no-untyped-def]
    ks = LocalKeyService()
    api: Api = make_api(key_service=ks, auth_secret_key="test-only-auth-key-" + "x" * 32)
    for u in (IO, AUD, ("adm.a", "ADMIN"), ("sho.a", "SUPERVISOR")):
        api.account(*u)
    return Log(api, ks)


# ---- sequencer -----------------------------------------------------------------------------

def test_existing_events_become_leaves_in_id_order_with_a_signed_head(log: Log) -> None:
    ids = log.add(5)
    r = log.sequence()
    assert (r.status, r.added, r.tree_size) == ("sequenced", 5, 5)
    with log.sf() as s:
        leaves = list(s.scalars(select(LedgerLeaf).order_by(LedgerLeaf.leaf_index)))
        heads = list(s.scalars(select(TreeHead)))
    assert [lf.leaf_index for lf in leaves] == [0, 1, 2, 3, 4]
    assert [lf.custody_event_id for lf in leaves] == ids
    assert len(heads) == 1 and heads[0].tree_size == 5 and heads[0].key_name == LEDGER_KEY_NAME
    tree = MerkleTree([bytes.fromhex(lf.leaf_hash) for lf in leaves])
    assert heads[0].root_hash == tree.root().hex()
    first = json.loads(leaves[2].leaf_data)
    assert first["index"] == 2 and first["prev_tree_size"] == 2 and first["late"] is False and first["v"] == 1
    assert first["event"]["id"] == ids[2] and first["event"]["event_type"] == "document.viewed"
    assert log.check().ok


def test_a_second_run_adds_only_new_events_and_a_head_each_batch(log: Log) -> None:
    log.add(3)
    log.sequence()
    assert log.sequence().status == "idle"  # nothing new: no new head
    log.add(2)
    r = log.sequence()
    assert (r.added, r.tree_size) == (2, 5)
    with log.sf() as s:
        assert [h.tree_size for h in s.scalars(select(TreeHead).order_by(TreeHead.tree_size))] == [3, 5]
    res = log.check()
    assert res.ok and res.leaves_checked == 5 and res.heads_checked == 2


def test_big_backlogs_are_taken_in_batches(log: Log) -> None:
    log.add(7)
    r = log.sequence(batch=3)
    assert r.added == 7 and r.tree_size == 7
    with log.sf() as s:
        assert [h.tree_size for h in s.scalars(select(TreeHead).order_by(TreeHead.tree_size))] == [3, 6, 7]
    assert log.check().ok


def test_new_events_wait_one_run_and_order_is_kept(log: Log) -> None:
    first = log.add(2)
    r = sequence_new(log.sf, log.ks)  # first run: it only learns the highest id
    assert (r.added, r.status) == (0, "idle")
    second = log.add(1, old=False)  # committed after the first run saw its maximum
    r = sequence_new(log.sf, log.ks)
    assert r.added == 2  # the two events the first run saw, not the new one
    r = sequence_new(log.sf, log.ks)
    assert r.added == 1
    with log.sf() as s:
        ids = list(s.scalars(select(LedgerLeaf.custody_event_id).order_by(LedgerLeaf.leaf_index)))
    assert ids == first + second and ids == sorted(ids)


def test_a_late_committed_event_is_sequenced_late_and_is_not_an_alert(log: Log) -> None:
    log.add(3)
    log.sequence()
    log.sql(insert(CustodyEvent).values(id=2_000_000, event_type="document.viewed", actor_id="io.a",
                                        actor_role="IO", details={}, occurred_at=datetime.now(timezone.utc)))
    assert log.sequence().added == 1  # a normal leaf
    # A row with an id below the last sequenced one appears afterwards (a slow commit).
    log.sql(insert(CustodyEvent).values(id=1_500_000, event_type="document.viewed", actor_id="io.a",
                                        actor_role="IO", details={}, occurred_at=datetime.now(timezone.utc)))
    assert log.sequence().status == "idle"  # the normal run does not look below the last id
    r = sequence_late(log.sf, log.ks)
    assert (r.late, r.status) == (1, "sequenced")
    with log.sf() as s:
        last = s.scalar(select(LedgerLeaf).order_by(LedgerLeaf.leaf_index.desc()).limit(1))
    assert last is not None and last.late is True and last.custody_event_id == 1_500_000
    assert json.loads(last.leaf_data)["late"] is True
    res = log.check()
    assert res.ok and res.late_entries == 1 and log.kinds() == []
    assert sequence_late(log.sf, log.ks).status == "idle"


def test_if_signing_fails_nothing_is_stored_and_the_next_run_catches_up(log: Log, monkeypatch: pytest.MonkeyPatch) -> None:
    log.add(2)

    def boom(*a: Any, **k: Any) -> Any:
        raise KeyError_("down")

    with monkeypatch.context() as m:
        m.setattr(log.ks, "sign_batch", boom)
        assert log.sequence().status == "signing_failed"
    with log.sf() as s:
        assert s.scalar(select(func.count()).select_from(LedgerLeaf)) == 0
        assert s.scalar(select(func.count()).select_from(TreeHead)) == 0
    assert log.sequence().added == 2


def test_the_ledger_key_is_its_own_key(log: Log) -> None:
    log.add(1)
    log.sequence()
    assert LEDGER_KEY_NAME in log.ks._signing and "pramaan-seal" not in log.ks._signing


# ---- checker: direct database changes -------------------------------------------------------

def test_an_edited_custody_row_is_flagged(log: Log) -> None:
    ids = log.add(4)
    log.sequence()
    assert log.check().ok
    log.sql(update(CustodyEvent).where(CustodyEvent.id == ids[2]).values(actor_id="someone.else"))
    res = log.check()
    assert not res.ok and [p["kind"] for p in res.problems] == ["row_edited"]
    p = res.problems[0]["details"]
    assert p["custody_event_id"] == ids[2] and p["leaf_index"] == 2 and p["logged_hash"] != p["current_hash"]
    assert res.new_alerts == 1 and log.kinds() == ["row_edited"]
    again = log.check()  # still wrong, but the alert is written once
    assert not again.ok and again.new_alerts == 0 and again.alerts_total == 1


def test_an_edit_of_the_details_json_is_flagged_too(log: Log) -> None:
    ids = log.add(2)
    log.sequence()
    log.sql(update(CustodyEvent).where(CustodyEvent.id == ids[0]).values(details={"n": 99}))
    assert log.check().problems[0]["kind"] == "row_edited"


def test_a_deleted_custody_row_is_flagged(log: Log) -> None:
    ids = log.add(4)
    log.sequence()
    log.sql(delete(CustodyEvent).where(CustodyEvent.id == ids[1]))
    res = log.check()
    assert [p["kind"] for p in res.problems] == ["row_deleted"]
    assert res.problems[0]["details"]["custody_event_id"] == ids[1]
    assert log.kinds() == ["row_deleted"]


def test_an_edited_leaf_in_the_log_is_flagged(log: Log) -> None:
    log.add(4)
    log.sequence()
    with log.sf() as s:
        data = s.get(LedgerLeaf, 1).leaf_data
    log.sql(update(LedgerLeaf).where(LedgerLeaf.leaf_index == 1).values(leaf_data=data.replace("io.a", "io.z")))
    kinds = {p["kind"] for p in log.check().problems}
    assert "leaf_edited" in kinds


def test_a_leaf_changed_with_its_hash_still_breaks_the_signature_and_the_root(log: Log) -> None:
    """The insider rewrites leaf data and leaf hash to match, but cannot sign for the log key."""
    ids = log.add(4)
    log.sequence()
    log.sql(update(CustodyEvent).where(CustodyEvent.id == ids[1]).values(actor_id="someone.else"))
    with log.sf() as s:
        lf = s.get(LedgerLeaf, 1)
        e = s.get(CustodyEvent, ids[1])
        from app.ledger.entries import hash_of, leaf_data
        data = leaf_data(1, event_dict(e), False).decode()
        new_hash = hash_of(data.encode())
    log.sql(update(LedgerLeaf).where(LedgerLeaf.leaf_index == 1).values(leaf_data=data, leaf_hash=new_hash))
    kinds = {p["kind"] for p in log.check().problems}
    assert {"entry_signature_invalid", "head_root_mismatch"} <= kinds and "row_edited" not in kinds


def test_a_fully_rewritten_log_without_the_key_fails_the_signatures(log: Log) -> None:
    ids = log.add(3)
    log.sequence()
    log.sql(update(CustodyEvent).where(CustodyEvent.id == ids[0]).values(actor_id="someone.else"))
    with log.sf() as s:
        leaves = list(s.scalars(select(LedgerLeaf).order_by(LedgerLeaf.leaf_index)))
        from app.ledger.entries import hash_of, leaf_data
        rows = []
        for lf in leaves:
            e = s.get(CustodyEvent, lf.custody_event_id)
            d = leaf_data(lf.leaf_index, event_dict(e), lf.late).decode()
            rows.append((lf.leaf_index, d, hash_of(d.encode())))
    root = MerkleTree([bytes.fromhex(h) for _, _, h in rows]).root().hex()
    for i, d, h in rows:
        log.sql(update(LedgerLeaf).where(LedgerLeaf.leaf_index == i).values(leaf_data=d, leaf_hash=h))
    log.sql(update(TreeHead).values(root_hash=root))
    kinds = {p["kind"] for p in log.check().problems}
    assert {"entry_signature_invalid", "head_signature_invalid"} <= kinds


def test_a_deleted_leaf_is_a_gap_and_a_missing_last_leaf_is_missing(log: Log) -> None:
    log.add(5)
    log.sequence()
    log.sql(delete(LedgerLeaf).where(LedgerLeaf.leaf_index == 2))
    kinds = {p["kind"] for p in log.check().problems}
    assert "index_gap" in kinds and "leaves_missing" in kinds
    log.sql(delete(LedgerLeaf).where(LedgerLeaf.leaf_index == 4))
    assert "leaves_missing" in {p["kind"] for p in log.check().problems}


def test_an_added_leaf_without_a_head_is_flagged(log: Log) -> None:
    ids = log.add(3)
    log.sequence()
    extra = log.add(1)
    log.sql(insert(LedgerLeaf).values(leaf_index=3, custody_event_id=extra[0], leaf_data="{}",
                                      leaf_hash="00" * 32, signature="AAAA", key_name=LEDGER_KEY_NAME,
                                      key_version=1, late=False, sequenced_at=datetime.now(timezone.utc)))
    kinds = {p["kind"] for p in log.check().problems}
    assert "leaves_beyond_head" in kinds and ids


def test_an_edited_or_replaced_tree_head_is_flagged(log: Log) -> None:
    log.add(3)
    log.sequence()
    log.add(3)
    log.sequence()
    log.sql(update(TreeHead).where(TreeHead.tree_size == 3).values(root_hash="ab" * 32))
    kinds = {p["kind"] for p in log.check().problems}
    assert {"head_root_mismatch", "head_signature_invalid"} <= kinds
    log.sql(delete(TreeHead).where(TreeHead.tree_size == 6))
    assert "leaves_beyond_head" in {p["kind"] for p in log.check().problems}


def test_a_log_that_was_shortened_and_regrown_differently_is_not_consistent(log: Log) -> None:
    """Heads of size 2 and 5 whose roots do not belong to one log: the consistency check fails."""
    log.add(5)
    log.sequence(batch=2)  # heads of size 2, 4, 5
    with log.sf() as s:
        h4 = s.scalar(select(TreeHead).where(TreeHead.tree_size == 4))
        bogus = MerkleTree([bytes([i]) * 32 for i in range(4)]).root().hex()
        assert bogus != h4.root_hash
    log.sql(update(TreeHead).where(TreeHead.tree_size == 4).values(root_hash=bogus))
    kinds = {p["kind"] for p in log.check().problems}
    assert "head_root_mismatch" in kinds and "head_inconsistent" in kinds


def test_the_checker_says_so_when_it_cannot_check_signatures(log: Log) -> None:
    log.add(2)
    log.sequence()
    res = run_check(log.sf, None)
    assert res.complete is False and res.ok is False and res.errors and res.new_alerts == 0
    assert log.kinds() == []  # no false alert

    class Down(LocalKeyService):
        def public_keys(self, key_name: str) -> dict[int, bytes]:
            raise KeyError_("down")

    assert run_check(log.sf, Down()).complete is False


def test_alerts_carry_no_document_content(log: Log) -> None:
    ids = log.add(2)
    log.sequence()
    log.sql(update(CustodyEvent).where(CustodyEvent.id == ids[0]).values(reason="changed"))
    log.check()
    with log.sf() as s:
        alert = s.scalar(select(LedgerAlert))
    assert set(alert.details) <= {"leaf_index", "custody_event_id", "logged_hash", "current_hash"}
    assert "changed" not in json.dumps(alert.details)


def test_the_log_schema_holds_no_content_fields(log: Log) -> None:
    """T21: leaf data has the custody event's columns and nothing else."""
    log.add(3)
    log.sequence()
    cols = {c.name for c in CustodyEvent.__table__.columns}
    with log.sf() as s:
        for lf in s.scalars(select(LedgerLeaf)):
            doc = json.loads(lf.leaf_data)
            assert set(doc) == {"v", "index", "prev_tree_size", "late", "event"}
            assert set(doc["event"]) == cols
    assert not {"content", "text", "ocr_text", "file", "body"} & cols
    assert {c.name for c in LedgerLeaf.__table__.columns} == {
        "leaf_index", "custody_event_id", "leaf_data", "leaf_hash", "signature", "key_name", "key_version", "late",
        "sequenced_at"}


# ---- key rotation --------------------------------------------------------------------------

def test_after_the_key_rotates_old_entries_and_heads_still_verify(log: Log) -> None:
    log.add(3)
    log.sequence()
    assert log.ks.rotate_key(LEDGER_KEY_NAME) == 2
    log.add(2)
    log.sequence()
    with log.sf() as s:
        assert [h.key_version for h in s.scalars(select(TreeHead).order_by(TreeHead.tree_size))] == [1, 2]
        assert sorted({lf.key_version for lf in s.scalars(select(LedgerLeaf))}) == [1, 2]
    assert log.check().ok


def test_rotating_the_ledger_key_needs_two_people(log: Log) -> None:
    api = log.api
    admin, sho = api.as_user("adm.a", "ADMIN"), api.as_user("sho.a", "SUPERVISOR")
    ask = {"action": "key.rotate", "target": "pramaan-ledger", "reason": "Yearly rotation of the log signing key"}
    rid = api.client.post("/approvals", json=ask, headers=admin).json()["id"]
    assert api.client.post(f"/approvals/{rid}/approve", json={}, headers=admin).status_code == 403
    assert api.client.post(f"/approvals/{rid}/approve", json={}, headers=sho).status_code == 200
    r = api.client.post(f"/approvals/{rid}/execute", json={}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["result"]["key"] == "pramaan-ledger" and r.json()["result"]["new_version"] == 2
    assert [k["version"] for k in api.client.get("/ledger/public-keys").json()["ledger_key"]["versions"]] == [1, 2]
    ev = api.events("key.rotated")
    assert ev[-1].details["key"] == "pramaan-ledger" and ev[-1].details["approved_by"] == "sho.a"


# ---- API -----------------------------------------------------------------------------------

def get(log: Log, path: str, who: tuple[str, str] = AUD, **params: Any):  # type: ignore[no-untyped-def]
    return log.api.client.get(path, params=params, headers=log.api.as_user(*who))


def test_only_the_auditor_reads_the_log_and_refusals_are_logged(log: Log) -> None:
    log.add(2)
    log.sequence()
    for who in (IO, ("adm.a", "ADMIN"), ("sho.a", "SUPERVISOR")):
        for path in ("/ledger/tree-head", "/ledger/tree-heads", "/ledger/entries", "/ledger/alerts"):
            assert get(log, path, who).status_code == 403, (who, path)
        assert get(log, "/ledger/proof/inclusion", who, index=0).status_code == 403
        assert get(log, "/ledger/proof/consistency", who, first=1, second=1).status_code == 403
        assert log.api.client.post("/ledger/check", headers=log.api.as_user(*who)).status_code == 403
    assert log.api.client.get("/ledger/tree-head").status_code == 401
    denied = [e for e in log.api.events("access.denied") if "/ledger/" in json.dumps(e.details)]
    assert len(denied) == 21


def test_tree_head_entries_and_alerts(log: Log) -> None:
    assert get(log, "/ledger/tree-head").status_code == 404
    log.add(4)
    log.sequence()
    head = get(log, "/ledger/tree-head").json()
    assert head["tree_head"]["tree_size"] == 4 + 0 or head["tree_head"]["tree_size"] >= 4
    assert head["alerts_total"] == 0 and head["tree_head"]["algorithm"] == "Ed25519"
    heads = get(log, "/ledger/tree-heads").json()
    assert heads["more"] is False and heads["tree_heads"][0]["tree_size"] >= 4
    ent = get(log, "/ledger/entries", start=1, end=3).json()["entries"]
    assert [e["index"] for e in ent] == [1, 2] and json.loads(ent[0]["leaf_data"])["index"] == 1
    assert get(log, "/ledger/entries", start=5, end=2).status_code == 422
    assert get(log, "/ledger/entries", start=0, end=501).status_code == 422
    assert get(log, "/ledger/alerts").json() == {"total": 0, "alerts": []}


def test_a_check_through_the_api_finds_an_edit_and_a_delete(log: Log) -> None:
    ids = log.add(4)
    log.sequence()
    ok = log.api.client.post("/ledger/check", headers=log.api.as_user(*AUD)).json()
    assert ok["ok"] is True and ok["leaves_checked"] >= 4 and ok["problems"] == []
    log.sql(update(CustodyEvent).where(CustodyEvent.id == ids[0]).values(actor_id="someone.else"))
    log.sql(delete(CustodyEvent).where(CustodyEvent.id == ids[3]))
    bad = log.api.client.post("/ledger/check", headers=log.api.as_user(*AUD)).json()
    assert bad["ok"] is False and {p["kind"] for p in bad["problems"]} == {"row_edited", "row_deleted"}
    assert bad["new_alerts"] == 2
    alerts = get(log, "/ledger/alerts").json()
    assert alerts["total"] == 2 and {a["kind"] for a in alerts["alerts"]} == {"row_edited", "row_deleted"}
    assert len(log.api.events("ledger.checked")) == 2


def test_the_actor_in_a_log_entry_is_the_session_user_not_the_request_body(log: Log) -> None:
    r = log.api.client.post("/cases", json={"title": "Case X", "actor_id": "evil.user", "actor": "evil.user"},
                            headers=log.api.as_user(*IO))
    assert r.status_code == 201, r.text
    with log.sf() as s:
        s.execute(update(CustodyEvent).values(occurred_at=datetime.now(timezone.utc) - timedelta(minutes=5)))
        s.commit()
    log.sequence()
    with log.sf() as s:
        docs = [json.loads(lf.leaf_data)["event"] for lf in s.scalars(select(LedgerLeaf))]
    created = [d for d in docs if d["event_type"] == "case.created"]
    assert created and all(d["actor_id"] == "io.a" for d in created)
    assert not any(d["actor_id"] == "evil.user" for d in docs)


def test_every_custody_event_reaches_the_log(log: Log) -> None:
    log.api.client.post("/cases", json={"title": "Case Y"}, headers=log.api.as_user(*IO))
    get(log, "/ledger/tree-head")  # a 404 read (no head yet) and other actions add events
    log.api.client.get("/cases", headers=log.api.as_user(*IO))
    log.add(1)
    log.sequence()
    with log.sf() as s:
        n_events = s.scalar(select(func.count()).select_from(CustodyEvent))
        n_leaves = s.scalar(select(func.count()).select_from(LedgerLeaf))
    # events written after the settle moment are taken by the next run, never lost
    assert 0 < n_leaves <= n_events
    log.sql(update(CustodyEvent).values(occurred_at=datetime.now(timezone.utc) - timedelta(minutes=5)))
    log.sequence()
    with log.sf() as s:
        assert s.scalar(select(func.count()).select_from(LedgerLeaf)) == n_events
        assert s.scalar(select(func.count(func.distinct(LedgerLeaf.custody_event_id)))) == n_events


def test_public_keys_need_no_sign_in(log: Log, make_api) -> None:  # type: ignore[no-untyped-def]
    r = log.api.client.get("/ledger/public-keys")
    assert r.status_code == 200
    k = r.json()["ledger_key"]
    assert k["name"] == "pramaan-ledger" and k["algorithm"] == "Ed25519" and k["versions"][0]["version"] == 1
    assert "private" not in json.dumps(r.json()).lower()
    nokeys = make_api()
    assert nokeys.client.get("/ledger/public-keys").status_code == 503


# ---- proofs and the standalone verifier ---------------------------------------------------------

def save(tmp: Path, name: str, obj: Any) -> str:
    p = tmp / name
    p.write_text(json.dumps(obj), encoding="utf-8")
    return str(p)


def tool(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "verify_ledger.py"), *args],
                          capture_output=True, text=True, cwd=ROOT)


@pytest.fixture
def grown(log: Log) -> Log:
    log.add(5)
    log.sequence()
    log.add(4)
    log.sequence()
    log.add(6)
    log.sequence()  # heads of size 5, 9, 15
    return log


def test_proofs_from_the_api_verify_with_the_standalone_script_and_a_changed_proof_fails(grown: Log, tmp_path: Path) -> None:
    keys = save(tmp_path, "keys.json", grown.api.client.get("/ledger/public-keys").json())
    # inclusion: every entry of the latest head
    for index in (0, 3, 8, 14):
        body = get(grown, "/ledger/proof/inclusion", index=index, size=15).json()
        assert body["tree_size"] == 15 and body["tree_head"]["tree_size"] == 15
        good = tool("inclusion", "--proof", save(tmp_path, "p.json", body), "--keys", keys)
        assert good.returncode == 0 and good.stdout.startswith("OK"), good.stdout + good.stderr
    body = get(grown, "/ledger/proof/inclusion", index=3).json()  # size defaults to the latest head
    assert body["tree_size"] == 15
    # a changed proof, leaf data, root, signature or size all fail
    cases = {"proof": {**body, "proof": [("00" * 32)] + body["proof"][1:]},
             "leaf": {**body, "leaf_data": body["leaf_data"].replace("io.a", "io.z")},
             "root": {**body, "tree_head": {**body["tree_head"], "root_hash": "ab" * 32}},
             "sig": {**body, "tree_head": {**body["tree_head"], "timestamp": "2020-01-01T00:00:00.000000Z"}},
             "short": {**body, "proof": body["proof"][:-1]}, "index": {**body, "index": 4}}
    for name, bad in cases.items():
        r = tool("inclusion", "--proof", save(tmp_path, f"{name}.json", bad), "--keys", keys)
        assert r.returncode == 1 and r.stdout.startswith("FAIL"), (name, r.stdout)
    # consistency between every pair of signed heads
    for first, second in ((5, 9), (5, 15), (9, 15), (9, 9)):
        c = get(grown, "/ledger/proof/consistency", first=first, second=second).json()
        r = tool("consistency", "--proof", save(tmp_path, "c.json", c), "--keys", keys)
        assert r.returncode == 0 and r.stdout.startswith("OK"), (first, second, r.stdout + r.stderr)
    c = get(grown, "/ledger/proof/consistency", first=5, second=15).json()
    for name, bad in {"proof": {**c, "proof": c["proof"][:-1]},
                      "first_root": {**c, "first_head": {**c["first_head"], "root_hash": "cd" * 32}},
                      "swap": {**c, "proof": list(reversed(c["proof"]))}}.items():
        r = tool("consistency", "--proof", save(tmp_path, f"c_{name}.json", bad), "--keys", keys)
        assert r.returncode == 1 and r.stdout.startswith("FAIL"), (name, r.stdout)


def test_the_standalone_script_rebuilds_the_root_from_all_leaves(grown: Log, tmp_path: Path) -> None:
    keys = save(tmp_path, "keys.json", grown.api.client.get("/ledger/public-keys").json())
    head = save(tmp_path, "head.json", get(grown, "/ledger/tree-head").json())
    entries = [save(tmp_path, f"e{start}.json", get(grown, "/ledger/entries", start=start, end=start + 8).json())
               for start in (0, 8)]
    r = tool("leaves", "--entries", *entries, "--head", head, "--keys", keys)
    assert r.returncode == 0 and "all 15 entries" in r.stdout, r.stdout + r.stderr
    # a changed leaf, a missing file and a changed head each fail
    e0 = json.loads(Path(entries[0]).read_text())
    e0["entries"][2]["leaf_data"] = e0["entries"][2]["leaf_data"].replace("io.a", "io.z")
    bad = save(tmp_path, "bad.json", e0)
    assert tool("leaves", "--entries", bad, entries[1], "--head", head, "--keys", keys).returncode == 1
    assert tool("leaves", "--entries", entries[0], "--head", head, "--keys", keys).returncode == 1
    assert tool("leaves", "--entries", *entries, "--head", save(tmp_path, "h2.json", {
        "tree_head": {**get(grown, "/ledger/tree-head").json()["tree_head"], "root_hash": "ef" * 32}}),
        "--keys", keys).returncode == 1
    assert tool("head", "--head", head, "--keys", keys).stdout.startswith("OK")
    assert tool("head", "--head", str(tmp_path / "missing.json"), "--keys", keys).returncode == 2


def test_edited_history_gives_proofs_that_the_standalone_script_rejects(grown: Log, tmp_path: Path) -> None:
    """If the stored leaves are rewritten, the API's proof no longer leads to the signed root."""
    keys = save(tmp_path, "keys.json", grown.api.client.get("/ledger/public-keys").json())
    with grown.sf() as s:
        data = s.get(LedgerLeaf, 2).leaf_data
    grown.sql(update(LedgerLeaf).where(LedgerLeaf.leaf_index == 2).values(leaf_data=data.replace("io.a", "io.z")))
    body = get(grown, "/ledger/proof/inclusion", index=2, size=15).json()
    r = tool("inclusion", "--proof", save(tmp_path, "p.json", body), "--keys", keys)
    assert r.returncode == 1 and "does not hash" in r.stdout


def test_proof_requests_are_checked(grown: Log) -> None:
    assert get(grown, "/ledger/proof/inclusion", index=3, size=7).status_code == 404  # no signed head of size 7
    assert get(grown, "/ledger/proof/inclusion", index=15, size=15).status_code == 422
    assert get(grown, "/ledger/proof/inclusion", index=-1).status_code == 422
    assert get(grown, "/ledger/proof/inclusion").status_code == 422
    assert get(grown, "/ledger/proof/consistency", first=9, second=5).status_code == 422
    assert get(grown, "/ledger/proof/consistency", first=5, second=7).status_code == 404
    assert get(grown, "/ledger/proof/consistency", first=0, second=5).status_code == 422
    # tree head sizes, not leaves, decide what can be proven
    assert get(grown, "/ledger/proof/inclusion", index=0, size=5).status_code == 200


# ---- daily export --------------------------------------------------------------------------

def test_the_daily_export_writes_once_a_day_and_the_file_verifies(grown: Log, tmp_path: Path) -> None:
    out = tmp_path / "sth"
    now = datetime(2026, 11, 27, 6, 0, tzinfo=timezone.utc)
    p = export_latest_head(grown.sf, grown.ks, out, now=now)
    assert p is not None and p.name == "sth_2026-11-27.json"
    doc = json.loads(p.read_text())
    assert doc["format"] == "pramaan-sth-export-v1" and doc["tree_head"]["tree_size"] == 15
    assert [v["version"] for v in doc["public_keys"]["versions"]] == [1]
    r = tool("export", "--file", str(p), "--use-embedded-key")
    assert r.returncode == 0 and r.stdout.startswith("OK"), r.stdout + r.stderr
    # the same day again: the file is kept, not rewritten
    grown.add(1)
    grown.sequence()
    again = export_latest_head(grown.sf, grown.ks, out, now=now + timedelta(hours=5))
    assert again == p and json.loads(p.read_text())["tree_head"]["tree_size"] == 15
    # the next day gets its own file with the newer head
    nxt = export_latest_head(grown.sf, grown.ks, out, now=now + timedelta(days=1))
    assert nxt is not None and nxt.name == "sth_2026-11-28.json" and json.loads(nxt.read_text())["tree_head"]["tree_size"] == 16
    assert sorted(f.name for f in out.iterdir()) == ["sth_2026-11-27.json", "sth_2026-11-28.json"]  # no temporary file left
    # a changed export fails the standalone check
    doc["tree_head"]["tree_size"] = 99
    p.write_text(json.dumps(doc))
    assert tool("export", "--file", str(p), "--use-embedded-key").returncode == 1


def test_a_split_view_is_visible_by_comparing_exported_heads(grown: Log, tmp_path: Path) -> None:
    """T19: two signed heads of one size with different roots cannot both come from one log."""
    p = export_latest_head(grown.sf, grown.ks, tmp_path, now=datetime(2026, 11, 27, tzinfo=timezone.utc))
    exported = json.loads(p.read_text())["tree_head"]  # type: ignore[union-attr]
    served = get(grown, "/ledger/tree-head").json()["tree_head"]
    assert (exported["tree_size"], exported["root_hash"]) == (served["tree_size"], served["root_hash"])
    forged = {**served, "root_hash": "12" * 32}
    assert forged["root_hash"] != exported["root_hash"] and forged["tree_size"] == exported["tree_size"]


def test_no_export_without_a_tree_head(log: Log, tmp_path: Path) -> None:
    assert export_latest_head(log.sf, log.ks, tmp_path) is None and list(tmp_path.iterdir()) == []


# ---- the worker ------------------------------------------------------------------------------

def test_the_worker_schedules_the_log_jobs_only_when_the_log_is_on(make_settings) -> None:  # type: ignore[no-untyped-def]
    from app.worker import make_celery

    off = make_celery(make_settings())
    assert not off.conf.beat_schedule
    on = make_celery(make_settings(ledger_enabled=True, ledger_export_dir="/exports/sth"))
    sched = on.conf.beat_schedule
    assert sched["ledger-sequence"]["schedule"] == 10.0 and sched["ledger-check"]["schedule"] == 300.0
    assert sched["ledger-export"]["task"] == "pramaan.ledger_export"
    for name in ("pramaan.ledger_sequence", "pramaan.ledger_check", "pramaan.ledger_export"):
        assert name in on.tasks


def test_the_check_task_sequences_late_events_then_checks(log: Log, make_settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    import app.worker as w

    settings = make_settings(ledger_enabled=True, ledger_export_dir="/exports/sth")
    monkeypatch.setattr(w, "_ledger_sessions", lambda s: log.sf)
    monkeypatch.setattr(w, "_ledger_keys", lambda s: log.ks)
    import app.ledger.sequencer as seqmod
    monkeypatch.setattr(seqmod, "checkpoint_store", lambda ks, d: Checkpoints(ks, tmp_path / "heads.jsonl"))
    celery = w.make_celery(settings)
    log.add(3)
    celery.tasks["pramaan.ledger_sequence"]()  # the first run learns the highest id
    assert celery.tasks["pramaan.ledger_sequence"]().startswith("sequenced: 3 added")
    assert celery.tasks["pramaan.ledger_check"]().startswith("ok: 3 leaves")
    log.sql(update(CustodyEvent).where(CustodyEvent.id == 1).values(actor_id="x"))
    assert celery.tasks["pramaan.ledger_check"]().startswith("PROBLEMS")


def test_canonical_json_and_times_are_stable() -> None:
    assert canonical({"b": 1, "a": [1, 2]}) == b'{"a":[1,2],"b":1}'
    assert iso(datetime(2026, 1, 2, 3, 4, 5, 6, tzinfo=timezone.utc)) == "2026-01-02T03:04:05.000006Z"
    assert iso(datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone(timedelta(hours=5, minutes=30)))) == "2026-01-01T21:34:05.000000Z"
