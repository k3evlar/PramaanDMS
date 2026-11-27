"""Phase 24 on the running stack: three demo users, two QR-sealed copies, good and bad checks, then the tamper window.

    python tools/demo_tamper_window.py [--base https://127.0.0.1:8443]

Needs the stack up, the demo accounts and `dataset_v3/base_docs`. It makes a NEW demo case and works only inside it (adds
rows through the API as the demo users; edits no row by hand and deletes nothing):

 1. the IO makes the case, adds the Supervisor and the Court Clerk, uploads a FIR and waits for the reading;
 2. the Supervisor issues two QR-sealed copies (A and B); the Clerk downloads A;
 3. the IO checks a clean copy (good, a staff check);
 4. the public page checks copy A as issued (good);
 5. the Clerk opens the document and the IO reads its custody timeline;
 6. the public page checks copy B after a pen edit of a critical field (bad);
 7. it prints the window for the document and for each copy, the people in it and its events, waits for the transparency log
    sequencer, and checks the log proof of every event in the window.
"""

from __future__ import annotations

import argparse
import io as io_
import sys
import time
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `python tools/demo_tamper_window.py` finds `tools` and `app`

from tools import demo_lib as lib  # noqa: E402
from tools.demo_qr_copy import PEN_FIELDS, SCALE, pen_edit, photos, public_check, render  # noqa: E402


def show(title: str, w: dict[str, Any]) -> None:
    print(f"\n{title}")
    if w["status"] != "window":
        print(f"  no window: {w['note']}")
        return
    win = w["window"]
    s = win["start_check"]
    print(f"  from {win['start']}  ({'last good check: ' + s['kind'] + (' ' + s['copy_id'] if s['copy_id'] else '') if s else 'the version was sealed'})")
    e = win["end_check"]
    print(f"  to   {win['end']}  (first bad check: {e['kind']}{' ' + e['copy_id'] if e['copy_id'] else ''})")
    print("  people in the window:", [(u["user_id"], u["role"], u["events"]) for u in w["users"]],
          "| system and public:", [(o["actor_id"], o["events"]) for o in w["other_actors"]])
    print("  members of the case by then:", [m["user_id"] for m in w["members_with_access"]])
    for ev in w["events"]:
        log = ev["log"]
        print(f"    {ev['occurred_at'][11:19]}  {ev['label']:<42} {ev['actor_id']:<14} "
              f"{'log #' + str(log['leaf_index']) + ' in tree ' + str(log['tree_size']) if log['status'] == 'proof_available' else 'not yet in the log'}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=lib.BASE)
    base = ap.parse_args(argv).base

    io, sho, clerk = (lib.signed_in(lib.USERS[r], base) for r in ("IO", "SUPERVISOR", "CLERK"))
    source = sorted((lib.ROOT / "dataset_v3" / "base_docs").glob("FIR-*.pdf"))[11]
    case_id, doc_id, job_id = lib.make_demo_case(io, "Demo tamper window", source.read_bytes(), source.name,
                                                 {lib.USERS["SUPERVISOR"]: "SUPERVISOR", lib.USERS["CLERK"]: "CLERK"})
    print(f"1. new demo case; {source.name} uploaded by the IO and read")

    copies = {}
    for name in ("A", "B"):
        copies[name] = lib.post(sho, f"/api/documents/{doc_id}/versions/1/qr-copies", json={"reason": f"Demo copy {name}"})["copy_id"]
    pdfs = {n: sho.get(f"/api/qr-copies/{c}/download").content for n, c in copies.items()}
    clerk.get(f"/api/qr-copies/{copies['A']}/download")
    print(f"2. Supervisor issued copies A {copies['A']} and B {copies['B']}; the Clerk downloaded A")

    d = pdfium.PdfDocument(source.read_bytes())  # a clean rendering of the original, page by page
    pngs = []
    for i in range(len(d)):
        buf = io_.BytesIO()
        d[i].render(scale=SCALE).to_pil().convert("RGB").save(buf, "PNG")
        pngs.append(buf.getvalue())
    d.close()
    r = io.post(f"/api/documents/{doc_id}/versions/1/verify", data={"redacted": "false"},
                files=[("files", (f"page{i}.png", b, "image/png")) for i, b in enumerate(pngs)])
    vid = r.json()["verification_id"]
    for _ in range(200):
        v = lib.get(io, f"/api/verifications/{vid}")
        if v["status"] in ("done", "failed"):
            break
        time.sleep(3)
    print(f"3. IO checked a clean rendering of the original -> {v['verdict']['verdict'] if v['verdict'] else v['status']}")

    a = public_check(base, [pdfs["A"]], media="application/pdf", name="copy.pdf")
    print(f"4. public check of copy A as issued -> {a.get('outcome')}")

    lib.get(clerk, f"/api/documents/{doc_id}")
    lib.get(io, f"/api/documents/{doc_id}/custody")
    print("5. the Clerk opened the document; the IO read its custody timeline")

    fields = lib.get(sho, f"/api/ocr-jobs/{job_id}/fields")["fields"]
    field = next(f for name in PEN_FIELDS for f in fields if f["field"] == name)
    page_no, *box = field["boxes"][0]
    ocr = lib.get(sho, f"/api/ocr-jobs/{job_id}/result")
    k = render(pdfs["B"], page_no - 1).shape[1] / next(p["width"] for p in ocr["pages"] if p["page"] == page_no)
    edited = pen_edit(render(pdfs["B"], page_no - 1), [v_ * k for v_ in box], "0999/2031")
    b = public_check(base, photos(pdfs["B"], {page_no - 1: edited}))
    print(f"6. public check of copy B after a pen edit of {field['field']} -> {b.get('outcome')}: {b.get('message')}")

    # the sequencer turns events into log leaves every 10 seconds: wait until every event of the window has a proof
    for _ in range(40):
        w = lib.get(clerk, f"/api/documents/{doc_id}/tamper-window")
        if w["status"] == "window" and all(e["log"]["status"] == "proof_available" for e in w["events"]):
            break
        time.sleep(5)
    show("7a. window of the whole document (read by the Clerk)", w)
    show(f"7b. window of copy A {copies['A']}", lib.get(clerk, f"/api/documents/{doc_id}/tamper-window?copy_id={copies['A']}"))
    show(f"7c. window of copy B {copies['B']}", lib.get(clerk, f"/api/documents/{doc_id}/tamper-window?copy_id={copies['B']}"))

    ok = 0
    for ev in w["events"]:
        p = lib.get(clerk, f"/api/documents/{doc_id}/tamper-window/proofs/{ev['id']}")
        ok += bool(p["verified"]["ok"])
    print(f"\n8. log proofs of the {len(w['events'])} events in the document window: {ok} checked out "
          f"(the server's own check: leaf hash, path to the root, signed tree head)")
    return 0 if w["events"] and ok == len(w["events"]) else 1


if __name__ == "__main__":
    sys.exit(main())
