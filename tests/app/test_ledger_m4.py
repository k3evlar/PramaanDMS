"""M4 review fixes for the transparency log: the checkpoint outside the database (finding 1) and the
sequencer that cannot be stalled by one row (finding 2). Each test is the reviewer's probe, made proper.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import delete, select, update

from app.crypto.bootstrap import POLICIES
from app.crypto.keys import KeyError_, LocalKeyService, OpenBaoKeyService
from app.custody.events import record
from app.custody.models import CustodyEvent
from app.ledger.checker import run_check
from app.ledger.checkpoint import Checkpoints
from app.ledger.models import LedgerAlert, LedgerLeaf, LedgerState, TreeHead
from app.ledger.sequencer import sequence_late, sequence_new

from .test_ledger import ACTOR, Log, log  # noqa: F401  (the fixture)


@pytest.fixture
def cps(log: Log, tmp_path: Path) -> Checkpoints:  # noqa: F811
    return Checkpoints(log.ks, tmp_path / "heads.jsonl")


def seq(log: Log, cps: Checkpoints):  # type: ignore[no-untyped-def]
    return sequence_new(log.sf, log.ks, checkpoints=cps, immediate=True)


def attack(log: Log) -> None:
    """The reviewer's probe: a database administrator without the key deletes the end of the log, edits a
    custody row that was already sequenced, and leaves the sequencer to sign what is left."""
    with log.sf() as s, s.begin():
        s.execute(update(CustodyEvent).where(CustodyEvent.id == 6).values(reason="REWRITTEN", details={"n": 99}))
        s.execute(delete(LedgerLeaf).where(LedgerLeaf.leaf_index >= 4))
        s.execute(delete(TreeHead).where(TreeHead.tree_size > 4))


def two_batches(log: Log, cps: Checkpoints) -> None:
    log.add(4)
    assert seq(log, cps).tree_size == 4
    log.add(4)
    assert seq(log, cps).tree_size == 8


# ---- finding 1: a log rewritten by truncation -------------------------------------------------------

def test_truncating_the_log_and_editing_rows_halts_the_sequencer_and_raises_an_alert(log: Log, cps: Checkpoints) -> None:
    two_batches(log, cps)
    assert run_check(log.sf, log.ks, checkpoints=cps).ok
    attack(log)
    assert sequence_late(log.sf, log.ks, checkpoints=cps).status == "halted"  # not re-signed as "late"
    assert seq(log, cps).status == "halted"
    with log.sf() as s:
        assert s.query(LedgerLeaf).count() == 4  # nothing was signed
        assert s.query(TreeHead).count() == 1
    assert "log_truncated" in log.kinds()
    res = run_check(log.sf, log.ks, checkpoints=cps)
    assert not res.ok and "log_truncated" in {p["kind"] for p in res.problems}
    assert seq(log, cps).status == "halted"  # it stays stopped until the database is restored


def test_the_openbao_copy_alone_catches_it_when_the_host_file_is_gone(log: Log, cps: Checkpoints) -> None:
    two_batches(log, cps)
    attack(log)
    cps.jsonl.unlink()  # type: ignore[union-attr]
    assert len(cps.read()) == 1
    assert seq(log, cps).status == "halted"
    assert "log_truncated" in log.kinds()


def test_the_host_file_alone_catches_it_when_openbao_has_no_checkpoint(log: Log, cps: Checkpoints) -> None:
    two_batches(log, cps)
    attack(log)
    log.ks._checkpoint = None  # type: ignore[attr-defined]
    assert len(cps.read()) == 1
    assert seq(log, cps).status == "halted"
    assert "log_truncated" in log.kinds()


def test_a_regrown_different_tail_is_log_rewritten(log: Log, cps: Checkpoints) -> None:
    """Same size as the checkpoint again, but a different history: the root does not match."""
    two_batches(log, cps)
    with log.sf() as s, s.begin():
        lf = s.scalars(select(LedgerLeaf).where(LedgerLeaf.leaf_index == 5)).one()
        lf.leaf_hash = "ab" * 32
    assert seq(log, cps).status == "halted"
    assert "log_rewritten" in log.kinds()


def test_the_checkpoint_is_written_after_every_head_to_both_places(log: Log, cps: Checkpoints) -> None:
    log.add(3)
    seq(log, cps)
    kv = log.ks.checkpoint_read()
    assert kv is not None and kv["tree_size"] == 3
    with log.sf() as s:
        head = s.scalars(select(TreeHead).order_by(TreeHead.tree_size.desc())).first()
        last_event = max(s.scalars(select(LedgerLeaf.custody_event_id)))
    assert head is not None
    assert (kv["root_hash"], kv["signature"], kv["key_version"], kv["last_event_id"]) == (
        head.root_hash, head.signature, head.key_version, last_event)
    log.add(2)
    seq(log, cps)
    lines = [json.loads(x) for x in cps.jsonl.read_text(encoding="utf-8").splitlines()]  # type: ignore[union-attr]
    assert [x["tree_size"] for x in lines] == [3, 5]
    assert log.ks.checkpoint_read()["tree_size"] == 5  # type: ignore[index]
    seq(log, cps)  # nothing new: no new line
    assert len(cps.jsonl.read_text(encoding="utf-8").splitlines()) == 2  # type: ignore[union-attr]


def test_a_genuinely_late_event_is_still_sequenced_with_a_checkpoint(log: Log, cps: Checkpoints) -> None:
    log.add(3)
    seq(log, cps)
    from sqlalchemy import insert
    log.sql(insert(CustodyEvent).values(id=2_000_000, event_type="document.viewed", actor_id="io.a", actor_role="IO",
                                        details={}, occurred_at=datetime.now(timezone.utc)))
    seq(log, cps)
    log.sql(insert(CustodyEvent).values(id=1_500_000, event_type="document.viewed", actor_id="io.a", actor_role="IO",
                                        details={}, occurred_at=datetime.now(timezone.utc)))
    r = sequence_late(log.sf, log.ks, checkpoints=cps)
    assert (r.status, r.late) == ("sequenced", 1)
    assert log.ks.checkpoint_read()["tree_size"] == 5  # type: ignore[index]
    assert run_check(log.sf, log.ks, checkpoints=cps).ok


def test_an_unreadable_checkpoint_stops_sequencing_without_a_false_alert(log: Log, cps: Checkpoints) -> None:
    log.add(2)

    def down() -> None:
        raise KeyError_("key service unreachable")

    log.ks.checkpoint_read = down  # type: ignore[method-assign,assignment]
    r = seq(log, cps)
    assert r.status == "checkpoint_unavailable" and log.kinds() == []
    with log.sf() as s:
        assert s.query(LedgerLeaf).count() == 0


def test_a_forged_checkpoint_does_not_verify(log: Log, cps: Checkpoints) -> None:
    two_batches(log, cps)
    kv = dict(log.ks.checkpoint_read())  # type: ignore[arg-type]
    kv["root_hash"] = "cd" * 32
    log.ks.checkpoint_write(kv)
    assert seq(log, cps).status == "halted"
    assert "checkpoint_invalid" in log.kinds()


def test_only_the_worker_may_write_the_checkpoint_path() -> None:
    worker, api = POLICIES["pramaan-worker"], POLICIES["pramaan-api"]
    line = next(x for x in worker.splitlines() if "ledger_checkpoint" in x)
    assert all(c in line for c in ("create", "update", "read"))
    assert "ledger_checkpoint" not in api
    assert "pramaan-kv/data/*" not in api and "pramaan-kv/*" not in api


def test_the_openbao_key_service_reads_and_writes_the_checkpoint_path() -> None:
    store: dict[str, str] = {}
    calls: list[tuple[str, str]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        if req.method == "POST":
            store["v"] = json.loads(req.content)["data"]["value"]
            return httpx.Response(200, json={})
        if "v" not in store:
            return httpx.Response(404, json={"errors": []})
        return httpx.Response(200, json={"data": {"data": {"value": store["v"]}}})

    ks = OpenBaoKeyService("http://bao", "t", client=httpx.Client(base_url="http://bao",
                                                                   transport=httpx.MockTransport(handler)))
    assert ks.checkpoint_read() is None
    ks.checkpoint_write({"tree_size": 3, "root_hash": "00"})
    assert ks.checkpoint_read() == {"tree_size": 3, "root_hash": "00"}
    assert {p for _, p in calls} == {"/v1/pramaan-kv/data/ledger_checkpoint"}


# ---- finding 2: one future-dated row must not stall the sequencer -------------------------------------

def test_a_future_dated_row_is_sequenced_like_any_other_and_raises_an_alert(log: Log) -> None:
    log.add(3)
    log.add(1)
    with log.sf() as s, s.begin():
        e = record(s, "document.viewed", ACTOR, details={}, reason="future")
        e.occurred_at = datetime(2099, 1, 1, tzinfo=timezone.utc)
        s.flush()
        future_id = e.id
    log.add(50)
    assert sequence_new(log.sf, log.ks).added == 0  # the first run learns the highest id
    r = sequence_new(log.sf, log.ks)
    assert r.added == 55 and r.status == "sequenced"  # the old behaviour stopped at the future row
    with log.sf() as s:
        assert s.scalar(select(LedgerLeaf).where(LedgerLeaf.custody_event_id == future_id)) is not None
    res = run_check(log.sf, log.ks)
    assert not res.ok and [p["kind"] for p in res.problems] == ["future_timestamp"]
    assert res.problems[0]["details"]["custody_event_id"] == future_id
    assert log.kinds() == ["future_timestamp"]


def test_the_previous_maximum_is_kept_in_the_database_so_a_restart_is_safe(log: Log) -> None:
    ids = log.add(3)
    sequence_new(log.sf, log.ks)
    with log.sf() as s:
        assert s.get(LedgerState, 1).prev_max_id == max(ids)  # type: ignore[union-attr]
    late = log.add(1, old=False)
    # "worker restart": nothing is kept in memory, the next call is a new run
    r = sequence_new(log.sf, log.ks)
    assert r.added == 3
    r = sequence_new(log.sf, log.ks)
    assert r.added == 1
    with log.sf() as s:
        assert s.get(LedgerState, 1).prev_max_id == late[0]  # type: ignore[union-attr]


def test_the_checker_alerts_when_events_stay_unsequenced(log: Log) -> None:
    log.add(3)
    sequence_new(log.sf, log.ks)  # learns the maximum, takes nothing
    now = datetime.now(timezone.utc)
    assert run_check(log.sf, log.ks, now=now + timedelta(minutes=2)).ok  # waiting is normal for a short time
    res = run_check(log.sf, log.ks, now=now + timedelta(minutes=30), stall_minutes=10)
    assert [p["kind"] for p in res.problems] == ["sequencer_stalled"]
    sequence_new(log.sf, log.ks)
    assert run_check(log.sf, log.ks, now=datetime.now(timezone.utc)).ok


def test_the_checker_alerts_when_signing_keeps_failing(log: Log, monkeypatch: pytest.MonkeyPatch) -> None:
    log.add(2)
    sequence_new(log.sf, log.ks)

    def broken(*a: object, **k: object) -> None:
        raise KeyError_("key service unreachable")

    monkeypatch.setattr(log.ks, "sign_batch", broken)
    assert sequence_new(log.sf, log.ks).status == "signing_failed"
    with log.sf() as s:
        assert s.get(LedgerState, 1).signing_failed_since is not None  # type: ignore[union-attr]
    now = datetime.now(timezone.utc)
    assert "signing_failed" not in [p["kind"] for p in run_check(log.sf, log.ks, now=now + timedelta(minutes=3)).problems]
    res = run_check(log.sf, log.ks, now=now + timedelta(minutes=20), stall_minutes=10)
    assert "signing_failed" in [p["kind"] for p in res.problems]
    monkeypatch.undo()
    assert sequence_new(log.sf, log.ks).status == "sequenced"
    with log.sf() as s:
        assert s.get(LedgerState, 1).signing_failed_since is None  # type: ignore[union-attr]
        assert s.query(LedgerAlert).filter(LedgerAlert.kind == "signing_failed").count() == 1  # written once
