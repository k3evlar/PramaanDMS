"""Phase 17 access control: refused access is logged, case members are real accounts, the Auditor
reads the custody log, the Admin manages accounts and never evidence."""

from __future__ import annotations

import json

import pytest
from sqlalchemy import select

from app.auth.models import AuthSession, User

from . import samples
from .conftest import Api
from .test_intake_api import IO, add, new_case, upload

ADMIN = ("admin.a", "ADMIN")
AUDITOR = ("aud.n", "AUDITOR")
CLERK = ("clerk.k", "CLERK")


@pytest.fixture
def api(make_api) -> Api:  # type: ignore[no-untyped-def]
    a = make_api()
    for u in (IO, ADMIN, AUDITOR, CLERK):
        a.account(*u)
    return a


def case_with_doc(api: Api) -> tuple[str, str]:
    case_id = new_case(api)
    r = upload(api, case_id, samples.pdf())
    assert r.status_code == 201, r.text
    return case_id, r.json()["document_id"]


# ---- refused access is logged (ASVS V16.3.2) ---------------------------------------------

def test_a_refused_read_writes_one_access_denied_event(api: Api) -> None:
    case_id, doc = case_with_doc(api)
    r = api.client.get(f"/documents/{doc}", headers=api.as_user("io.other", "IO"))
    assert r.status_code == 403 and r.json()["error"] == "not_a_member"
    [e] = api.events("access.denied")
    assert (e.actor_id, e.actor_role, str(e.case_id)) == ("io.other", "IO", case_id)
    assert e.details == {"code": "not_a_member", "method": "GET", "route": "/documents/{document_id}",
                         "document_id": doc}
    assert e.client_ip


def test_an_admin_opening_evidence_is_refused_and_logged(api: Api) -> None:
    case_id, doc = case_with_doc(api)
    for path in (f"/documents/{doc}", f"/cases/{case_id}/documents", f"/documents/{doc}/versions/1/pages/1"):
        r = api.client.get(path, headers=api.as_user(*ADMIN))
        assert r.status_code == 403, path
    events = api.events("access.denied")
    assert len(events) == 3 and {e.actor_role for e in events} == {"ADMIN"}


def test_refused_upload_is_logged_once(api: Api) -> None:
    case_id = new_case(api)
    assert upload(api, case_id, samples.pdf(), user=("io.other", "IO")).status_code == 403
    assert len(api.events("upload.rejected")) == 1 and api.events("access.denied") == []


def test_a_role_refusal_in_a_case_is_logged(api: Api) -> None:
    case_id = new_case(api)
    add(api, case_id, *AUDITOR)
    r = api.client.get(f"/cases/{case_id}/documents", headers=api.as_user(*AUDITOR))
    assert r.status_code == 403 and r.json()["error"] == "role_not_allowed"
    assert api.events("access.denied")[0].details["code"] == "role_not_allowed"


# ---- case members are real accounts with their account role (D140) ----------------------

def test_only_an_existing_active_account_can_be_added(api: Api) -> None:
    case_id = new_case(api)

    def add_raw(user: str, role: str) -> dict:  # type: ignore[type-arg]
        r = api.client.post(f"/cases/{case_id}/members", json={"user_id": user, "role": role}, headers=api.as_user(*IO))
        return {"status": r.status_code, "error": r.json().get("error")}

    assert add_raw("nobody.here", "CLERK") == {"status": 422, "error": "no_such_account"}
    assert add_raw("clerk.k", "IO") == {"status": 422, "error": "role_mismatch"}  # a clerk cannot be made IO here
    with api.sf() as s, s.begin():
        s.scalars(select(User).where(User.username == "clerk.k")).one().disabled = True
    assert add_raw("clerk.k", "CLERK") == {"status": 422, "error": "no_such_account"}
    assert add_raw("admin.a", "ADMIN")["status"] == 422  # an Admin is never a case member


# ---- the Auditor reads the custody log --------------------------------------------------

