"""Requests for one account sent at the same moment (Phase 17 review finding 1).

Each test pauses one request (thread "B") after it has read the account row, lets another request
finish and commit, then lets B go on with what it read. Before the fix, B overwrote the other
request's write: the lockout never tripped, and one TOTP or backup code signed in twice. Method
adapted from the independent review's demonstration script. A file SQLite database is used so the
threads share it; PostgreSQL also locks the row (SELECT ... FOR UPDATE).
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyotp
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.access.identity import Actor
from app.auth import mfa, passwords, service
from app.auth.models import BackupCode, User
from app.errors import ApiError
from app.models import Base

KEY = "test-only-auth-key-" + "x" * 32
PW = "aaaa-bbbb-cccc-1111"
NOW = datetime(2026, 11, 25, 10, 0, 0, tzinfo=timezone.utc)
POLICY = service.Policy()


@pytest.fixture
def sf(tmp_path: Path) -> sessionmaker[Session]:
    eng = create_engine(f"sqlite:///{(tmp_path / 'race.db').as_posix()}",
                        connect_args={"check_same_thread": False, "timeout": 10})
    Base.metadata.create_all(eng)
    factory = sessionmaker(eng, expire_on_commit=False)
    service.create_user(factory, "USR-IO-4491", "x", "IO", PW, by=Actor("setup", "ADMIN"), now=NOW)
    yield factory
    eng.dispose()


def paused(target: Callable[[], Any], obj: Any, name: str, monkeypatch: pytest.MonkeyPatch,
           when: Callable[[Any], bool] = lambda r: True) -> tuple[threading.Thread, threading.Event, dict[str, Any]]:
    """Start `target` in thread B and stop it inside obj.name (after the account was read)."""
    real = getattr(obj, name)
    read, release, box = threading.Event(), threading.Event(), {}

    def wrapped(*a: Any, **kw: Any) -> Any:
        r = real(*a, **kw)
        if threading.current_thread().name.startswith("B") and when(r):
            read.set()
            release.wait(10)
        return r

    monkeypatch.setattr(obj, name, wrapped)

    def run() -> None:
        try:
            box["ok"] = target()
        except ApiError as e:
            box["err"] = e.code

    t = threading.Thread(target=run, name=f"B-{name}")
    t.start()
    assert read.wait(10), "B never reached the pause point"
    monkeypatch.setattr(obj, name, real)
    return t, release, box


def enrol(sf: sessionmaker[Session]) -> tuple[str, list[str]]:
    secret, codes = mfa.new_secret(), mfa.new_backup_codes()
    with sf() as s, s.begin():
        u = s.scalars(select(User)).one()
        u.totp_secret_enc, u.mfa_enrolled = mfa.seal_secret(secret, KEY), True
        for c in codes:
            s.add(BackupCode(user_id=u.id, code_hash=mfa.hash_backup_code(c)))
    return secret, codes


def test_wrong_passwords_sent_together_all_count(sf: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch) -> None:
    waiting = [paused(lambda i=i: service.login(sf, "USR-IO-4491", f"wrong-{i}", policy=POLICY, now=NOW, ip=None),
                      passwords, "verify", monkeypatch) for i in range(4)]
    for t, release, _ in waiting:  # all four read failed_attempts=0 before any of them writes
        release.set()
        t.join()
    with pytest.raises(ApiError) as e:
        service.login(sf, "USR-IO-4491", "wrong-5", policy=POLICY, now=NOW, ip=None)
    assert e.value.code == "account_locked"  # the fifth wrong password locks, as the policy says
    with pytest.raises(ApiError) as e:
        service.login(sf, "USR-IO-4491", PW, policy=POLICY, now=NOW, ip=None)
    assert e.value.code == "account_locked"


def test_one_totp_code_signs_in_once_even_when_sent_twice_at_once(sf: sessionmaker[Session],
                                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    secret, _ = enrol(sf)
    t1, _ = service.login(sf, "USR-IO-4491", PW, policy=POLICY, now=NOW, ip=None)
    t2, _ = service.login(sf, "USR-IO-4491", PW, policy=POLICY, now=NOW, ip=None)
    code = pyotp.TOTP(secret).at(NOW)
    t, release, box = paused(lambda: service.second_factor(sf, t2, code, server_secret=KEY, policy=POLICY, now=NOW,
                                                           ip=None), mfa, "open_secret", monkeypatch)
    service.second_factor(sf, t1, code, server_secret=KEY, policy=POLICY, now=NOW, ip=None)
    release.set()
    t.join()
    assert box == {"err": "code_wrong"}


def test_one_backup_code_signs_in_once_even_when_sent_twice_at_once(sf: sessionmaker[Session],
                                                                     monkeypatch: pytest.MonkeyPatch) -> None:
    _, codes = enrol(sf)
    t1, _ = service.login(sf, "USR-IO-4491", PW, policy=POLICY, now=NOW, ip=None)
    t2, _ = service.login(sf, "USR-IO-4491", PW, policy=POLICY, now=NOW, ip=None)
    t, release, box = paused(lambda: service.second_factor(sf, t2, codes[0], server_secret=KEY, policy=POLICY, now=NOW,
                                                           ip=None), mfa, "backup_code_matches", monkeypatch,
                             when=lambda r: r is True)
    service.second_factor(sf, t1, codes[0], server_secret=KEY, policy=POLICY, now=NOW, ip=None)
    release.set()
    t.join()
    assert box == {"err": "code_wrong"}
