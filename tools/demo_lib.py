"""Helpers for the demo scripts that talk to the running stack (Phase 23 and 24).

They sign in as the demo accounts with a password and a TOTP code. The account file is read here and never
printed; no password, secret or code is written to the console. The stack uses a self-signed certificate. The scripts accept that one
certificate explicitly (docker/secrets/tls/tls.crt is the trusted root for the call) instead of turning checking off.
"""

from __future__ import annotations

import re
import ssl
import sys
import time
from pathlib import Path
from typing import Any

import httpx
import pyotp

ROOT = Path(__file__).resolve().parents[1]
ACCOUNTS = ROOT / "data" / "demo_accounts.txt"
CERT = ROOT / "docker" / "secrets" / "tls" / "tls.crt"  # the stack's self-signed certificate, trusted explicitly
BASE = "https://127.0.0.1:8443"
USERS = {"IO": "USR-IO-4491", "SUPERVISOR": "USR-SHO-1002", "CLERK": "USR-CLK-8821", "AUDITOR": "USR-AUD-3004"}

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _credentials(user: str) -> tuple[str, str]:
    text = ACCOUNTS.read_text(encoding="utf-8")
    m = re.search(rf"{re.escape(user)} \(.*?\n  password:\s+(\S+)\n  TOTP secret:\s+(\S+)", text, re.S)
    if m is None:
        raise SystemExit(f"{user} is not in {ACCOUNTS.name}")
    return m.group(1), m.group(2)


def plain(base: str = BASE) -> httpx.Client:
    """A client with no session: what a visitor of the public page is."""
    if not CERT.is_file():
        raise SystemExit(f"{CERT} not found: run python tools/setup_env.py first")
    return httpx.Client(base_url=base, verify=ssl.create_default_context(cafile=str(CERT)), timeout=60.0,
                        headers={"X-Pramaan-CSRF": "1"})


def signed_in(user: str, base: str = BASE) -> httpx.Client:
    """A client signed in as a demo account (password, then the current 6-digit code)."""
    password, secret = _credentials(user)
    c = plain(base)
    r = c.post("/api/auth/login", json={"username": user, "password": password})
    if r.status_code != 200:
        raise SystemExit(f"sign-in of {user} failed at the password step ({r.status_code})")
    totp = pyotp.TOTP(secret)
    code = totp.now()
    r = c.post("/api/auth/mfa", json={"code": code})
    if r.status_code == 401:
        # A code is accepted once: this account signed in a moment ago with the same code. Wait for the next one.
        time.sleep(31 - time.time() % 30)
        r = c.post("/api/auth/mfa", json={"code": totp.now()})
    if r.status_code != 200:
        raise SystemExit(f"sign-in of {user} failed at the code step ({r.status_code})")
    return c


def get(c: httpx.Client, path: str) -> Any:
    r = c.get(path)
    if r.status_code != 200:
        raise SystemExit(f"GET {path} answered {r.status_code}: {r.text[:200]}")
    return r.json()


def post(c: httpx.Client, path: str, **kw: Any) -> Any:
    r = c.post(path, **kw)
    if r.status_code not in (200, 201, 202):
        raise SystemExit(f"POST {path} answered {r.status_code}: {r.text[:300]}")
    return r.json()


def make_demo_case(io: httpx.Client, title: str, pdf: bytes, name: str, members: dict[str, str]) -> tuple[str, str, str]:
    """A new demo case made by the IO: the given members, one FIR uploaded and read. Adds data, changes and deletes
    nothing that exists. Returns (case id, document id, reading job id) once the reading is done."""
    case = post(io, "/api/cases", json={"title": title})
    for user, role in members.items():
        post(io, f"/api/cases/{case['id']}/members", json={"user_id": user, "role": role})
    up = post(io, f"/api/cases/{case['id']}/documents", data={"doc_type": "FIR", "title": title},
              files={"file": (name, pdf, "application/pdf")})
    doc_id = up["document_id"]
    job = post(io, f"/api/documents/{doc_id}/versions/1/ocr")["job_id"]
    for _ in range(120):
        st = get(io, f"/api/ocr-jobs/{job}")["status"]
        if st in ("done", "low_quality_input"):
            return case["id"], doc_id, job
        if st == "failed":
            raise SystemExit("the reading of the demo document failed")
        time.sleep(3)
    raise SystemExit("the reading of the demo document did not finish in 6 minutes")
