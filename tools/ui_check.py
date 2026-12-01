"""Phase 26: open every live screen as each demo role in headless Chrome, at 1280 px and at 390 px.

    python tools/ui_check.py [--base https://127.0.0.1:8443] [--out analysis/phase26] [--chrome PATH]

Needs the stack up, the demo accounts, and a case made by `python tools/demo_reports.py` (it looks for the newest case
titled "Demo reports (Phase 26)"). It signs each demo account in through the API (password and code), gives that session
cookie to a headless Chrome (tools/ui_check.mjs, Node 22 or newer), and opens each page the role can reach, over HTTPS
with the CSP the site really sends. It reports sideways scroll, CSP violations, script errors and any "Demo" notice, and
saves screenshots. The 390 px run is an emulated phone, not a real one. Exit 0 only when no page had a problem.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import demo_lib as lib  # noqa: E402

CHROME = ("C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
ADMIN = "USR-ADM-0001"
PLACEHOLDER = {"id": "placeholder", "name": "Signing in", "badgeId": "-", "role": "IO", "roleTitle": "Investigating Officer",
               "station": "-", "department": "-"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=lib.BASE)
    ap.add_argument("--out", default=str(lib.ROOT / "analysis" / "phase26"))
    ap.add_argument("--chrome", default=next((c for c in CHROME if Path(c).is_file()), ""))
    a = ap.parse_args(argv)
    if not a.chrome or not shutil.which("node"):
        raise SystemExit("needs Chrome (or Edge) and Node 22 or newer")
    clients: dict[str, object] = {}
    for name, user in (("IO", lib.USERS["IO"]), ("SUPERVISOR", lib.USERS["SUPERVISOR"]), ("CLERK", lib.USERS["CLERK"]),
                       ("AUDITOR", lib.USERS["AUDITOR"]), ("ADMIN", ADMIN)):
        clients[name] = lib.signed_in(user, a.base)
        time.sleep(13)  # nginx: 10 sign-in requests a minute from one address
    io = clients["IO"]
    cases = [c for c in lib.get(io, "/api/cases") if c["title"] == "Demo reports (Phase 26)"]
    if not cases:
        raise SystemExit('no case titled "Demo reports (Phase 26)": run python tools/demo_reports.py first')
    case = sorted(cases, key=lambda c: c["created_at"])[-1]["id"]
    doc = lib.get(io, f"/api/cases/{case}/documents")[0]["id"]
    ver = lib.get(io, f"/api/documents/{doc}/verifications")[0]["verification_id"]

    common = [{"path": "/dashboard", "shot": "dashboard"}, {"path": "/settings", "shot": "settings"}]
    pages = {
        "IO": common + [{"path": "/cases"}, {"path": f"/cases/{case}"}, {"path": "/upload"}, {"path": "/verify"},
                        {"path": f"/documents/{doc}", "shot": "document"}, {"path": f"/verify/{ver}", "shot": "result"},
                        {"path": "/reports", "shot": "reports"}, {"path": "/investigation-tools", "shot": "tools"},
                        {"path": "/approvals", "shot": "approvals"}],
        "SUPERVISOR": common + [{"path": "/approvals", "shot": "approvals"}, {"path": "/reports"}, {"path": "/cases"},
                                 {"path": f"/documents/{doc}"}],
        "CLERK": common + [{"path": "/verify"}, {"path": f"/documents/{doc}"}, {"path": f"/verify/{ver}"},
                            {"path": "/reports", "shot": "reports"}],
        "AUDITOR": common + [{"path": "/audit", "shot": "audit"}, {"path": "/cases"}],
        "ADMIN": common + [{"path": "/admin", "shot": "admin"}, {"path": "/approvals", "shot": "approvals"}],
    }
    roles = []
    for name, pgs in pages.items():
        cookie = next(c.value for c in clients[name].cookies.jar if c.name.endswith("pramaan_session"))  # type: ignore[attr-defined]
        roles.append({"name": name, "cookie": cookie, "pages": pgs})
    plan = {"base": a.base, "cookie_name": "__Host-pramaan_session", "placeholder_user": PLACEHOLDER, "roles": roles}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    plan_file = out / ".plan.json"  # holds session cookies: deleted below, and git-ignored by name
    plan_file.write_text(json.dumps(plan), encoding="utf-8")
    try:
        return subprocess.run(["node", str(lib.ROOT / "tools" / "ui_check.mjs"), str(plan_file), str(out), a.chrome], check=False).returncode
    finally:
        plan_file.unlink(missing_ok=True)
        shutil.rmtree(out / ".chrome-profile", ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