def test_the_auditor_reads_and_filters_the_custody_log(api: Api) -> None:
    case_id, doc = case_with_doc(api)
    h = api.as_user(*AUDITOR)
    r = api.client.get("/custody/events", headers=h)
    assert r.status_code == 200
    kinds = [e["event_type"] for e in r.json()["events"]]
    assert kinds[:2] == ["case.created", "document.uploaded"]
    only = api.client.get("/custody/events", params={"document_id": doc}, headers=h).json()["events"]
    assert {e["event_type"] for e in only} == {"document.uploaded"} and only[0]["details"]["sha256"]
    prefix = api.client.get("/custody/events", params={"event_type": "case."}, headers=h).json()["events"]
    assert [e["event_type"] for e in prefix] == ["case.created"]
    page = api.client.get("/custody/events", params={"limit": 1}, headers=h).json()
    assert len(page["events"]) == 1 and page["more"] is True
    searched = api.events("custody.searched")
    assert len(searched) == 4 and searched[1].details["filters"] == {"document_id": doc}


def test_the_custody_log_holds_no_document_content(api: Api) -> None:
    case_with_doc(api)
    events = api.client.get("/custody/events", headers=api.as_user(*AUDITOR)).json()["events"]
    text = json.dumps(events)
    assert "%PDF" not in text and "FIR 12/2026" not in text  # no file bytes, no document title


@pytest.mark.parametrize("who", [ADMIN, IO, CLERK])
def test_only_the_auditor_reads_the_custody_log(api: Api, who: tuple[str, str]) -> None:
    r = api.client.get("/custody/events", headers=api.as_user(*who))
    assert r.status_code == 403
    assert api.events("access.denied")[-1].details["route"] == "/custody/events"


# ---- the Admin manages accounts ---------------------------------------------------------

def test_admin_lists_accounts_without_password_data(api: Api) -> None:
    r = api.client.get("/admin/users", headers=api.as_user(*ADMIN))
    assert r.status_code == 200
    users = {u["user_id"]: u for u in r.json()}
    assert users["clerk.k"]["role"] == "CLERK"
    assert "password_hash" not in json.dumps(r.json()) and "not-a-hash" not in json.dumps(r.json())
    assert api.events("admin.users_listed")[0].details == {"count": 4}


@pytest.mark.parametrize("who", [IO, AUDITOR, CLERK])
def test_only_an_admin_manages_accounts(api: Api, who: tuple[str, str]) -> None:
    for method, path in (("get", "/admin/users"), ("post", "/admin/users/clerk.k/disable"),
                         ("post", "/admin/users/clerk.k/unlock")):
        assert getattr(api.client, method)(path, headers=api.as_user(*who)).status_code == 403, path
    assert len(api.events("access.denied")) == 3


def test_disabling_an_account_ends_its_sessions(api: Api) -> None:
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    with api.sf() as s, s.begin():
        uid = s.scalars(select(User.id).where(User.username == "clerk.k")).one()
        s.add(AuthSession(token_hash="a" * 64, user_id=uid, stage="full", expires_at=now + timedelta(hours=1)))
    r = api.client.post("/admin/users/clerk.k/disable", headers=api.as_user(*ADMIN))
    assert r.json() == {"sessions_ended": 1}
    with api.sf() as s:
        assert s.scalars(select(AuthSession)).one().revoked_at is not None
    assert api.client.post("/admin/users/clerk.k/enable", headers=api.as_user(*ADMIN)).status_code == 200
    assert api.client.post("/admin/users/admin.a/disable", headers=api.as_user(*ADMIN)).status_code == 403  # not yourself
    assert api.client.post("/admin/users/nobody.x/disable", headers=api.as_user(*ADMIN)).status_code == 404


def test_one_admin_can_set_only_unprivileged_roles(api: Api) -> None:
    h = api.as_user(*ADMIN)
    r = api.client.post("/admin/users/clerk.k/role", json={"role": "auditor"}, headers=h)
    assert r.json() == {"user_id": "clerk.k", "role": "AUDITOR", "previous_role": "CLERK"}
    for role in ("SUPERVISOR", "ADMIN"):
        r = api.client.post("/admin/users/clerk.k/role", json={"role": role}, headers=h)
        assert r.status_code == 422 and r.json()["error"] == "needs_second_approver"
    assert api.events("auth.role_changed")[0].details == {"user": "clerk.k", "from": "CLERK", "to": "AUDITOR",
                                                          "approval": None}
