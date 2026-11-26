"""M4 review fix 7: a new version, a hold, a release and an archive lock the document row (SELECT ... FOR UPDATE)
and then check again, so an archive and a new version cannot both pass their checks and both write.

The tests run on SQLite, which has no row locks, so they check what can be checked there: that every one of the
four writers takes the lock BEFORE its state check, and that the statement is FOR UPDATE on PostgreSQL."""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.crypto.keys import LocalKeyService
from app.custody import holds

from . import samples
from .test_custody_phase21 import IO, SHO, World


@pytest.fixture
def w(make_api) -> World:  # type: ignore[no-untyped-def]
    return World(make_api(auth_secret_key="test-only-auth-key-" + "x" * 32, key_service=LocalKeyService()))


def spy(monkeypatch: pytest.MonkeyPatch, checks: tuple[str, ...]) -> list[str]:
    """Record every call to lock_document and to the named state checks, in order."""
    calls: list[str] = []
    real_lock = holds.lock_document

    def lock(s: Session, doc_id: Any) -> Any:
        calls.append("lock")
        return real_lock(s, doc_id)

    monkeypatch.setattr(holds, "lock_document", lock)
    for name in checks:
        real = getattr(holds, name)

        def wrapped(*a: Any, _real: Any = real, _name: str = name, **k: Any) -> Any:
            calls.append(_name)
            return _real(*a, **k)

        monkeypatch.setattr(holds, name, wrapped)
    return calls


def test_the_lock_statement_is_select_for_update_on_the_document(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []
    real = Session.execute

    def execute(self: Session, stmt: Any, *a: Any, **k: Any) -> Any:
        seen.append(str(stmt.compile(dialect=postgresql.dialect())) if hasattr(stmt, "compile") else "")
        return real(self, stmt, *a, **k)

    with w.api.sf() as s, s.begin():
        monkeypatch.setattr(Session, "execute", execute)
        import uuid
        holds.lock_document(s, uuid.UUID(w.doc))
    sql = seen[-1]
    assert "FROM documents" in sql and sql.rstrip().endswith("FOR UPDATE")


def test_a_new_version_takes_the_document_lock_before_it_checks_for_an_archive(w: World,
                                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    calls = spy(monkeypatch, ("is_archived",))
    r = w.post(f"/documents/{w.doc}/versions", IO, data={"reason": "A clearer scan came in"},
               files={"file": ("fir.pdf", samples.pdf(2), "application/pdf")})
    assert r.status_code == 201, r.text
    assert "lock" in calls
    assert calls.index("lock") < len(calls) - 1 - calls[::-1].index("is_archived")  # the re-check comes after the lock


def test_archive_and_release_take_the_document_lock_before_their_checks(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    assert w.hold().status_code == 201
    hold_id = w.detail()["legal_hold_id"]
    rid = w.ask("legal_hold.release", hold_id).json()["id"]
    assert w.decide(rid, SHO).status_code == 200
    calls = spy(monkeypatch, ("check_release_target", "check_archive_target"))
    assert w.post(f"/approvals/{rid}/execute", IO).status_code == 200
    assert calls[:2] == ["lock", "check_release_target"], calls

    rid = w.ask("document.archive", w.doc).json()["id"]
    assert w.decide(rid, SHO).status_code == 200
    calls.clear()
    assert w.post(f"/approvals/{rid}/execute", IO).status_code == 200
    assert calls[:2] == ["lock", "check_archive_target"], calls


def test_placing_a_hold_takes_the_document_lock_first(w: World, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = spy(monkeypatch, ("status",))
    assert w.hold().status_code == 201
    assert calls[:2] == ["lock", "status"], calls


def test_after_the_lock_an_archive_that_won_the_race_stops_the_new_version(w: World,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    """The writer that gets the lock second sees the first one's commit: here the archive lands while the new
    version's file is being stored (after its first check), and the locked re-check refuses the version."""
    from app.evidence.intake import IntakeService as Intake

    real_store = Intake._store

    def store_then_archive(self: Any, *a: Any, **k: Any) -> Any:
        out = real_store(self, *a, **k)
        monkeypatch.setattr(Intake, "_store", real_store)
        w.archive()  # the archive commits in its own transaction while the version is between its checks
        return out

    monkeypatch.setattr(Intake, "_store", store_then_archive)
    r = w.post(f"/documents/{w.doc}/versions", IO, data={"reason": "A clearer scan came in"},
               files={"file": ("fir.pdf", samples.pdf(2), "application/pdf")})
    assert r.status_code == 409 and r.json()["error"] == "document_archived", r.text
    assert len(w.detail()["versions"]) == 1
