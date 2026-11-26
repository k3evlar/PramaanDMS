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


# ---- finding 5: verify_ledger.py pinned to a kept tree head -------------------------------------------

def rewrite_and_resign(log: Log) -> None:
    """An attacker with the database AND the signing key rewrites old history and signs everything again."""
    from app.crypto.keys import LEDGER_KEY_NAME
    from app.ledger.entries import canonical, entry_message, event_dict, hash_of, head_message, leaf_data
    from app.ledger.merkle import MerkleTree

    with log.sf() as s, s.begin():
        leaves = list(s.scalars(select(LedgerLeaf).order_by(LedgerLeaf.leaf_index)))
        hashes: list[bytes] = []
        for lf in leaves:
            e = s.get(CustodyEvent, lf.custody_event_id)
            assert e is not None
            if lf.leaf_index < 5:
                e.reason = "history rewritten"
            lf.leaf_data = leaf_data(lf.leaf_index, event_dict(e), lf.late).decode("ascii")
            lf.leaf_hash = hash_of(lf.leaf_data.encode("ascii"))
            lf.signature, _ = log.ks.sign(LEDGER_KEY_NAME, entry_message(lf.leaf_index, lf.leaf_hash))
            hashes.append(bytes.fromhex(lf.leaf_hash))
        tree = MerkleTree(hashes)
        for h in s.scalars(select(TreeHead)):
            h.root_hash = tree.root(h.tree_size).hex()
            h.signature, _ = log.ks.sign(LEDGER_KEY_NAME, head_message(h.tree_size, h.root_hash, h.head_time))
    assert canonical({}) == b"{}"


def test_a_resigned_rewritten_log_passes_the_servers_own_consistency_answer_but_fails_the_kept_head(
        log: Log, tmp_path: Path) -> None:
    from .test_ledger import get, save, tool

    log.add(5)
    log.sequence()
    log.add(4)
    log.sequence()
    log.add(6)
    log.sequence()  # heads of size 5, 9, 15
    keys = save(tmp_path, "trusted_keys.json", log.api.client.get("/ledger/public-keys").json())
    kept = save(tmp_path, "kept.json", get(log, "/ledger/proof/consistency", first=5, second=9).json()["first_head"])  # kept at size 5
    proof_before = get(log, "/ledger/proof/consistency", first=5, second=15).json()
    good = tool("consistency", "--proof", save(tmp_path, "c0.json", proof_before), "--pubkey", keys, "--kept", kept)
    assert good.returncode == 0 and good.stdout.startswith("OK") and "the kept one" in good.stdout, good.stdout + good.stderr

    rewrite_and_resign(log)
    proof = get(log, "/ledger/proof/consistency", first=5, second=15).json()
    own = tool("consistency", "--proof", save(tmp_path, "c1.json", proof), "--pubkey", keys)
    assert own.returncode == 0, own.stdout  # the server's answer is consistent with itself and correctly signed
    pinned = tool("consistency", "--proof", save(tmp_path, "c2.json", proof), "--pubkey", keys, "--kept", kept)
    assert pinned.returncode == 1 and pinned.stdout.startswith("FAIL"), pinned.stdout


def test_an_export_of_the_same_size_with_another_root_fails_the_kept_head(log: Log, tmp_path: Path) -> None:
    from app.ledger.export import export_latest_head

    from .test_ledger import save, tool

    log.add(5)
    log.sequence()
    day1 = export_latest_head(log.sf, log.ks, tmp_path / "a", now=datetime(2026, 11, 27, tzinfo=timezone.utc))
    assert day1 is not None
    keys = save(tmp_path, "k.json", json.loads(day1.read_text())["public_keys"])
    assert tool("export", "--file", str(day1), "--pubkey", keys, "--kept", str(day1)).returncode == 0
    rewrite_and_resign(log)
    day2 = export_latest_head(log.sf, log.ks, tmp_path / "b", now=datetime(2026, 11, 28, tzinfo=timezone.utc))
    assert day2 is not None
    assert tool("export", "--file", str(day2), "--pubkey", keys).returncode == 0  # signed correctly
    r = tool("export", "--file", str(day2), "--pubkey", keys, "--kept", str(day1))
    assert r.returncode == 1 and "different roots" in r.stdout


def test_the_kept_file_can_be_heads_jsonl_and_the_embedded_key_needs_an_explicit_flag(
        log: Log, cps: Checkpoints, tmp_path: Path) -> None:
    from app.ledger.export import export_latest_head

    from .test_ledger import save, tool

    log.add(3)
    seq(log, cps)
    log.add(2)
    seq(log, cps)
    p = export_latest_head(log.sf, log.ks, tmp_path / "e", now=datetime(2026, 11, 27, tzinfo=timezone.utc))
    assert p is not None
    keys = save(tmp_path, "k.json", json.loads(p.read_text())["public_keys"])
    jl = str(cps.jsonl)
    assert tool("export", "--file", str(p), "--pubkey", keys, "--kept", jl).returncode == 0  # last line: same size
    r = tool("export", "--file", str(p), "--pubkey", keys, "--kept", jl, "--kept-size", "3")
    assert r.returncode == 0 and "size 3" in r.stdout
    # no trusted key: refused (2), not silently taken from the file; with the flag it works and warns
    r = tool("export", "--file", str(p))
    assert r.returncode == 2 and "--pubkey" in r.stderr
    r = tool("export", "--file", str(p), "--use-embedded-key")
    assert r.returncode == 0 and "WARNING" in r.stderr
    # a kept head that was signed by another key fails
    other = save(tmp_path, "other.json", {"versions": [{"version": 1, "public_key_base64": "A" * 43 + "="}]})
    assert tool("export", "--file", str(p), "--pubkey", other).returncode == 1
