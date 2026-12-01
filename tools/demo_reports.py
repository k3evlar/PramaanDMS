"""Phase 26 on the running stack: signed forensic reports and a Section 63 draft, checked three ways.

    python tools/demo_reports.py [--base https://127.0.0.1:8443] [--out analysis/phase26]

Needs the stack up (`docker compose up -d --wait`), the demo accounts (`python -m app.auth.cli seed-demo`) and the dataset
folder `dataset_v3/base_docs`. It makes a new demo case (the demo IO uploads a dataset FIR; the demo Supervisor, Court
Clerk and Auditor are added), waits for the reading, then sends two copies for checking: one with a pen edit on a critical
field (expected Tampered) and one re-drawn without a change (expected Equivalent), each as one image per page. It changes and deletes nothing that
exists. It prints what each step answered and saves the PDFs, the manifests and the results under `--out`.

1. The IO makes the forensic report of the Tampered check; the Court Clerk makes the one of the Equivalent check.
2. The IO makes the Section 63 draft of the stored version.
3. Each report is checked on the server (GET /reports/{id}/verify) and offline (tools/verify_report.py).
4. One byte of a downloaded PDF is changed: the offline check fails.
5. An Auditor and an Admin are refused, and so is a Court Clerk for the Section 63 draft; the Auditor reads the refusals in
   the custody log.
"""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import demo_lib as lib  # noqa: E402
from tools.demo_qr_copy import PEN_FIELDS, n_pages, pen_edit, render  # noqa: E402

ADMIN = "USR-ADM-0001"


def png(img: Any) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "PNG")
    return buf.getvalue()


def wait_verdict(c: Any, vid: str) -> dict[str, Any]:
    for _ in range(300):  # up to 15 minutes: the first check after a start loads the models
        v = lib.get(c, f"/api/verifications/{vid}")
        if v["status"] in ("done", "failed"):
            return v
        time.sleep(3)
    raise SystemExit("the check did not finish in 15 minutes")


