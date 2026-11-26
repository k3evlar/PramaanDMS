"""Phase 22 hardening: client address, virus scan and quarantine, upload safety, safe errors, log scrubbing,
sessions, common passwords.

The EICAR test string is NEVER written to a file here: `eicar()` builds it in memory from pieces, so a
virus scanner on the developer's computer has nothing to find in this source file.
"""

from __future__ import annotations

import io
import json
import logging
import socket
import struct
import threading
import zlib
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.auth import passwords
from app.deps import resolve_client_ip
from app.evidence.filetypes import Limits, RejectedFile, decoded_size, inspect
from app.evidence.models import Document
from app.evidence.scan import ClamdScanner, ScannerUnavailable, parse_reply

from . import samples
from .conftest import Api
from .test_auth import CSRF, PASSWORD, add_user, enrol, full_login, make_env
from .test_intake_api import IO, new_case, upload

BACKSLASH = bytes([92])


def eicar() -> bytes:
    """The standard antivirus test string, built from pieces at run time (never stored in a file)."""
    return b"X5O!P%@AP[4" + BACKSLASH + b"PZX54(P^)7CC)7}" + b"$EICAR-STANDARD-ANTIVIRUS-" + b"TEST-FILE!" + b"$H+H*"


def infected_pdf() -> bytes:
    """A valid one-page PDF with the test string after its end marker: it passes the type checks."""
    return samples.pdf(1) + b"\n%" + eicar() + b"\n"


class FakeScanner:
    """Flags any file that holds the EICAR marker, like clamd would."""

    def scan(self, fp: Any) -> str | None:
        fp.seek(0)
        data = fp.read()
        fp.seek(0)
        return "Eicar-Test-Signature" if b"EICAR-STANDARD-ANTIVIRUS" in data else None


class DownScanner:
    def scan(self, fp: Any) -> str | None:
        raise ScannerUnavailable("ConnectionRefusedError")


# ---- real client address (ASVS V15.3.4, V4.1.3) -------------------------------------------------

TRUSTED = "127.0.0.0/8,172.16.0.0/12"


def test_forwarded_address_is_believed_only_from_a_trusted_proxy() -> None:
    assert resolve_client_ip("172.18.0.5", "203.0.113.9", "203.0.113.9", TRUSTED) == "203.0.113.9"
    # a direct caller cannot choose its address
    assert resolve_client_ip("198.51.100.7", "203.0.113.9", "203.0.113.9", TRUSTED) == "198.51.100.7"
    assert resolve_client_ip("testclient", "203.0.113.9", None, TRUSTED) == "testclient"
    assert resolve_client_ip(None, "203.0.113.9", None, TRUSTED) is None


def test_forwarded_chain_is_read_from_the_right_and_junk_is_ignored() -> None:
    # a value the client added on the left is not used; the last untrusted hop wins
    assert resolve_client_ip("172.18.0.5", "10.9.9.9, 203.0.113.9", None, "172.16.0.0/12") == "203.0.113.9"
    assert resolve_client_ip("172.18.0.5", "not-an-ip", None, TRUSTED) == "172.18.0.5"
    assert resolve_client_ip("172.18.0.5", None, "203.0.113.4", TRUSTED) == "203.0.113.4"
    # a client on a private network behind the proxy is still the client
    assert resolve_client_ip("172.18.0.5", "172.18.0.1", None, TRUSTED) == "172.18.0.1"


def test_custody_events_record_the_real_client_not_the_proxy(make_api) -> None:  # type: ignore[no-untyped-def]
    api: Api = make_api()
    c = TestClient(api.client.app, client=("172.18.0.5", 40000), raise_server_exceptions=False)
    h = {**api.as_user(*IO), "X-Forwarded-For": "203.0.113.9", "X-Real-IP": "203.0.113.9"}
    assert c.post("/cases", json={"title": "Case"}, headers=h).status_code == 201
    assert {e.client_ip for e in api.events("case.created")} == {"203.0.113.9"}
    direct = TestClient(api.client.app, client=("198.51.100.7", 40000), raise_server_exceptions=False)
    assert direct.post("/cases", json={"title": "Case 2"}, headers={**h}).status_code == 201
    assert {e.client_ip for e in api.events("case.created")} == {"203.0.113.9", "198.51.100.7"}


