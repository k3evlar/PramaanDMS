"""Phase 23 on the running stack: issue a QR-sealed copy, edit it, photograph it, check it on the public page.

    python tools/demo_qr_copy.py [--base https://127.0.0.1:8443]

Needs the stack up (`docker compose up -d --wait`), the demo accounts (`python -m app.auth.cli seed-demo`) and a sealed
FIR whose reading is done, in a case where the demo Supervisor and the demo Court Clerk are members. It adds one QR-sealed
copy and a few public checks; it changes nothing else and deletes nothing. It prints what each step answered.

1. The Supervisor issues a QR-sealed copy and downloads the PDF.
2. The copy is drawn to an image, one critical field is overwritten (white-out and a new number, like a pen edit), and a phone-like
   capture (perspective, light, blur, noise, JPEG) is made of every page.
3. The photos go to the public page with no sign-in. Expected: "A critical field was changed."
4. The Court Clerk opens the full change list of that check and reads which field changed.
5. A forged QR (right shape, signed by another key) and a replayed QR (the real QR on another document's page) are sent.
6. An untouched copy, photographed the same way, is sent too (expected: it matches).
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Any

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont

from tools import demo_lib as lib

PHONE = {"version": "1", "seed": 7, "kind": "photo", "ops": [
    {"op": "perspective", "params": {"seed": 11, "margin": 1.08, "jitter": [0.01, -0.008, 0.006, 0.01, -0.01, 0.006, 0.008, -0.007],
                                     "angle": 2.0, "desk": [120.0, 105.0, 90.0]}},
    {"op": "lighting", "params": {"kind": "daylight", "gain": 0.95, "gx": 0.1, "gy": -0.1, "vignette": 0.15,
                                  "cast": [1.04, 1.0, 0.93], "bands": 4.0}},
    {"op": "blur", "params": {"kind": "gauss", "sigma": 0.7}},
    {"op": "noise", "params": {"seed": 5, "sigma": 2.0, "shot": 0.1}},
    {"op": "jpeg", "params": {"quality": 75}}]}
SCALE = 3.0  # about 216 dpi: a phone photo of an A4 page has more pixels than that
PEN_FIELDS = ("fir_number", "property_value", "date_of_report", "district")


def render(pdf: bytes, page: int) -> np.ndarray:
    d = pdfium.PdfDocument(pdf)
    try:
        return np.asarray(d[page].render(scale=SCALE).to_pil().convert("RGB")).copy()
    finally:
        d.close()


def n_pages(pdf: bytes) -> int:
    d = pdfium.PdfDocument(pdf)
    try:
        return len(d)
    finally:
        d.close()


def phone(img: np.ndarray) -> bytes:
    from ml.data.augment.pipeline import apply, encode

    return encode(apply(img, PHONE))


def pen_edit(img: np.ndarray, box: list[float], text: str) -> np.ndarray:
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = (int(v) for v in box)
    d.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], fill=(250, 250, 250))
    d.text((x0, y0 - 1), text, fill=(25, 35, 120), font=ImageFont.load_default(size=max(12, int((y1 - y0) * 1.1))))
    return np.asarray(im).copy()


def photos(pdf: bytes, edit: dict[int, np.ndarray] | None = None) -> list[bytes]:
    return [phone((edit or {}).get(i, render(pdf, i))) for i in range(n_pages(pdf))]


def public_check(base: str, shots: list[bytes]) -> dict[str, Any]:
    """What a visitor does: no sign-in, no cookie. Sends the photos and waits for the one fixed answer."""
    v = lib.plain(base)
    sent = v.post("/api/public/checks", files=[("files", (f"photo{i}.jpg", s, "image/jpeg")) for i, s in enumerate(shots)])
    if sent.status_code != 202:
        return {"http": sent.status_code, **sent.json()}
    token = sent.json()["token"]
    for _ in range(100):
        time.sleep(3)
        a = v.get(f"/api/public/checks/{token}").json()
        if a.get("status") == "done":
            return a
    return {"status": "timeout"}


def pick_document(sho: Any, clerk_user: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """The newest sealed FIR, read, in a case where the Clerk is a member."""
    best = None
    for case in lib.get(sho, "/api/cases"):
        members = {m["user_id"]: m["role"] for m in lib.get(sho, f"/api/cases/{case['id']}/members")}
        if members.get(clerk_user) != "CLERK" or case["your_role"] != "SUPERVISOR":
            continue
        for doc in lib.get(sho, f"/api/cases/{case['id']}/documents"):
            if doc["doc_type"] != "FIR":
                continue
            jobs = [j for j in lib.get(sho, f"/api/documents/{doc['id']}/ocr-jobs") if j["status"] == "done" and j.get("version_no") == 1]
            seal = lib.get(sho, f"/api/documents/{doc['id']}/versions/1/seal")
            if jobs and seal.get("sealed") and seal["signature_check"]["ok"] and (best is None or doc["created_at"] > best[0]["created_at"]):
                best = (doc, jobs[0])
    if best is None:
        raise SystemExit("no sealed FIR that has been read, in a case with the demo Supervisor and the demo Clerk, was found")
    return best


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=lib.BASE)
    base = ap.parse_args(argv).base
    from app.verify import qr

    sho, clerk = lib.signed_in(lib.USERS["SUPERVISOR"], base), lib.signed_in(lib.USERS["CLERK"], base)
    doc, job = pick_document(sho, lib.USERS["CLERK"])
    print(f"document: newest sealed FIR that was read ({doc['versions'][0]['original_name']}, {doc['versions'][0]['page_count']} pages)")

    issued = lib.post(sho, f"/api/documents/{doc['id']}/versions/1/qr-copies", json={"reason": "Demo: Phase 23 stack check"})
    copy_id = issued["copy_id"]
    pdf = sho.get(f"/api/qr-copies/{copy_id}/download").content
    payload = qr.read_qr_texts(qr.images_from_upload(pdf, "application/pdf")[0])[0]
    print(f"1. issued {copy_id} by the Supervisor; PDF {len(pdf)} bytes, {n_pages(pdf)} pages, QR text {len(payload)} characters, "
          f"QR version {qr.qr_version(payload)}")

    # an untouched copy, photographed: must match
    a = public_check(base, photos(pdf))
    print(f"2. untouched copy, phone-like photos -> {a.get('outcome')}: {a.get('message')}")

    fields = lib.get(sho, f"/api/ocr-jobs/{job['job_id']}/fields")["fields"]
    field = next(f for name in PEN_FIELDS for f in fields if f["field"] == name)
    page_no, *box = field["boxes"][0]
    ocr = lib.get(sho, f"/api/ocr-jobs/{job['job_id']}/result")
    page_w = next(p["width"] for p in ocr["pages"] if p["page"] == page_no)
    img = render(pdf, page_no - 1)
    k = img.shape[1] / page_w
    edited = pen_edit(img, [v * k for v in box], "0999/2031")
    a = public_check(base, photos(pdf, {page_no - 1: edited}))
    print(f"3. pen edit of one critical field, phone-like photos -> {a.get('outcome')}: {a.get('message')}")

    listed = lib.get(clerk, f"/api/documents/{doc['id']}/qr-copies")
    mine = next(c for c in listed if c["copy_id"] == copy_id)
    print("   the public page showed no field. The Court Clerk's list for this copy:",
          [(p["outcome"], p["verdict"], p["severity"]) for p in mine["public_checks"]])
    edit_check = next(p for p in mine["public_checks"] if p["outcome"] == "critical_change")
    v = lib.get(clerk, f"/api/verifications/{edit_check['verification_id']}")
    changes = v["verdict"]["record"]["changes"]
    print(f"4. Court Clerk, full change list of that check: {[(c['key'], c['kind']) for c in changes]} (the field that was edited: {field['field']})")

    # a forged QR: right shape, signed by a key that is not the server's
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    real = qr.parse(payload)
    assert real is not None
    forger = Ed25519PrivateKey.generate()
    msg = qr.message_for(copy_id, real.document_id, 1, "ab" * 32)
    forged = qr.build_payload(copy_id, real.document_id, 1, "ab" * 32, 1, forger.sign(msg))
    other = sho.get(f"/api/qr-copies/{copy_id}/download").content  # any PDF will do as paper
    paper = qr.stamp_pdf(other, "application/pdf", forged.text(), copy_id, "2026-11-27")
    a = public_check(base, photos(paper))
    print(f"5a. forged QR -> {a.get('outcome')}: {a.get('message')}")

    # a replayed QR: the real QR, printed on a different document's page (a dataset FIR, not the sealed one)
    from pathlib import Path

    elsewhere = sorted((lib.ROOT / "dataset_v3" / "base_docs").glob("FIR-*.pdf"))
    if not elsewhere:
        print("5b. replayed QR -> skipped (no dataset_v3/base_docs/FIR-*.pdf on this machine)")
    else:
        paper = qr.stamp_pdf(Path(elsewhere[3]).read_bytes(), "application/pdf", payload, copy_id, "2026-11-27")
        a = public_check(base, photos(paper))
        print(f"5b. replayed QR on another document's page -> {a.get('outcome')}: {a.get('message')}")

    a = public_check(base, [phone(np.full((1400, 1000, 3), 255, np.uint8))])
    print(f"5c. a blank page -> {a.get('outcome')}: {a.get('message')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
