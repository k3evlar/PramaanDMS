"""Phase 16 sign-in: passwords, TOTP, backup codes, lockout, sessions, CSRF and custody events.

The app gets a clock the tests move by hand, so idle and absolute session limits, lockout and TOTP
time steps are checked without waiting.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import pyotp
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.access.identity import Actor
from app.auth import mfa, passwords, service
from app.auth.models import AuthSession, User
from app.custody.models import CustodyEvent
from app.evidence.storage import InMemoryObjectStore
from app.main import create_app

from .conftest import settings_kwargs, sqlite_sessions

CSRF = {"X-Pramaan-CSRF": "1"}
PASSWORD = "aaaa-bbbb-cccc-1111"  # test-only, low entropy so secret scanners stay quiet
AUTH_KEY = "test-only-auth-key-" + "x" * 32  # low entropy on purpose: a fake, not a secret
ADMIN = Actor("setup", "ADMIN")
START = datetime(2026, 11, 12, 10, 0, 0, tzinfo=timezone.utc)


@dataclass
class Clock:
    t: datetime = START

    def __call__(self) -> datetime:
        return self.t

    def advance(self, **kw: float) -> None:
        self.t += timedelta(**kw)


@dataclass
class Env:
    client: TestClient
    sf: sessionmaker[Session]
    clock: Clock
    secrets: dict[str, str] = field(default_factory=dict)  # user name -> TOTP secret

    def new_client(self) -> TestClient:
        return TestClient(self.client.app, raise_server_exceptions=False)

    def code(self, username: str, offset_steps: int = 0) -> str:
        return pyotp.TOTP(self.secrets[username]).at(self.clock() + timedelta(seconds=30 * offset_steps))

    def events(self, prefix: str = "auth.") -> list[CustodyEvent]:
        with self.sf() as s:
            return [e for e in s.scalars(select(CustodyEvent).order_by(CustodyEvent.id)) if e.event_type.startswith(prefix)]

    def user(self, username: str) -> User:
        with self.sf() as s:
            return s.scalars(select(User).where(User.username == username)).one()


def make_env(**overrides: Any) -> Env:
    from app.config import Settings

    kw = {"auth_secret_key": AUTH_KEY, "session_cookie_secure": False, "dev_identity": False}
    kw.update(overrides)
    sf, clock = sqlite_sessions(), Clock()
    app = create_app(Settings(**settings_kwargs(**kw)), checks={}, session_factory=sf,
                     object_store=InMemoryObjectStore(), enqueue_ocr=lambda _: None, enqueue_verify=lambda _: None,
                     clock=clock)
    return Env(TestClient(app, raise_server_exceptions=False), sf, clock)


@pytest.fixture
def env() -> Env:
    return make_env()


def add_user(env: Env, username: str = "USR-IO-4491", role: str = "IO") -> None:
    service.create_user(env.sf, username, "Insp. K. Rao", role, PASSWORD, by=ADMIN, now=env.clock())


def login(env: Env, client: TestClient | None = None, username: str = "USR-IO-4491", password: str = PASSWORD) -> Any:
    return (client or env.client).post("/auth/login", json={"username": username, "password": password}, headers=CSRF)


def enrol(env: Env, client: TestClient | None = None, username: str = "USR-IO-4491") -> list[str]:
    """First sign-in: password, set up the app, confirm a code. Returns the backup codes."""
    c = client or env.client
    assert login(env, c, username).json() == {"next": "enrol"}
    start = c.post("/auth/enrol/start", headers=CSRF)
    assert start.status_code == 200, start.text
    env.secrets[username] = start.json()["secret"]
    done = c.post("/auth/enrol/confirm", json={"code": env.code(username)}, headers=CSRF)
    assert done.status_code == 200, done.text
    return done.json()["backup_codes"]


def full_login(env: Env, client: TestClient | None = None, username: str = "USR-IO-4491") -> Any:
    c = client or env.client
    assert login(env, c, username).json() == {"next": "mfa"}
    return c.post("/auth/mfa", json={"code": env.code(username)}, headers=CSRF)


# Passwords (ASVS V6.2)

def test_password_rules() -> None:
    assert passwords.problems("short-pass") == ["Use at least 12 characters."]
    assert passwords.problems("x" * 129) == ["Use at most 128 characters."]
    # Only 10 of the 10,000 listed passwords have 12 or more characters, so the length rule does most
    # of the work; the list still refuses those (case-insensitive).
    assert passwords.problems("Unbelievable") == ["This password is too common. Choose another."]
    assert "Do not use your user name in the password." in passwords.problems("Officer.Rao.4491!!", "officer.rao.4491")
    assert passwords.problems("MyPramaanLogin2026") == ["Do not use the name of this system in the password."]
    assert passwords.problems("correct horse battery") == []  # spaces allowed, no composition rules
    assert passwords.problems("ಪ್ರಮಾಣ ದಾಖಲೆ ಪರಿಶೀಲನೆ") == []  # any Unicode
    assert len(passwords.common_passwords()) > 9000


def test_argon2id_hash_verifies_and_is_salted() -> None:
    h1, h2 = passwords.hash_password(PASSWORD), passwords.hash_password(PASSWORD)
    assert h1.startswith("$argon2id$") and h1 != h2
    assert passwords.verify(h1, PASSWORD) and not passwords.verify(h1, PASSWORD + "x")
    assert not passwords.verify("not a hash", PASSWORD)
    assert not passwords.needs_rehash(h1)


# TOTP and backup codes (ASVS V6.5)

def test_totp_accepts_one_step_of_drift_and_refuses_replay() -> None:
    secret = mfa.new_secret()
    totp = pyotp.TOTP(secret)
    step = mfa.step_of(START)
    assert mfa.check_totp(secret, totp.at(START), None, START) == step
    assert mfa.check_totp(secret, totp.at(START - timedelta(seconds=30)), None, START) == step - 1
    assert mfa.check_totp(secret, totp.at(START + timedelta(seconds=30)), None, START) == step + 1
    assert mfa.check_totp(secret, totp.at(START + timedelta(seconds=90)), None, START) is None  # 3 steps away
    assert mfa.check_totp(secret, totp.at(START), step, START) is None  # this step was used already
    assert mfa.check_totp(secret, totp.at(START), step + 1, START) is None  # a later code was used already
    assert mfa.check_totp(secret, "12345", None, START) is None
    assert mfa.check_totp(secret, "abcdef", None, START) is None
    code = totp.at(START)
    assert mfa.check_totp(secret, f"{code[:3]} {code[3:]}", None, START) == step  # a space is fine


def test_backup_codes_are_random_and_compared_by_hash() -> None:
    codes = mfa.new_backup_codes()
    assert len(codes) == 10 and len(set(codes)) == 10
    assert all(len(c) == 11 and c[5] == "-" for c in codes)
    stored = mfa.hash_backup_code(codes[0])
    assert stored.startswith("$argon2id$") and stored != mfa.hash_backup_code(codes[0])  # salted
    assert mfa.backup_code_matches(stored, codes[0].upper().replace("-", " "))
    assert not mfa.backup_code_matches(stored, codes[1]) and not mfa.backup_code_matches("not a hash", codes[0])
    assert mfa.looks_like_backup_code(codes[0]) and not mfa.looks_like_backup_code("123456")


def test_totp_secret_is_stored_encrypted() -> None:
    secret = mfa.new_secret()
    sealed = mfa.seal_secret(secret, AUTH_KEY)
    assert secret not in sealed and sealed != mfa.seal_secret(secret, AUTH_KEY)  # fresh nonce each time
    assert mfa.open_secret(sealed, AUTH_KEY) == secret
    with pytest.raises(Exception):
        mfa.open_secret(sealed, AUTH_KEY + "-other")


def test_create_user_checks_name_role_and_password(env: Env) -> None:
    with pytest.raises(ValueError, match="role"):
        service.create_user(env.sf, "USR-X-1", "X", "BOSS", PASSWORD, by=ADMIN, now=START)
    with pytest.raises(ValueError, match="user name"):
        service.create_user(env.sf, "a b", "X", "IO", PASSWORD, by=ADMIN, now=START)
    with pytest.raises(ValueError, match="too common"):
        service.create_user(env.sf, "USR-X-1", "X", "IO", "unbelievable", by=ADMIN, now=START)
    add_user(env)
    with pytest.raises(ValueError, match="exists"):
        add_user(env)
    u = env.user("USR-IO-4491")
    assert u.password_hash.startswith("$argon2id$") and PASSWORD not in u.password_hash
    assert not u.mfa_enrolled and u.totp_secret_enc is None


# The sign-in flow

def test_first_sign_in_enrols_the_second_factor_then_the_session_works(env: Env) -> None:
    add_user(env)
    codes = enrol(env)
    assert len(codes) == 10
    me = env.client.get("/auth/me")
    assert me.status_code == 200 and me.json() == {"user_id": "USR-IO-4491", "display_name": "Insp. K. Rao", "role": "IO",
                                               "must_change_password": False}
    # The session is the caller for the case routes: no identity headers needed.
    r = env.client.post("/cases", json={"title": "Theft at Central Market"}, headers=CSRF)
    assert r.status_code == 201, r.text
    assert env.client.get("/cases").json()[0]["your_role"] == "IO"
    u = env.user("USR-IO-4491")
    assert u.mfa_enrolled and env.secrets["USR-IO-4491"] not in (u.totp_secret_enc or "")
    kinds = [e.event_type for e in env.events()]
    assert kinds == ["auth.user_created", "auth.password_ok", "auth.mfa_enrolled"]


def test_later_sign_ins_ask_for_a_code(env: Env) -> None:
    add_user(env)
    enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    env.clock.advance(seconds=30)
    r = full_login(env)
    assert r.status_code == 200 and r.json()["user_id"] == "USR-IO-4491"
    assert env.events()[-1].event_type == "auth.login_succeeded"
    assert env.events()[-1].details == {"second_factor": "totp"}


def test_the_password_step_alone_gives_no_access(env: Env) -> None:
    add_user(env)
    enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    assert login(env).json() == {"next": "mfa"}
    assert env.client.get("/auth/me").status_code == 401
    assert env.client.get("/cases").status_code == 401
    # and the pending step runs out after 5 minutes
    env.clock.advance(minutes=6)
    r = env.client.post("/auth/mfa", json={"code": env.code("USR-IO-4491")}, headers=CSRF)
    assert r.status_code == 401 and r.json()["error"] == "session_expired"


def test_the_session_token_changes_after_the_second_factor(env: Env) -> None:
    add_user(env)
    enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    env.clock.advance(seconds=30)
    login(env)
    pending = env.client.cookies.get("pramaan_session")
    env.client.post("/auth/mfa", json={"code": env.code("USR-IO-4491")}, headers=CSRF)
    full = env.client.cookies.get("pramaan_session")
    assert pending and full and pending != full
    other = env.new_client()
    other.cookies.set("pramaan_session", pending)
    assert other.get("/auth/me").status_code == 401  # the old token gives nothing
    with env.sf() as s:  # only hashes are stored
        stored = {a.token_hash for a in s.scalars(select(AuthSession))}
    assert pending not in stored and full not in stored and service.token_hash(full) in stored


def test_wrong_password_and_unknown_user_get_the_same_answer(env: Env) -> None:
    add_user(env)
    wrong = login(env, password="not-the-password-1")
    unknown = login(env, username="USR-NOBODY-1")
    bad_name = login(env, username="no spaces allowed")
    for r in (wrong, unknown, bad_name):
        assert r.status_code == 401 and r.json()["error"] == "sign_in_failed"
        assert r.json()["message"] == "The user name or password is wrong."
        assert "set-cookie" not in r.headers
    assert [e.event_type for e in env.events()][1:] == ["auth.login_failed"] * 3
    # Unknown names are never written as typed (they may be a password typed in the wrong box), only as a
    # keyed tag, the same for the same name (review finding 4).
    assert {e.actor_id for e in env.events()[1:]} == {"USR-IO-4491", "unknown"}
    tags = [e.details.get("name_tag") for e in env.events()[2:]]
    assert all(t and len(t) == 16 for t in tags) and "USR-NOBODY-1" not in json.dumps([e.details for e in env.events()])
    login(env, username="USR-NOBODY-1")
    assert env.events()[-1].details["name_tag"] == tags[0]


def test_wrong_totp_code_is_refused(env: Env) -> None:
    add_user(env)
    enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    env.clock.advance(seconds=30)
    login(env)
    r = env.client.post("/auth/mfa", json={"code": "000000"}, headers=CSRF)
    assert r.status_code == 401 and r.json()["error"] == "code_wrong"
    assert env.events()[-1].event_type == "auth.mfa_failed"
    # the pending step is still usable for a right code
    assert env.client.post("/auth/mfa", json={"code": env.code("USR-IO-4491")}, headers=CSRF).status_code == 200


def test_a_totp_code_works_only_once(env: Env) -> None:
    add_user(env)
    enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    env.clock.advance(seconds=30)
    code = env.code("USR-IO-4491")
    login(env)
    assert env.client.post("/auth/mfa", json={"code": code}, headers=CSRF).status_code == 200
    # someone who saw the code tries it again within the same 30 seconds
    other = env.new_client()
    login(env, other)
    r = other.post("/auth/mfa", json={"code": code}, headers=CSRF)
    assert r.status_code == 401 and r.json()["error"] == "code_wrong"


def test_a_backup_code_works_once(env: Env) -> None:
    add_user(env)
    codes = enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    login(env)
    r = env.client.post("/auth/mfa", json={"code": codes[0].upper()}, headers=CSRF)
    assert r.status_code == 200
    assert [e.event_type for e in env.events()][-2:] == ["auth.backup_code_used", "auth.login_succeeded"]
    env.client.post("/auth/logout", headers=CSRF)
    login(env)
    r = env.client.post("/auth/mfa", json={"code": codes[0]}, headers=CSRF)
    assert r.status_code == 401
    assert env.client.post("/auth/mfa", json={"code": codes[1]}, headers=CSRF).status_code == 200


def test_enrolment_refuses_a_wrong_first_code(env: Env) -> None:
    add_user(env)
    login(env)
    secret = env.client.post("/auth/enrol/start", headers=CSRF).json()["secret"]
    r = env.client.post("/auth/enrol/confirm", json={"code": "000000"}, headers=CSRF)
    assert r.status_code == 401 and not env.user("USR-IO-4491").mfa_enrolled
    good = pyotp.TOTP(secret).at(env.clock())
    assert env.client.post("/auth/enrol/confirm", json={"code": good}, headers=CSRF).status_code == 200
    # an enrolled account cannot start enrolment again through the password step
    env.client.post("/auth/logout", headers=CSRF)
    login(env)
    assert env.client.post("/auth/enrol/start", headers=CSRF).status_code == 401


def test_enrol_start_answers_a_qr_code(env: Env) -> None:
    add_user(env)
    login(env)
    body = env.client.post("/auth/enrol/start", headers=CSRF).json()
    assert body["uri"].startswith("otpauth://totp/Pramaan%20DMS:USR-IO-4491?secret=")
    assert body["qr_svg"].startswith("<svg")


# Lockout (ASVS V6.3)

def test_five_wrong_passwords_lock_the_account_for_15_minutes(env: Env) -> None:
    add_user(env)
    enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    for _ in range(4):
        assert login(env, password="wrong-password-99").status_code == 401
    r = login(env, password="wrong-password-99")
    assert r.status_code == 429 and r.json()["error"] == "account_locked"
    assert "15 minutes" in r.json()["message"]
    assert login(env).status_code == 429  # even the right password, while locked
    env.clock.advance(minutes=14)
    assert login(env).status_code == 429
    env.clock.advance(minutes=2)
    assert login(env).json() == {"next": "mfa"}
    kinds = [e.event_type for e in env.events()]
    assert kinds.count("auth.locked") == 1 and kinds.count("auth.login_blocked") == 2


def test_wrong_codes_count_toward_the_lock(env: Env) -> None:
    add_user(env)
    enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    login(env, password="wrong-password-99")
    login(env, password="wrong-password-99")
    login(env)
    for _ in range(2):
        assert env.client.post("/auth/mfa", json={"code": "000000"}, headers=CSRF).status_code == 401
    r = env.client.post("/auth/mfa", json={"code": "111111"}, headers=CSRF)
    assert r.status_code == 429
    # the pending session is ended with the lock, so a right code now does not help
    env.clock.advance(seconds=30)
    assert env.client.post("/auth/mfa", json={"code": env.code("USR-IO-4491")}, headers=CSRF).status_code == 401


def test_a_successful_sign_in_resets_the_count(env: Env) -> None:
    add_user(env)
    enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    for _ in range(4):
        login(env, password="wrong-password-99")
    env.clock.advance(seconds=30)
    assert full_login(env).status_code == 200
    assert env.user("USR-IO-4491").failed_attempts == 0


def test_an_admin_can_unlock(env: Env) -> None:
    add_user(env)
    for _ in range(5):
        login(env, password="wrong-password-99")
    assert login(env).status_code == 429
    assert service.unlock(env.sf, "USR-IO-4491", by=ADMIN, now=env.clock())
    assert login(env).status_code == 200
    assert env.events()[-2].event_type == "auth.unlocked"
    assert not service.unlock(env.sf, "USR-NOBODY-1", by=ADMIN, now=env.clock())


def test_a_disabled_account_cannot_sign_in(env: Env) -> None:
    add_user(env)
    enrol(env)
    with env.sf() as s, s.begin():
        s.scalars(select(User)).one().disabled = True
    assert env.client.get("/auth/me").status_code == 401  # the open session ends too
    env.client.post("/auth/logout", headers=CSRF)
    assert login(env).status_code == 401


# Sessions (ASVS V7)

def test_a_session_ends_after_15_idle_minutes(env: Env) -> None:
    add_user(env)
    enrol(env)
    env.clock.advance(minutes=14)
    assert env.client.get("/auth/me").status_code == 200  # used: the idle clock starts again
    env.clock.advance(minutes=14)
    assert env.client.get("/auth/me").status_code == 200
    env.clock.advance(minutes=16)
    r = env.client.get("/auth/me")
    assert r.status_code == 401
    assert env.events()[-1].event_type == "auth.session_expired"
    assert env.events()[-1].details == {"reason": "idle"}
    env.clock.advance(minutes=1)
    assert env.client.get("/auth/me").status_code == 401  # it stays ended


def test_a_session_ends_8_hours_after_sign_in_even_when_used(env: Env) -> None:
    add_user(env)
    enrol(env)
    for _ in range(47):  # every 10 minutes for 7 h 50 min
        env.clock.advance(minutes=10)
        assert env.client.get("/auth/me").status_code == 200
    env.clock.advance(minutes=10)
    assert env.client.get("/auth/me").status_code == 401
    assert env.events()[-1].details == {"reason": "ended"}


def test_session_limits_come_from_settings() -> None:
    env = make_env(session_idle_minutes=5, lockout_threshold=3, lockout_minutes=1)
    add_user(env)
    enrol(env)
    env.clock.advance(minutes=6)
    assert env.client.get("/auth/me").status_code == 401
    for _ in range(3):
        r = login(env, password="wrong-password-99")
    assert r.status_code == 429 and "1 minutes" in r.json()["message"]


def test_logout_ends_this_session_and_logout_all_ends_every_one(env: Env) -> None:
    add_user(env)
    enrol(env)
    laptop, phone = env.client, env.new_client()
    env.clock.advance(seconds=30)
    assert full_login(env, phone).status_code == 200
    r = phone.post("/auth/logout", headers=CSRF)
    assert r.json() == {"sessions_ended": 1} and phone.get("/auth/me").status_code == 401
    assert laptop.get("/auth/me").status_code == 200
    env.clock.advance(seconds=30)
    full_login(env, phone)
    r = laptop.post("/auth/logout-all", headers=CSRF)
    assert r.json() == {"sessions_ended": 2}
    assert laptop.get("/auth/me").status_code == 401 and phone.get("/auth/me").status_code == 401
    assert env.events()[-1].event_type == "auth.logout_all"
    assert env.new_client().post("/auth/logout-all", headers=CSRF).status_code == 401


def test_cookie_flags_in_the_stack_settings() -> None:
    env = make_env(session_cookie_secure=True)
    add_user(env)
    r = login(env)
    cookie = r.headers["set-cookie"]
    assert cookie.startswith("__Host-pramaan_session=")
    for flag in ("HttpOnly", "Secure", "SameSite=strict", "Path=/", "Max-Age=300"):
        assert flag.lower() in cookie.lower(), flag
    assert "domain" not in cookie.lower()
    assert r.headers["cache-control"] == "no-store"


def test_sign_in_needs_the_server_secret() -> None:
    env = make_env(auth_secret_key=None)
    r = login(env)
    assert r.status_code == 503 and r.json()["error"] == "sign_in_unconfigured"
    assert env.client.get("/cases").status_code == 401


def test_the_server_secret_must_be_strong() -> None:
    from pydantic import ValidationError

    from app.config import Settings

    for weak in ("change-me", "too-short-but-not-a-placeholder"):
        with pytest.raises(ValidationError, match="PRAMAAN_AUTH_SECRET_KEY"):
            Settings(**settings_kwargs(auth_secret_key=weak))


# CSRF (ASVS V3.5)

def test_auth_posts_need_the_csrf_header(env: Env) -> None:
    add_user(env)
    r = env.client.post("/auth/login", json={"username": "USR-IO-4491", "password": PASSWORD})
    assert r.status_code == 403 and r.json()["error"] == "csrf_check_failed"
    assert env.events() and env.events()[-1].event_type == "auth.user_created"  # nothing else happened


def test_cookie_requests_that_change_data_need_the_csrf_header(env: Env) -> None:
    add_user(env)
    enrol(env)
    r = env.client.post("/cases", json={"title": "Forged from another site"})
    assert r.status_code == 403
    assert env.client.get("/cases").status_code == 200  # reads are not checked
    assert env.client.post("/cases", json={"title": "From the app"}, headers=CSRF).status_code == 201


def test_header_identity_is_ignored_when_it_is_off(env: Env) -> None:
    r = env.client.get("/cases", headers={"X-Pramaan-User": "USR-IO-4491", "X-Pramaan-Role": "IO"})
    assert r.status_code == 401 and r.json()["error"] == "unauthenticated"


def test_no_password_or_code_reaches_the_custody_log(env: Env) -> None:
    add_user(env)
    codes = enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    login(env, password="wrong-password-99")
    login(env)
    env.client.post("/auth/mfa", json={"code": "000000"}, headers=CSRF)
    env.client.post("/auth/mfa", json={"code": codes[3]}, headers=CSRF)
    dump = json.dumps([[e.event_type, e.actor_id, e.details] for e in env.events()])
    for secret in (PASSWORD, "wrong-password-99", "000000", codes[3], codes[3].replace("-", ""),
                   env.secrets["USR-IO-4491"]):
        assert secret not in dump, secret


def test_a_session_from_one_user_never_acts_as_another(env: Env) -> None:
    add_user(env)
    add_user(env, "USR-CLK-8821", "CLERK")
    enrol(env)
    enrol(env, env.new_client(), "USR-CLK-8821")
    r = env.client.get("/cases", headers={"X-Pramaan-User": "USR-CLK-8821", "X-Pramaan-Role": "CLERK"})
    assert r.status_code == 200
    me = env.client.get("/auth/me", headers={"X-Pramaan-User": "USR-CLK-8821"}).json()
    assert me["user_id"] == "USR-IO-4491"  # the session wins over any header
    assert uuid.UUID(str(env.user("USR-CLK-8821").id))


# The admin tool (app/auth/cli.py)

def test_seed_demo_makes_enrolled_accounts_once(env: Env) -> None:
    import io
    import re

    from app.auth import cli

    out = io.StringIO()
    made = cli.seed_demo(env.sf, AUTH_KEY, out)
    assert made == ["USR-IO-4491", "USR-SHO-1002", "USR-CLK-8821", "USR-AUD-3004", "USR-ADM-0001"]
    text = out.getvalue()
    password = re.search(r"USR-CLK-8821 .*?\n  password:\s+(\S+)\n  TOTP secret:\s+(\S+)", text, re.S)
    assert password
    env.secrets["USR-CLK-8821"] = password.group(2)
    r = login(env, username="USR-CLK-8821", password=password.group(1))
    assert r.json() == {"next": "mfa"}  # already enrolled: straight to the code
    r = env.client.post("/auth/mfa", json={"code": env.code("USR-CLK-8821")}, headers=CSRF)
    assert r.json()["role"] == "CLERK"
    again = io.StringIO()
    assert cli.seed_demo(env.sf, AUTH_KEY, again) == []
    assert "exists" in again.getvalue()
    assert [e.event_type for e in env.events()].count("auth.user_created") == 5


def test_cli_create_user_reads_the_password_from_the_prompt(monkeypatch: pytest.MonkeyPatch, env: Env) -> None:
    from app.auth import cli

    answers = iter([PASSWORD, PASSWORD])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt="": next(answers))
    monkeypatch.setattr(cli, "load_settings", lambda: None)
    monkeypatch.setattr(cli, "get_engine", lambda _s: None)
    monkeypatch.setattr(cli, "make_session_factory", lambda _e: env.sf)
    assert cli.main(["create-user", "USR-IO-5120", "Insp. S. Iyer", "io"]) == 0
    assert env.user("USR-IO-5120").role == "IO"
    assert cli.main(["unlock", "USR-IO-5120"]) == 0
    assert cli.main(["unlock", "USR-NOBODY-1"]) == 1
    answers = iter(["one-password-here", "another-password"])
    assert cli.main(["create-user", "USR-IO-5121", "X", "IO"]) == 2


# Password change and admin actions (ASVS V6.2.2, V6.2.3, V6.4, V7.4.3, V7.4.5)

NEW_PASSWORD = "dddd-eeee-ffff-2222"  # test-only, low entropy


def test_password_change_needs_the_current_password_and_ends_other_sessions(env: Env) -> None:
    add_user(env)
    enrol(env)
    phone = env.new_client()
    env.clock.advance(seconds=30)
    full_login(env, phone)
    r = env.client.post("/auth/password", json={"current_password": "wrong-password-99", "new_password": NEW_PASSWORD},
                        headers=CSRF)
    assert r.status_code == 401 and r.json()["error"] == "password_wrong"
    r = env.client.post("/auth/password", json={"current_password": PASSWORD, "new_password": "unbelievable"}, headers=CSRF)
    assert r.status_code == 422 and "too common" in r.json()["message"]
    r = env.client.post("/auth/password", json={"current_password": PASSWORD, "new_password": PASSWORD}, headers=CSRF)
    assert r.status_code == 422
    r = env.client.post("/auth/password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}, headers=CSRF)
    assert r.json() == {"other_sessions_ended": 1, "signed_in": False}
    assert env.client.get("/auth/me").status_code == 200 and phone.get("/auth/me").status_code == 401
    env.client.post("/auth/logout", headers=CSRF)
    assert login(env).status_code == 401
    assert login(env, password=NEW_PASSWORD).status_code == 200
    kinds = [e.event_type for e in env.events()]
    assert "auth.password_change_failed" in kinds and "auth.password_changed" in kinds
    assert NEW_PASSWORD not in json.dumps([e.details for e in env.events()])


def test_password_change_needs_a_full_session(env: Env) -> None:
    add_user(env)
    login(env)  # password step only
    r = env.client.post("/auth/password", json={"current_password": PASSWORD, "new_password": NEW_PASSWORD}, headers=CSRF)
    assert r.status_code == 401


def test_admin_reset_clears_the_second_factor_and_ends_sessions(env: Env) -> None:
    add_user(env)
    codes = enrol(env)
    temp = service.admin_reset(env.sf, "USR-IO-4491", by=ADMIN, now=env.clock())
    assert env.client.get("/auth/me").status_code == 401
    assert login(env).status_code == 401  # the old password is gone
    other = env.new_client()
    assert login(env, other, password=temp).json() == {"next": "enrol"}  # set up the app again
    assert other.post("/auth/mfa", json={"code": codes[0]}, headers=CSRF).status_code == 401  # old codes are dead
    assert "auth.user_reset" in [e.event_type for e in env.events()]


def test_admin_disable_enable_and_end_sessions(env: Env) -> None:
    add_user(env)
    enrol(env)
    assert service.set_disabled(env.sf, "USR-IO-4491", True, by=ADMIN, now=env.clock()) == 1
    assert env.client.get("/auth/me").status_code == 401
    assert login(env).status_code == 401
    service.set_disabled(env.sf, "USR-IO-4491", False, by=ADMIN, now=env.clock())
    env.clock.advance(seconds=30)
    assert full_login(env).status_code == 200
    assert service.end_sessions(env.sf, None, by=ADMIN, now=env.clock()) == 1
    assert env.client.get("/auth/me").status_code == 401
    with pytest.raises(ValueError):
        service.end_sessions(env.sf, "USR-NOBODY-1", by=ADMIN, now=env.clock())


def test_cli_runs_in_a_fresh_interpreter_with_every_model_registered() -> None:
    """The CLI runs alone in the container: it must register every table itself, or writing a custody
    event fails on the documents foreign key (found on the real stack)."""
    import subprocess
    import sys

    code = ("import app.auth.cli\nfrom app.db import Base\n"
            "assert {'document_versions', 'documents', 'cases', 'users'} <= set(Base.metadata.tables)\n")
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


def test_a_user_renews_their_own_backup_codes_with_an_app_code(env: Env) -> None:
    """Review finding 7: after migration 0008 retired old codes, users renew their own."""
    add_user(env)
    old = enrol(env)
    r = env.client.post("/auth/backup-codes", json={"code": old[1]}, headers=CSRF)
    assert r.status_code == 401  # a backup code is not enough here
    env.clock.advance(seconds=30)
    r = env.client.post("/auth/backup-codes", json={"code": env.code("USR-IO-4491")}, headers=CSRF)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    new = r.json()["backup_codes"]
    assert len(new) == 10 and not set(new) & set(old)
    env.client.post("/auth/logout", headers=CSRF)
    login(env)
    assert env.client.post("/auth/mfa", json={"code": old[0]}, headers=CSRF).status_code == 401
    assert env.client.post("/auth/mfa", json={"code": new[0]}, headers=CSRF).status_code == 200
    assert env.new_client().post("/auth/backup-codes", json={"code": "123456"}, headers=CSRF).status_code == 401


# Review finding 2 and ASVS V6.4.1: after a reset the temporary password must be changed, and expires

def test_after_a_reset_the_only_step_is_changing_the_temporary_password(env: Env) -> None:
    add_user(env)
    enrol(env)
    temp = service.admin_reset(env.sf, "USR-IO-4491", by=ADMIN, now=env.clock())
    c = env.new_client()
    assert login(env, c, password=temp).json() == {"next": "enrol"}
    start = c.post("/auth/enrol/start", headers=CSRF).json()
    env.secrets["USR-IO-4491"] = start["secret"]
    env.clock.advance(seconds=30)
    done = c.post("/auth/enrol/confirm", json={"code": env.code("USR-IO-4491")}, headers=CSRF)
    assert done.status_code == 200 and done.json()["user"]["must_change_password"] is True
    assert c.get("/auth/me").status_code == 401  # the session opens nothing yet
    assert c.get("/cases").status_code == 401
    r = c.post("/auth/password", json={"current_password": temp, "new_password": NEW_PASSWORD}, headers=CSRF)
    assert r.status_code == 200 and r.json()["signed_in"] is True
    me = c.get("/auth/me").json()
    assert me["must_change_password"] is False
    assert c.get("/cases").status_code == 200
    assert env.events("auth.password_changed")[-1].details["after_reset"] is True


def test_a_temporary_password_expires_after_a_day(env: Env) -> None:
    add_user(env)
    temp = service.admin_reset(env.sf, "USR-IO-4491", by=ADMIN, now=env.clock())
    env.clock.advance(hours=25)
    r = login(env, password=temp)
    assert r.status_code == 401 and r.json()["error"] == "temporary_password_expired"


# Review finding 3: enrolment cannot replace a finished setup, and the lock applies to it

def test_a_second_enrol_session_cannot_replace_a_finished_setup(env: Env) -> None:
    add_user(env)
    other = env.new_client()
    assert login(env).json() == {"next": "enrol"}
    assert login(env, other).json() == {"next": "enrol"}  # same password, second person
    enrol_codes_first = env.client.post("/auth/enrol/start", headers=CSRF).json()["secret"]
    env.secrets["USR-IO-4491"] = enrol_codes_first
    assert env.client.post("/auth/enrol/confirm", json={"code": env.code("USR-IO-4491")}, headers=CSRF).status_code == 200
    r = other.post("/auth/enrol/start", headers=CSRF)
    assert r.status_code == 409 and r.json()["error"] == "already_enrolled"
    assert other.post("/auth/enrol/confirm", json={"code": "123456"}, headers=CSRF).status_code == 409
    with env.sf() as s:
        from app.auth import mfa as mfa_mod

        stored = s.scalars(select(User)).one().totp_secret_enc
        assert mfa_mod.open_secret(stored, AUTH_KEY) == enrol_codes_first


def test_enrol_confirm_respects_the_lock(env: Env) -> None:
    add_user(env)
    login(env)
    secret = env.client.post("/auth/enrol/start", headers=CSRF).json()["secret"]
    for _ in range(5):
        r = env.client.post("/auth/enrol/confirm", json={"code": "000000"}, headers=CSRF)
    assert r.status_code == 429
    good = pyotp.TOTP(secret).at(env.clock())
    assert env.client.post("/auth/enrol/confirm", json={"code": good}, headers=CSRF).status_code == 401
    assert not env.user("USR-IO-4491").mfa_enrolled


def test_backup_codes_are_stored_with_argon2id(env: Env) -> None:
    from app.auth.models import BackupCode

    add_user(env)
    codes = enrol(env)
    with env.sf() as s:
        stored = [b.code_hash for b in s.scalars(select(BackupCode))]
    assert len(stored) == 10 and all(h.startswith("$argon2id$v=19$m=19456,t=2,p=1$") for h in stored)
    assert not any(c.replace("-", "") in "".join(stored) for c in codes)