# ---- the clamd client ----------------------------------------------------------------------------

def fake_clamd(reply: bytes) -> tuple[int, list[bytes], threading.Thread]:
    """A one-shot clamd stand-in on a local port: reads a whole INSTREAM, answers `reply`."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    seen: list[bytes] = []

    def run() -> None:
        conn, _ = srv.accept()
        with conn, srv:
            buf = b""
            while not buf.endswith(b"\0\0\0\0"):
                part = conn.recv(65536)
                if not part:
                    break
                buf += part
            seen.append(buf)
            conn.sendall(reply)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return srv.getsockname()[1], seen, t


def test_clamd_client_streams_in_chunks_and_reads_the_answer() -> None:
    data = b"A" * 150_000
    port, seen, t = fake_clamd(b"stream: OK\0")
    assert ClamdScanner("127.0.0.1", port, 5).scan(io.BytesIO(data)) is None
    t.join(5)
    buf = seen[0]
    assert buf.startswith(b"zINSTREAM\0") and buf.endswith(struct.pack(">I", 0))
    body, off, got = buf[len(b"zINSTREAM\0"):], 0, 0
    while True:
        (n,) = struct.unpack(">I", body[off:off + 4])
        off += 4
        if n == 0:
            break
        got += n
        off += n
    assert got == len(data)


def test_clamd_client_names_the_signature_and_fails_on_errors() -> None:
    port, _, t = fake_clamd(b"stream: Eicar-Test-Signature FOUND\0")
    assert ClamdScanner("127.0.0.1", port, 5).scan(io.BytesIO(b"x")) == "Eicar-Test-Signature"
    t.join(5)
    with pytest.raises(ScannerUnavailable):
        parse_reply(b"INSTREAM size limit exceeded. ERROR\0")
    with pytest.raises(ScannerUnavailable):
        parse_reply(b"")
    free = socket.socket()
    free.bind(("127.0.0.1", 0))
    port = free.getsockname()[1]
    free.close()
    with pytest.raises(ScannerUnavailable):
        ClamdScanner("127.0.0.1", port, 1).scan(io.BytesIO(b"x"))  # nothing listens: fail closed upstream


def test_eicar_is_built_in_memory_and_is_the_standard_length() -> None:
    assert len(eicar()) == 68  # the standard test file is 68 bytes


# ---- quarantine through the API ------------------------------------------------------------------

def test_infected_upload_is_refused_quarantined_and_logged(make_api) -> None:  # type: ignore[no-untyped-def]
    api: Api = make_api(scanner=FakeScanner())
    case = new_case(api)
    r = upload(api, case, infected_pdf())
    assert r.status_code == 422 and r.json()["error"] == "virus_found"
    assert "Eicar-Test-Signature" in r.json()["message"] and "Traceback" not in r.text
    with api.sf() as s:
        assert s.scalar(select(func.count()).select_from(Document)) == 0
    assert api.store.keys() == []  # nothing in the evidence store
    q = api.client.app.state.quarantine.store
    assert len(q.keys()) == 1 and q.keys()[0].startswith("quarantine/")
    (ev,) = api.events("upload.quarantined")
    assert ev.details["signature"] == "Eicar-Test-Signature" and len(ev.details["sha256"]) == 64
    assert ev.details["source"] == "upload" and ev.case_id is not None
    assert "EICAR" not in json.dumps(ev.details)  # the event holds no content
    assert upload(api, case, samples.pdf(1)).status_code == 201  # a clean file still goes in
    assert len(api.events("document.uploaded")) == 1


def test_infected_verify_copy_is_refused_too(make_api) -> None:  # type: ignore[no-untyped-def]
    api: Api = make_api(scanner=FakeScanner())
    case = new_case(api)
    doc = upload(api, case, samples.pdf(1)).json()["document_id"]
    r = api.client.post(f"/documents/{doc}/versions/1/verify", headers=api.as_user(*IO),
                        files=[("files", ("copy.pdf", infected_pdf(), "application/pdf"))])
    assert r.status_code == 422 and r.json()["error"] == "virus_found"
    (ev,) = api.events("upload.quarantined")
    assert ev.details["source"] == "verify"


def test_scanner_down_fails_closed_unless_relaxed(make_api) -> None:  # type: ignore[no-untyped-def]
    api: Api = make_api(scanner=DownScanner(), clamav_required=True)
    case = new_case(api)
    r = upload(api, case, samples.pdf(1))
    assert r.status_code == 503 and r.json()["error"] == "scanner_unavailable"
    assert api.store.keys() == []
    relaxed: Api = make_api(scanner=DownScanner(), clamav_required=False)
    assert upload(relaxed, new_case(relaxed), samples.pdf(1)).status_code == 201


def test_default_settings_require_the_scanner() -> None:
    from app.config import Settings

    from .conftest import settings_kwargs

    kw = settings_kwargs()
    kw.pop("clamav_required")
    assert Settings(**kw).clamav_required is True


# ---- upload safety -------------------------------------------------------------------------------

LIMITS = Limits(max_bytes=2 * 1024 * 1024, max_pages=3, max_pixels=1_000_000)


def pdf_with_stream(payload: bytes, page_size: tuple[int, int] = (595, 842)) -> bytes:
    """A small PDF whose one page has a Flate content stream holding `payload` (compressed)."""
    comp = zlib.compress(payload, 9)
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Contents 4 0 R >>" % page_size,
            b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(comp) + comp + b"\nendstream"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return out


def test_a_small_pdf_that_expands_past_the_limit_is_refused() -> None:
    bomb = pdf_with_stream(b"0" * 6_000_000)
    assert len(bomb) < 20_000  # a few KB on disk
    tight = Limits(LIMITS.max_bytes, 3, 1_000_000, max_decoded=1_000_000)
    with pytest.raises(RejectedFile) as e:
        inspect(io.BytesIO(bomb), len(bomb), "bomb.pdf", tight)
    assert e.value.code == "decompressed_too_large" and e.value.status == 422
    ok = pdf_with_stream(b"0" * 5_000)
    assert inspect(io.BytesIO(ok), len(ok), "ok.pdf", tight).page_count == 1


def test_decoded_size_stops_counting_at_the_cap() -> None:
    bomb = pdf_with_stream(b"0" * 50_000_000)
    n = decoded_size(bomb, 2_000_000)
    assert 2_000_000 < n < 5_000_000  # stopped early, did not inflate all 50 MB


def test_default_limit_is_200_mb() -> None:
    assert Limits(1, 1, 1).max_decoded == 200 * 1024 * 1024


def test_a_huge_page_is_refused_by_the_pixel_limit() -> None:
    big = pdf_with_stream(b"0", page_size=(20000, 20000))  # 83,000 pixels square at 300 dpi
    with pytest.raises(RejectedFile) as e:
        inspect(io.BytesIO(big), len(big), "big.pdf", Limits(LIMITS.max_bytes, 3, 1_000_000))
    assert e.value.code == "image_too_large"


@pytest.mark.parametrize("name,data", [
    ("a.pdf", b"%PDF-1.7\n" + bytes(range(256)) * 20),
    ("a.pdf", samples.pdf(1)[:200]),
    ("a.pdf", samples.pdf(2)[: len(samples.pdf(2)) // 2]),
    ("a.png", samples.png()[:60]),
    ("a.png", samples.png()[:-12] + b"garbage1234"),
    ("a.jpg", samples.jpeg()[:80]),
    ("a.tif", samples.tiff()[:50]),
    ("a.pdf", b"%PDF-"),
])
def test_malformed_and_truncated_files_are_refused_with_a_code_not_a_crash(make_api, name: str, data: bytes) -> None:  # type: ignore[no-untyped-def]
    api: Api = make_api()
    case = new_case(api)
    r = upload(api, case, data, name=name)
    assert r.status_code in (415, 422), r.text
    body = r.json()
    assert body["error"] in {"malformed", "unsupported_type", "extension_mismatch", "image_too_large"}
    assert "Traceback" not in r.text and "Error" not in body.get("message", "")
    assert api.store.keys() == []
    assert api.events("upload.rejected")


# ---- safe errors (ASVS V16.5.1) ------------------------------------------------------------------

def test_a_crash_returns_no_traceback_or_class_name(make_api) -> None:  # type: ignore[no-untyped-def]
    api: Api = make_api()

    @api.client.app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret-detail-4242 at /srv/app/private.py")

    r = api.client.get("/boom")
    assert r.status_code == 500 and r.json()["error"] == "internal_error"
    for needle in ("Traceback", "RuntimeError", "secret-detail-4242", "private.py", 'File "'):
        assert needle not in r.text, needle


def test_validation_and_missing_routes_do_not_echo_input(make_api) -> None:  # type: ignore[no-untyped-def]
    api: Api = make_api()
    r = api.client.post("/cases", json={"title": 12345678, "extra": "echo-me-99"}, headers=api.as_user(*IO))
    assert r.status_code == 422 and "echo-me-99" not in r.text and "ValidationError" not in r.text
    for path in ("/nope", "/cases/not-a-uuid/documents"):
        r = api.client.get(path, headers=api.as_user(*IO))
        assert "Traceback" not in r.text and "pydantic" not in r.text.lower()


# ---- log scrubbing (ASVS V16.2.5) ----------------------------------------------------------------

def test_logs_never_hold_passwords_codes_tokens_or_document_text(caplog: pytest.LogCaptureFixture) -> None:
    from app.logs import JsonFormatter

    env = make_env()
    add_user(env)
    caplog.set_level(logging.DEBUG)
    backup = enrol(env)
    env.client.post("/auth/logout", headers=CSRF)
    wrong = "wrong-password-77"
    env.client.post("/auth/login", json={"username": "USR-IO-4491", "password": wrong}, headers=CSRF)
    env.clock.advance(seconds=30)
    code = env.code("USR-IO-4491")
    assert full_login(env).status_code == 200
    token = env.client.cookies.get("pramaan_session")
    assert token
    secrets_seen = [PASSWORD, wrong, code, token, backup[0], backup[0].replace("-", ""), env.secrets["USR-IO-4491"]]

    marker = b"WITNESS-NARRATIVE-MARKER-9f2c"
    pdf = samples.pdf(1) + b"\n%" + marker + b"\n"
    case = env.client.post("/cases", json={"title": "Log test"}, headers=CSRF).json()["id"]
    up = env.client.post(f"/cases/{case}/documents", headers=CSRF, data={"doc_type": "FIR", "title": "Log test"},
                         files={"file": ("fir.pdf", pdf, "application/pdf")})
    assert up.status_code == 201, up.text
    doc = up.json()["document_id"]
    copy = samples.pdf(1) + b"\n%" + marker + b"\n%changed\n"
    r = env.client.post(f"/documents/{doc}/versions/1/verify", headers=CSRF,
                        files=[("files", ("copy.pdf", copy, "application/pdf"))])
    assert r.status_code in (201, 202, 409), r.text

    fmt = JsonFormatter()
    lines = [fmt.format(rec) for rec in caplog.records]
    assert any('"msg": "request"' in line for line in lines)  # the request log is there
    dump = "\n".join(lines)
    for needle in [*secrets_seen, marker.decode()]:
        assert needle not in dump, needle[:4] + "..."


def test_sensitive_names_are_redacted_in_log_fields() -> None:
    from app.logs import REDACTED, scrub

    out = scrub({"totp": "123456", "backup_code": "abcd-efgh", "cookie": "x", "session_id": "s",
                 "csrf": "c", "authorization": "Bearer z", "code": "malformed", "sha256": "ab"})
    assert [k for k, v in out.items() if v == REDACTED] == ["totp", "backup_code", "cookie", "session_id", "csrf",
                                                            "authorization"]
    assert out["code"] == "malformed"  # a bare "code" is an error code, not a secret


# ---- sessions (ASVS V7.5.2) and Clear-Site-Data (V14.3.1) ----------------------------------------

def test_a_user_lists_own_sessions_and_ends_another_with_the_password() -> None:
    env = make_env()
    add_user(env)
    add_user(env, "USR-CLK-8821", "CLERK")
    enrol(env)
    enrol(env, env.new_client(), "USR-CLK-8821")
    laptop, phone = env.client, env.new_client()
    env.clock.advance(seconds=30)
    assert full_login(env, phone).status_code == 200
    r = laptop.get("/auth/sessions")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    rows = r.json()
    assert len(rows) == 2 and [x["current"] for x in rows].count(True) == 1
    assert set(rows[0]) == {"id", "created_at", "last_seen_at", "client_ip", "current"}
    other = next(x["id"] for x in rows if not x["current"])
    mine = next(x["id"] for x in rows if x["current"])

    wrong = laptop.post(f"/auth/sessions/{other}/end", json={"current_password": "wrong-password-77"}, headers=CSRF)
    assert wrong.status_code == 401 and wrong.json()["error"] == "password_wrong"
    assert phone.get("/auth/me").status_code == 200  # still signed in
    assert laptop.post(f"/auth/sessions/{mine}/end", json={"current_password": PASSWORD},
                       headers=CSRF).json()["error"] == "current_session"
    ok = laptop.post(f"/auth/sessions/{other}/end", json={"current_password": PASSWORD}, headers=CSRF)
    assert ok.status_code == 200 and ok.json() == {"ended": True}
    assert phone.get("/auth/me").status_code == 401 and laptop.get("/auth/me").status_code == 200
    assert len(laptop.get("/auth/sessions").json()) == 1
    assert [e.event_type for e in env.events()][-1] == "auth.session_ended"
    # another user's session id is not found, and a signed-out caller gets 401
    clerk = env.new_client()
    env.clock.advance(seconds=30)
    full_login(env, clerk, "USR-CLK-8821")
    clerk_session = next(x["id"] for x in clerk.get("/auth/sessions").json() if x["current"])
    r = laptop.post(f"/auth/sessions/{clerk_session}/end", json={"current_password": PASSWORD}, headers=CSRF)
    assert r.status_code == 404
    assert env.new_client().get("/auth/sessions").status_code == 401


def test_wrong_passwords_when_ending_a_session_count_toward_the_lock() -> None:
    env = make_env()
    add_user(env)
    enrol(env)
    sid = env.client.get("/auth/sessions").json()[0]["id"]
    codes = [env.client.post(f"/auth/sessions/{sid}/end", json={"current_password": "nope-nope-nope-1"}, headers=CSRF)
             .status_code for _ in range(5)]
    assert codes[:4] == [401] * 4 and codes[4] == 429


def test_logout_clears_browser_cache_and_storage() -> None:
    env = make_env()
    add_user(env)
    enrol(env)
    r = env.client.post("/auth/logout", headers=CSRF)
    assert r.headers["clear-site-data"] == '"cache", "storage"'
    env.clock.advance(seconds=30)
    full_login(env)
    assert env.client.post("/auth/logout-all", headers=CSRF).headers["clear-site-data"] == '"cache", "storage"'


# ---- common passwords (ASVS V6.2.4) --------------------------------------------------------------

def test_the_common_password_lists_hold_3000_entries_that_meet_the_length_rule() -> None:
    entries = passwords.common_passwords()
    long_ones = [w for w in entries if len(w) >= passwords.MIN_LENGTH]
    assert len(long_ones) >= 3000
    sample = sorted(long_ones)[0]
    assert "This password is too common. Choose another." in passwords.problems(sample)
    assert "This password is too common. Choose another." in passwords.problems(sample.upper())
    assert passwords.problems("correct horse staple 9371 battery") == []
