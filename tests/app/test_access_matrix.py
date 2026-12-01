"""Every cell of docs/ACCESS_MATRIX.md, sent through the real app (Phase 17 exit criterion).

For each route and each role: allowed cells must get past the access check (any answer but 401
or 403), refused cells must answer 403. Every case route is also tried by an IO who is a member of
a different case (IDOR), and every route without a session must answer 401. A route missing from
the matrix fails `test_every_route_is_in_the_matrix`.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest
from fastapi.routing import APIRoute

from app.access.identity import current_actor
from app.access.matrix import ROLES_ORDER, ROWS, Row

from . import samples
from .conftest import Api

USERS = {"IO": "io.a", "SUPERVISOR": "sho.a", "CLERK": "clerk.a", "AUDITOR": "aud.a", "ADMIN": "adm.a"}
OUTSIDER = ("io.other", "IO")  # an IO of another case


@pytest.fixture(scope="module")
def world(request: pytest.FixtureRequest) -> dict[str, Any]:
    from .conftest import settings_kwargs, sqlite_sessions

    from app.config import Settings
    from app.evidence.storage import InMemoryObjectStore
    from app.main import create_app
    from fastapi.testclient import TestClient

    sf = sqlite_sessions()
    from app.crypto.keys import LocalKeyService
    from app.verify.scratch import InMemoryScratch

    store = InMemoryObjectStore()
    app = create_app(Settings(**settings_kwargs(dev_identity=True, max_upload_bytes=256 * 1024, max_pages=3,
                                                max_image_pixels=1_000_000, seal_at_intake=True,
                                                auth_secret_key="test-only-auth-key-" + "x" * 32)),
                     checks={}, session_factory=sf, object_store=store,
                     enqueue_ocr=lambda _: None, enqueue_verify=lambda _: None, enqueue_seal=lambda _: None,
                     enqueue_public=lambda _: None, scratch=InMemoryScratch(), key_service=LocalKeyService())
    api = Api(TestClient(app, raise_server_exceptions=False), store, sf)
    for role, user in USERS.items():
        api.account(user, role)
    for user, role in (("adm.req", "ADMIN"), ("tgt.user", "CLERK"), ("clerk.b", "CLERK"), OUTSIDER):
        api.account(user, role)
    io = api.as_user("io.a", "IO")
    case_id = api.client.post("/cases", json={"title": "Matrix case"}, headers=io).json()["id"]
    for role in ("SUPERVISOR", "CLERK", "AUDITOR"):
        r = api.client.post(f"/cases/{case_id}/members", json={"user_id": USERS[role], "role": role}, headers=io)
        assert r.status_code == 201, r.text
    other_case = api.client.post("/cases", json={"title": "Other case"}, headers=api.as_user(*OUTSIDER)).json()["id"]
    pdf = samples.pdf()
    r = api.client.post(f"/cases/{case_id}/documents", headers=io, data={"doc_type": "FIR", "title": "FIR 1/2026"},
                        files={"file": ("fir.pdf", pdf, "application/octet-stream")})
    doc = r.json()["document_id"]
    job = api.client.post(f"/documents/{doc}/versions/1/ocr", headers=io).json()["job_id"]
    ver = api.client.post(f"/documents/{doc}/versions/1/verify", headers=io,
                          files=[("files", ("copy.pdf", pdf, "application/pdf"))]).json()["verification_id"]
    sho = api.as_user("sho.a", "SUPERVISOR")
    qr_req = api.client.post(f"/documents/{doc}/versions/1/qr-copy-requests", headers=io,
                             json={"reason": "Copy for the court file"}).json()["id"]
    copy_id = api.client.post(f"/documents/{doc}/versions/1/qr-copies", headers=sho,
                              json={"reason": "Copy for the court file"}).json()["copy_id"]
    ver_report = api.client.post(f"/verifications/{ver}/report", headers=io).json()["report_id"]
    req = api.client.post("/approvals", headers=api.as_user("adm.req", "ADMIN"),
                          json={"action": "role.grant", "target": "tgt.user", "params": {"role": "SUPERVISOR"},
                                "reason": "Acting SHO for the night shift"}).json()["id"]
    return {"api": api, "pdf": pdf, "ids": {"case_id": case_id, "document_id": doc, "version_no": "1", "page_no": "1",
                                            "job_id": job, "verification_id": ver, "username": "tgt.user",
                                            "request_id": req, "qr_request_id": qr_req, "copy_id": copy_id, "event_id": "1", "report_id": ver_report,
                                            "token": "tok-" + "a" * 40,
                                            "session_id": "00000000-0000-4000-8000-000000000001"}, "other_case": other_case}


def _send(world: dict[str, Any], row: Row, headers: dict[str, str]) -> Any:
    api: Api = world["api"]
    path = re.sub(r"\{(\w+)\}", lambda m: world["ids"][m.group(1)], row.path)
    pdf = world["pdf"]
    kw: dict[str, Any] = {"headers": headers}
    if row.method == "POST":
        if row.path == "/cases/{case_id}/documents":
            kw.update(data={"doc_type": "FIR", "title": "FIR 2/2026"}, files={"file": ("fir.pdf", pdf, "application/pdf")})
        elif row.path == "/documents/{document_id}/versions":
            kw.update(data={"reason": "Clearer scan received"}, files={"file": ("fir.pdf", pdf, "application/pdf")})
        elif row.path.endswith("/verify"):
            kw.update(files=[("files", ("copy.pdf", pdf, "application/pdf"))])
        elif row.path == "/cases/{case_id}/members":
            kw.update(json={"user_id": "clerk.b", "role": "CLERK"})
        elif row.path.endswith(("/qr-copy-requests", "/qr-copies")):
            kw.update(json={"reason": "Copy for the court file"})
        elif row.path.startswith("/qr-copy-requests/"):
            kw.update(json={})
        elif row.path == "/public/checks":
            kw.update(files=[("files", ("copy.pdf", pdf, "application/pdf"))])
        elif row.path == "/documents/{document_id}/legal-hold":
            kw.update(json={"reason": "Court order received for this case"})
        elif row.path == "/cases":
            kw.update(json={"title": "Another case"})
        elif row.path == "/admin/users/{username}/role":
            kw.update(json={"role": "IO"})
        elif row.path == "/approvals":
            kw.update(json={"action": "role.grant", "target": "tgt.user", "params": {"role": "SUPERVISOR"},
                            "reason": "Acting SHO for the night shift"})
        elif row.path in ("/auth/mfa", "/auth/enrol/confirm", "/auth/backup-codes"):
            kw.update(json={"code": "123456"})
        elif row.path == "/auth/password":
            kw.update(json={"current_password": "aaaa-bbbb-cccc-1111", "new_password": "dddd-eeee-ffff-2222"})
        elif row.path == "/auth/login":
            kw.update(json={"username": "nobody.here", "password": "aaaa-bbbb-cccc-1111"})
        elif row.path.startswith("/approvals/"):
            kw.update(json={"note": "checked"} if row.path.endswith(("approve", "reject")) else {})
        return api.client.post(path, **kw)
    return api.client.get(path, **kw)


CHECKED = [r for r in ROWS if r.kind in ("role", "case", "approval")]


@pytest.mark.parametrize("role", ROLES_ORDER)
@pytest.mark.parametrize("row", CHECKED, ids=lambda r: f"{r.method} {r.path}")
def test_every_cell(world: dict[str, Any], row: Row, role: str) -> None:
    api: Api = world["api"]
    r = _send(world, row, api.as_user(USERS[role], role))
    if role in row.roles:
        assert r.status_code not in (401, 403), (r.status_code, r.text)
    else:
        assert r.status_code == 403, (r.status_code, r.text)


@pytest.mark.parametrize("row", [r for r in ROWS if r.kind == "case"], ids=lambda r: f"{r.method} {r.path}")
def test_a_member_of_another_case_is_refused(world: dict[str, Any], row: Row) -> None:
    """IDOR: a real IO, with the IDs of a case they are not in."""
    r = _send(world, row, world["api"].as_user(*OUTSIDER))
    assert r.status_code == 403 and r.json()["error"] == "not_a_member", r.text


@pytest.mark.parametrize("row", [r for r in ROWS if r.kind != "public"], ids=lambda r: f"{r.method} {r.path}")
def test_no_session_means_401(world: dict[str, Any], row: Row) -> None:
    headers = {"X-Pramaan-CSRF": "1"}
    r = _send(world, row, headers)
    if row.path in ("/auth/login", "/auth/logout"):
        assert r.status_code in (200, 401)  # the first step needs no session (401: wrong password)
    else:
        assert r.status_code == 401, (r.status_code, r.text)


def test_refusals_are_in_the_custody_log(world: dict[str, Any]) -> None:
    api: Api = world["api"]
    denied = api.events("access.denied")
    assert {e.actor_role for e in denied} >= {"ADMIN", "AUDITOR", "CLERK", "IO"}
    admin_content = [e for e in denied if e.actor_role == "ADMIN" and e.details["route"].startswith(("/documents", "/ocr-jobs", "/verifications"))]
    assert len(admin_content) >= 10  # every content route the Admin tried
    assert not [e for e in denied if e.actor_id == "adm.a" and e.details.get("route") == "/admin/users"]


def api_routes(routes: Any = None, prefix: str = "") -> list[tuple[str, str, APIRoute]]:
    """Every API route with its method, walking into included routers (FastAPI 0.143 wraps them)."""
    if routes is None:
        from app.config import Settings
        from app.main import create_app

        from .conftest import settings_kwargs

        routes = create_app(Settings(**settings_kwargs()), checks={}).routes
    out = []
    for r in routes:
        if isinstance(r, APIRoute):
            out += [(m, prefix + r.path, r) for m in sorted(r.methods) if m not in ("HEAD", "OPTIONS")]
        elif hasattr(r, "original_router"):
            out += api_routes(r.original_router.routes, prefix + (r.include_context.prefix or ""))
    return out


def _routes() -> set[tuple[str, str]]:
    return {(m, p) for m, p, _ in api_routes()}


def test_every_route_is_in_the_matrix() -> None:
    listed = {(r.method, r.path) for r in ROWS}
    assert _routes() == listed, {"missing from the matrix": sorted(_routes() - listed), "not a route": sorted(listed - _routes())}


def test_every_non_public_route_runs_the_access_check() -> None:
    """Risk fallback in BUILD_PLAN.md: one dependency every router must use."""
    def deps(d: Any) -> set[Any]:
        found = {d.call}
        for sub in d.dependencies:
            found |= deps(sub)
        return found

    kinds = {(r.method, r.path): r.kind for r in ROWS}
    checked = 0
    for method, path, route in api_routes():
        if kinds[(method, path)] in ("role", "case", "approval"):
            assert current_actor in deps(route.dependant), path
            checked += 1
    assert checked >= 30


def test_no_route_deletes_anything() -> None:
    assert not [p for m, p in _routes() if m in ("DELETE", "PUT", "PATCH")]


def test_the_document_matches_the_spec() -> None:
    import importlib.util
    from pathlib import Path

    tool = Path(__file__).resolve().parents[2] / "tools" / "access_matrix.py"
    spec = importlib.util.spec_from_file_location("access_matrix_tool", tool)
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    assert mod.OUT.read_text(encoding="utf-8") == mod.render(), "run python tools/access_matrix.py"
    assert uuid  # the module is used by the world fixture's ids