def offline(pdf: Path, report_json: Path, keys: Path) -> tuple[int, str]:
    r = subprocess.run([sys.executable, str(lib.ROOT / "tools" / "verify_report.py"), "--pdf", str(pdf), "--report",
                        str(report_json), "--public-keys", str(keys)], capture_output=True, text=True, check=False)
    return r.returncode, (r.stdout.strip().splitlines() or [""])[-1] if r.returncode == 0 else r.stdout.strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=lib.BASE)
    ap.add_argument("--out", default=str(lib.ROOT / "analysis" / "phase26"))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    # nginx allows 10 sign-in requests a minute from one address (burst 8): space the five sign-ins
    clients = []
    for who in (lib.USERS["IO"], lib.USERS["SUPERVISOR"], lib.USERS["CLERK"], lib.USERS["AUDITOR"], ADMIN):
        clients.append(lib.signed_in(who, a.base))
        time.sleep(13)
    io_, sho, clerk, aud, adm = clients
    results: dict[str, Any] = {}

    source = sorted((lib.ROOT / "dataset_v3" / "base_docs").glob("FIR-*.pdf"))[11]
    case_id, doc_id, job_id = lib.make_demo_case(io_, "Demo reports (Phase 26)", source.read_bytes(), source.name,
                                                 {lib.USERS["SUPERVISOR"]: "SUPERVISOR", lib.USERS["CLERK"]: "CLERK",
                                                  lib.USERS["AUDITOR"]: "AUDITOR"})
    print(f"document: new demo case, {source.name} uploaded and read (document {doc_id})")

    # the two copies: a pen edit of one critical field, and the same page re-drawn without a change
    fields = lib.get(io_, f"/api/ocr-jobs/{job_id}/fields")["fields"]
    field = next(f for name in PEN_FIELDS for f in fields if f["field"] == name)
    page_no, *box = field["boxes"][0]
    page_w = next(p["width"] for p in lib.get(io_, f"/api/ocr-jobs/{job_id}/result")["pages"] if p["page"] == page_no)
    pdf = source.read_bytes()
    imgs = [render(pdf, i) for i in range(n_pages(pdf))]  # one image per page, in page order
    edited = list(imgs)
    edited[page_no - 1] = pen_edit(imgs[page_no - 1], [v * imgs[page_no - 1].shape[1] / page_w for v in box], "0999/2031")
    tam = lib.post(io_, f"/api/documents/{doc_id}/versions/1/verify", data={"redacted": "false"},
                   files=[("files", (f"edited{i}.png", png(x), "image/png")) for i, x in enumerate(edited)])["verification_id"]
    equ = lib.post(clerk, f"/api/documents/{doc_id}/versions/1/verify", data={"redacted": "false"},
                   files=[("files", (f"redrawn{i}.png", png(x), "image/png")) for i, x in enumerate(imgs)])["verification_id"]
    t, e = wait_verdict(io_, tam), wait_verdict(clerk, equ)
    print(f"checks: edited copy -> {t['verdict']['verdict']} ({t['verdict']['severity']}); re-drawn copy -> {e['verdict']['verdict']}")
    results["verdicts"] = {"edited": t["verdict"]["verdict"], "redrawn": e["verdict"]["verdict"]}

    # 1 and 2: make the reports
    rt = lib.post(io_, f"/api/verifications/{tam}/report")
    re_ = lib.post(clerk, f"/api/verifications/{equ}/report")
    r63 = lib.post(io_, f"/api/documents/{doc_id}/versions/1/section-63-draft")
    again = io_.post(f"/api/verifications/{tam}/report")
    print(f"1. forensic report of the {t['verdict']['verdict']} check {rt['report_id']} (IO); of the {e['verdict']['verdict']} check "
          f"{re_['report_id']} (Court Clerk)")
    print(f"2. Section 63 draft {r63['report_id']} (IO). Asking again for the same report answers {again.status_code} "
          f"with the same ID: {again.json()['report_id'] == rt['report_id']}")

    keys = lib.get(io_, "/api/seal/public-keys")
    keys_file = out / "public-keys.json"
    keys_file.write_text(json.dumps(keys, indent=1), encoding="utf-8")
    table = []
    for label, who, rep in (("forensic, Tampered", io_, rt), ("forensic, Equivalent", clerk, re_), ("section 63 draft", io_, r63)):
        rid = rep["report_id"]
        data = who.get(f"/api/reports/{rid}/download")
        assert data.status_code == 200 and data.content.startswith(b"%PDF")
        pdf_file, json_file = out / f"{rid}.pdf", out / f"{rid}.json"
        pdf_file.write_bytes(data.content)
        json_file.write_text(json.dumps(lib.get(who, f"/api/reports/{rid}"), indent=1), encoding="utf-8")
        server = lib.get(who, f"/api/reports/{rid}/verify")
        code, line = offline(pdf_file, json_file, keys_file)
        table.append({"report": rid, "what": label, "bytes": len(data.content), "server_ok": server["ok"],
                      "offline_ok": code == 0})
        print(f"3. {rid} ({label}, {len(data.content)} bytes): server check ok={server['ok']} "
              f"(pdf hash {server['pdf_hash_ok']}, signature {server['signature_ok']}); offline tool exit {code}: {line}")
    results["reports"] = table

    # 4: one changed byte
    rid = rt["report_id"]
    bad = bytearray((out / f"{rid}.pdf").read_bytes())
    bad[len(bad) // 2] ^= 0x01
    (out / f"{rid}.changed.pdf").write_bytes(bytes(bad))
    code, line = offline(out / f"{rid}.changed.pdf", out / f"{rid}.json", keys_file)
    print(f"4. one byte of {rid} changed: offline tool exit {code}: {line}")
    results["changed_byte"] = {"exit": code, "message": line}

    # 5: who is refused
    refused = []
    for label, c, path in (("Auditor, forensic report", aud, f"/api/verifications/{tam}/report"),
                           ("Admin, forensic report", adm, f"/api/verifications/{tam}/report"),
                           ("Auditor, Section 63 draft", aud, f"/api/documents/{doc_id}/versions/1/section-63-draft"),
                           ("Admin, Section 63 draft", adm, f"/api/documents/{doc_id}/versions/1/section-63-draft"),
                           ("Court Clerk, Section 63 draft", clerk, f"/api/documents/{doc_id}/versions/1/section-63-draft"),
                           ("Court Clerk, reads the draft", clerk, None)):
        r = c.get(f"/api/reports/{r63['report_id']}/download") if path is None else c.post(path)
        refused.append({"who": label, "status": r.status_code, "error": r.json().get("error")})
        print(f"5. {label} -> {r.status_code} {r.json().get('error')}")
    results["refused"] = refused
    denied = lib.get(aud, f"/api/custody/events?event_type=access.denied&document_id={doc_id}&limit=50")["events"]
    denied += lib.get(aud, f"/api/custody/events?event_type=access.denied&actor={ADMIN}&limit=50")["events"]
    results["access_denied_events_seen_by_auditor"] = len({e["id"] for e in denied})
    print(f"   the Auditor reads {results['access_denied_events_seen_by_auditor']} access.denied events about these refusals in the custody log")
    generated = lib.get(aud, f"/api/custody/events?event_type=report.&document_id={doc_id}&limit=50")["events"]
    results["report_events"] = sorted({e["event_type"] for e in generated})
    print(f"   custody events of the reports: {results['report_events']}")
    (out / "stack_run.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    ok = all(x["server_ok"] and x["offline_ok"] for x in table) and results["changed_byte"]["exit"] == 1
    ok = ok and all(r["status"] == 403 for r in refused)
    print("RESULT:", "all checks as expected" if ok else "SOMETHING DID NOT MATCH, read the lines above")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
