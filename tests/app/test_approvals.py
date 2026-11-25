"""Phase 17 two-person rule: request, a second approver, carry out once, expiry (D141)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.access import approvals
from app.auth.models import AuthSession, User
from app.custody.models import CustodyEvent
from app.evidence.storage import InMemoryObjectStore
from app.main import create_app

from .conftest import settings_kwargs, sqlite_sessions

ADMIN = ("adm.one", "ADMIN")
ADMIN2 = ("adm.two", "ADMIN")
SHO = ("sho.patel", "SUPERVISOR")
IO = ("io.rao", "IO")
CLERK = ("clerk.mehta", "CLERK")
START = datetime(2026, 11, 13, 9, 0, tzinfo=timezone.utc)


@dataclass
class Env:
    client: TestClient
    sf: Any
    clock: Any

    def h(self, who: tuple[str, str]) -> dict[str, str]:
        return {"X-Pramaan-User": who[0], "X-Pramaan-Role": who[1]}

    def post(self, path: str, who: tuple[str, str], body: dict[str, Any] | None = None) -> Any:
        return self.client.post(path, json=body if body is not None else {}, headers=self.h(who))

    def events(self, prefix: str = "") -> list[CustodyEvent]:
        with self.sf() as s:
            return [e for e in s.scalars(select(CustodyEvent).order_by(CustodyEvent.id)) if e.event_type.startswith(prefix)]

    def role_of(self, user: str) -> str:
        with self.sf() as s:
            return s.scalars(select(User.role).where(User.username == user)).one()


class Clock:
    def __init__(self) -> None:
        self.t = START

    def __call__(self) -> datetime:
        return self.t


@pytest.fixture
def env() -> Env:
    from app.config import Settings

    sf, clock = sqlite_sessions(), Clock()
    app = create_app(Settings(**settings_kwargs(dev_identity=True, auth_secret_key="test-only-auth-key-" + "x" * 32)),
                     checks={}, session_factory=sf, object_store=InMemoryObjectStore(), enqueue_ocr=lambda _: None,
                     enqueue_verify=lambda _: None, clock=clock)
    e = Env(TestClient(app, raise_server_exceptions=False), sf, clock)
    with sf() as s, s.begin():
        for name, role in (ADMIN, ADMIN2, SHO, IO, CLERK):
            s.add(User(username=name, display_name=name, role=role, password_hash="not-a-hash"))
    return e


def ask(env: Env, who: tuple[str, str] = ADMIN, action: str = "role.grant", target: str = CLERK[0],
        params: dict[str, str] | None = None, **extra: Any) -> Any:
    body = {"action": action, "target": target, "reason": "Acting SHO while the SHO is on leave",
            "params": params if params is not None else ({"role": "SUPERVISOR"} if action == "role.grant" else {}),
            **extra}
    return env.post("/approvals", who, body)


# ---- the full flow ----------------------------------------------------------------------

def test_role_grant_needs_a_second_person_then_runs_once(env: Env) -> None:
    r = ask(env)
    assert r.status_code == 201, r.text
    req = r.json()
    assert (req["status"], req["requested_by"], req["params"]) == ("pending", "adm.one", {"role": "SUPERVISOR"})
    assert env.role_of("clerk.mehta") == "CLERK"
    # not before approval
    assert env.post(f"/approvals/{req['id']}/execute", ADMIN).json()["error"] == "not_approved"
    r = env.post(f"/approvals/{req['id']}/approve", SHO, {"note": "Checked the order"})
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["decided_by"] == "sho.patel"
    assert env.role_of("clerk.mehta") == "CLERK"  # approval alone changes nothing
    r = env.post(f"/approvals/{req['id']}/execute", ADMIN)
    assert r.status_code == 200, r.text
    assert r.json()["result"] == {"user_id": "clerk.mehta", "role": "SUPERVISOR", "previous_role": "CLERK"}
    assert r.json()["request"]["status"] == "done"
    assert env.role_of("clerk.mehta") == "SUPERVISOR"
    again = env.post(f"/approvals/{req['id']}/execute", ADMIN)
    assert again.status_code == 409  # single use (ASVS V2.3.4)
    kinds = [e.event_type for e in env.events("approval.") + env.events("auth.role_changed")]
    assert kinds == ["approval.requested", "approval.approved", "approval.executed", "auth.role_changed"]
    changed = env.events("auth.role_changed")[0]
    assert changed.details["approval"] == req["id"] and changed.details["approved_by"] == "sho.patel"


def test_nobody_approves_their_own_request(env: Env) -> None:
    rid = ask(env).json()["id"]
    r = env.post(f"/approvals/{rid}/approve", ADMIN)
    assert r.status_code == 403 and r.json()["error"] == "own_request"
    assert env.events("access.denied")[0].details["code"] == "own_request"


def test_nobody_decides_a_request_about_their_own_account(env: Env) -> None:
    rid = ask(env, ADMIN2, target=SHO[0], params={"role": "ADMIN"}).json()["id"]
    r = env.post(f"/approvals/{rid}/approve", SHO)
    assert r.status_code == 403 and r.json()["error"] == "about_yourself"
    assert env.post(f"/approvals/{rid}/approve", ADMIN).status_code == 200  # another Admin may


def test_nobody_asks_for_their_own_account(env: Env) -> None:
    r = ask(env, ADMIN, target=ADMIN[0], params={"role": "SUPERVISOR"})
    assert r.status_code == 403 and r.json()["error"] == "not_on_yourself"


@pytest.mark.parametrize("who", [IO, SHO, CLERK])
def test_only_an_admin_asks_for_account_actions(env: Env, who: tuple[str, str]) -> None:
    assert ask(env, who).status_code == 403


@pytest.mark.parametrize("who", [IO, CLERK])
def test_only_a_supervisor_or_admin_approves_account_actions(env: Env, who: tuple[str, str]) -> None:
    rid = ask(env).json()["id"]
    assert env.post(f"/approvals/{rid}/approve", who).status_code == 403
    assert env.post(f"/approvals/{rid}/reject", who).status_code == 403


def test_only_the_person_who_asked_carries_it_out(env: Env) -> None:
    rid = ask(env).json()["id"]
    env.post(f"/approvals/{rid}/approve", SHO)
    for who in (SHO, ADMIN2):
        r = env.post(f"/approvals/{rid}/execute", who)
        assert r.status_code == 403 and r.json()["error"] == "not_your_request"
    assert env.role_of("clerk.mehta") == "CLERK"


def test_a_rejected_request_cannot_run(env: Env) -> None:
    rid = ask(env).json()["id"]
    r = env.post(f"/approvals/{rid}/reject", SHO, {"note": "No order on file"})
    assert r.json()["status"] == "rejected"
    assert env.post(f"/approvals/{rid}/execute", ADMIN).status_code == 409
    assert env.post(f"/approvals/{rid}/approve", ADMIN2).status_code == 409  # decided once
    assert env.events("approval.rejected")[0].reason == "No order on file"


def test_requests_expire(env: Env) -> None:
    rid = ask(env).json()["id"]
    env.clock.t += timedelta(hours=25)
    r = env.post(f"/approvals/{rid}/approve", SHO)
    assert r.status_code == 409 and "expired" in r.json()["message"]
    rid2 = ask(env).json()["id"]  # an expired request does not block a new one
    env.post(f"/approvals/{rid2}/approve", SHO)
    env.clock.t += timedelta(hours=25)
    assert env.post(f"/approvals/{rid2}/execute", ADMIN).status_code == 409
    assert env.role_of("clerk.mehta") == "CLERK"


def test_one_open_request_per_action_and_target(env: Env) -> None:
    assert ask(env).status_code == 201
    r = ask(env, ADMIN2)
    assert r.status_code == 409 and r.json()["error"] == "already_requested"


def test_the_person_who_asked_can_cancel(env: Env) -> None:
    rid = ask(env).json()["id"]
    assert env.post(f"/approvals/{rid}/cancel", SHO).status_code == 403
    assert env.post(f"/approvals/{rid}/cancel", ADMIN).json()["status"] == "cancelled"
    assert env.post(f"/approvals/{rid}/approve", SHO).status_code == 409


def test_a_reason_is_required(env: Env) -> None:
    r = env.post("/approvals", ADMIN, {"action": "role.grant", "target": CLERK[0], "reason": "ok",
                                       "params": {"role": "SUPERVISOR"}})
    assert r.status_code == 422


def test_role_grant_is_only_for_privileged_roles(env: Env) -> None:
    assert ask(env, params={"role": "IO"}).status_code == 422  # one Admin does that alone
    assert ask(env, target=SHO[0], params={"role": "SUPERVISOR"}).json()["error"] == "already_has_role"
    assert ask(env, target="nobody.here").status_code == 404


# ---- account reset (Phase 16 deferral, ASVS V6.4.3 and V6.4.4) ----------------------------

def test_account_reset_splits_the_password_between_the_two_people(env: Env) -> None:
    """Review finding 2 (D143): neither the Admin who asked nor the approver can sign in as the user."""
    from app.access.models import ApprovalRequest
    from app.auth import passwords

    with env.sf() as s, s.begin():
        uid = s.scalars(select(User.id).where(User.username == IO[0])).one()
        s.add(AuthSession(token_hash="b" * 64, user_id=uid, stage="full", expires_at=START + timedelta(hours=1)))
    rid = ask(env, action="account.reset", target=IO[0]).json()["id"]
    a = env.post(f"/approvals/{rid}/approve", SHO)
    assert a.status_code == 200 and a.headers["cache-control"] == "no-store"
    approver_half = a.json()["your_half"]
    with env.sf() as s:
        sealed = s.get(ApprovalRequest, __import__("uuid").UUID(rid)).sealed_secret
        assert sealed and approver_half not in sealed  # stored sealed, not in clear
    assert "your_half" not in env.client.get(f"/approvals/{rid}", headers=env.h(ADMIN)).json()
    r = env.post(f"/approvals/{rid}/execute", ADMIN)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    own_half = r.json()["result"]["your_half"]
    assert "temporary_password" not in r.json()["result"]
    with env.sf() as s:
        u = s.scalars(select(User).where(User.username == IO[0])).one()
        assert not u.mfa_enrolled and u.totp_secret_enc is None  # the app is set up again: MFA is not bypassed
        assert u.must_change_password and u.temp_password_expires_at == START + timedelta(hours=24)
        assert s.scalars(select(AuthSession)).one().revoked_at is not None
        assert s.get(ApprovalRequest, __import__("uuid").UUID(rid)).sealed_secret is None  # cleared once used
    assert passwords.verify(u.password_hash, f"{own_half}-{approver_half}")
    for alone in (own_half, approver_half):
        assert not passwords.verify(u.password_hash, alone)
    reset = env.events("auth.user_reset")[0]
    assert reset.details["approval"] == rid and reset.details["approved_by"] == "sho.patel" and reset.details["split"]
    dump = json.dumps([[e.details, e.reason] for e in env.events()])
    assert own_half not in dump and approver_half not in dump


def test_a_rejected_or_cancelled_reset_keeps_no_half(env: Env) -> None:
    from app.access.models import ApprovalRequest

    rid = ask(env, action="account.reset", target=IO[0]).json()["id"]
    r = env.post(f"/approvals/{rid}/reject", SHO)
    assert "your_half" not in r.json()
    rid2 = ask(env, action="account.reset", target=CLERK[0]).json()["id"]
    env.post(f"/approvals/{rid2}/approve", SHO)
    env.post(f"/approvals/{rid2}/cancel", ADMIN)
    with env.sf() as s:
        assert [x.sealed_secret for x in s.scalars(select(ApprovalRequest))] == [None, None]


def test_a_cancel_cannot_overwrite_a_request_that_was_carried_out(env: Env) -> None:
    """Review finding 5: cancel is a conditional update like approve and execute."""
    rid = ask(env).json()["id"]
    env.post(f"/approvals/{rid}/approve", SHO)
    assert env.post(f"/approvals/{rid}/execute", ADMIN).status_code == 200
    assert env.post(f"/approvals/{rid}/cancel", ADMIN).status_code == 409
    assert env.client.get(f"/approvals/{rid}", headers=env.h(ADMIN)).json()["status"] == "done"


def test_an_old_request_is_still_found_among_many(env: Env) -> None:
    """Review finding 6: one request is looked up directly, not in the newest 500."""
    from app.access.models import ApprovalRequest

    rid = ask(env).json()["id"]
    with env.sf() as s, s.begin():
        for i in range(501):
            s.add(ApprovalRequest(action="role.grant", target=f"filler.{i}", params={"role": "ADMIN"}, reason="filler rows",
                                  requested_by="adm.two", requested_role="ADMIN", status="rejected",
                                  created_at=START + timedelta(minutes=i + 1), expires_at=START + timedelta(days=1)))
    r = env.client.get(f"/approvals/{rid}", headers=env.h(ADMIN))
    assert r.status_code == 200 and r.json()["id"] == rid


# ---- actions built in later phases -------------------------------------------------------

@pytest.mark.parametrize("action, phase", [("key.rotate", "18"), ("legal_hold.release", "21"),
                                           ("document.archive", "21")])
def test_later_actions_are_refused_until_built(env: Env, action: str, phase: str) -> None:
    who = ADMIN if action == "key.rotate" else IO
    r = ask(env, who, action=action, target="x")
    assert r.status_code == 409 and r.json()["error"] == "not_available_yet" and f"Phase {phase}" in r.json()["message"]


def test_case_actions_need_a_supervisor_of_the_same_case(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    """The case rule is in place before Phase 21 plugs in its executors; a stand-in executor tests it."""
    from dataclasses import replace

    ran: list[str] = []
    rule = replace(approvals.RULES["legal_hold.release"],
                   executor=lambda s, req, actor, now, key: ran.append(req.target) or {"released": req.target})
    monkeypatch.setitem(approvals.RULES, "legal_hold.release", rule)
    other_sho = ("sho.other", "SUPERVISOR")
    with env.sf() as s, s.begin():
        s.add(User(username=other_sho[0], display_name="x", role="SUPERVISOR", password_hash="not-a-hash"))
    case_id = env.post("/cases", IO, {"title": "Theft at Hill Road"}).json()["id"]
    assert env.post(f"/cases/{case_id}/members", IO, {"user_id": SHO[0], "role": "SUPERVISOR"}).status_code == 201
    r = ask(env, IO, action="legal_hold.release", target="doc-1", case_id=case_id)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert env.post(f"/approvals/{rid}/approve", other_sho).status_code == 403  # not in this case
    assert env.post(f"/approvals/{rid}/approve", ADMIN).status_code == 403  # Admins are never case members
    assert env.post(f"/approvals/{rid}/approve", SHO).status_code == 200
    assert env.post(f"/approvals/{rid}/execute", IO).json()["result"] == {"released": "doc-1"}
    assert ran == ["doc-1"]
    stranger = ask(env, ("io.stranger", "IO"), action="legal_hold.release", target="doc-2", case_id=case_id)
    assert stranger.status_code == 403  # asking also needs membership


# ---- who sees which requests -------------------------------------------------------------

def test_lists_show_your_requests_and_those_you_may_decide(env: Env) -> None:
    rid = ask(env).json()["id"]
    mine = env.client.get("/approvals", headers=env.h(ADMIN)).json()
    assert [(x["id"], x["you_asked"], x["you_may_decide"]) for x in mine] == [(rid, True, False)]
    theirs = env.client.get("/approvals", params={"status": "pending"}, headers=env.h(SHO)).json()
    assert [(x["id"], x["you_may_decide"]) for x in theirs] == [(rid, True)]
    assert env.client.get("/approvals", headers=env.h(IO)).json() == []
    assert env.client.get(f"/approvals/{rid}", headers=env.h(IO)).status_code == 403
    assert env.client.get(f"/approvals/{rid}", headers=env.h(SHO)).status_code == 200


# ---- the admin tool cannot skip the second person ---------------------------------------

def test_cli_makes_only_unprivileged_accounts_and_the_first_admin(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.auth import cli

    sf = sqlite_sessions()
    monkeypatch.setattr(cli.getpass, "getpass", lambda _p="": "aaaa-bbbb-cccc-1111")
    monkeypatch.setattr(cli, "load_settings", lambda: None)
    monkeypatch.setattr(cli, "get_engine", lambda _s: None)
    monkeypatch.setattr(cli, "make_session_factory", lambda _e: sf)
    assert cli.main(["create-user", "sho.new", "SHO New", "SUPERVISOR"]) == 2
    assert cli.main(["create-user", "adm.first", "First Admin", "ADMIN"]) == 0  # none yet: allowed once
    assert cli.main(["create-user", "adm.second", "Second Admin", "ADMIN"]) == 2
    assert cli.main(["create-user", "clerk.new", "Clerk New", "CLERK"]) == 0
    with pytest.raises(SystemExit):
        cli.main(["reset-user", "clerk.new"])  # gone: resets go through /approvals
    with sf() as s:
        assert sorted(s.scalars(select(User.username))) == ["adm.first", "clerk.new"]


def test_only_the_approval_executor_resets_an_account() -> None:
    """No route, CLI command or other module calls the reset: it runs only from an approved request."""
    from pathlib import Path

    app_dir = Path(__file__).resolve().parents[2] / "app"
    callers = sorted(str(f.relative_to(app_dir)).replace("\\", "/") for f in app_dir.rglob("*.py")
                     if "reset_in_session(" in f.read_text(encoding="utf-8")
                     or "admin_reset(" in f.read_text(encoding="utf-8"))
    assert callers == ["access/approvals.py", "auth/service.py"]  # the executor, and the definitions
    assert approvals.RULES["account.reset"].executor is not None
