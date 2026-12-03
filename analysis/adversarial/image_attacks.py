"""Phase 27 adversarial tests on page images, run once on the real stack: tiny edits, a simulated screen re-photo, QR replay.

    python analysis/adversarial/image_attacks.py [--base https://127.0.0.1:8443]

Needs the stack up and the demo accounts. It makes two new demo cases (the two FIRs of the VAL split, uploaded by the IO), and
sends checks through the same routes the app uses. It changes and deletes nothing that exists. Results go to
analysis/adversarial/results_image.json.

Kinds (the number of cases is in the results file):
  pixel1       one dark pixel is added next to a critical field value on the rendered page (it changes no character)
  digit_edit   the last digit of a critical field value is painted over with another digit (a tiny, real edit)
  screen_clean an UNCHANGED page photographed from a screen: moire lines, glare, perspective, blur, noise (SIMULATED by software;
               nobody photographed a real screen)
  screen_edit  the same screen photo of a page with the digit edit
  qr_replay    the real QR of one sealed copy printed on a page of another document (a dataset FIR), photographed, sent to the public page

caught = the verdict is Tampered (or, on the public page, a critical change or a QR problem is reported).
flagged = Inconclusive, or the public page asked for a clearer photo.
missed = reported as unchanged. For the controls (screen_clean) the good answer is Equivalent or Identical;
Tampered on a control is a false alarm.
"""

from __future__ import annotations

import argparse
import io as io_
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools import demo_lib as lib  # noqa: E402
from tools.demo_qr_copy import PHONE, SCALE, n_pages, phone, photos, public_check, render  # noqa: E402

FIELDS = ("fir_number", "date_of_report", "property_value", "officer_id", "age_of_accused", "phone_numbers")
OUT = ROOT / "analysis" / "adversarial" / "results_image.json"


def png(img: np.ndarray) -> bytes:
    b = io_.BytesIO()
    Image.fromarray(img).save(b, "PNG")
    return b.getvalue()


def pixel1(img: np.ndarray, box: list[float]) -> np.ndarray:
    out = img.copy()
    out[int((box[1] + box[3]) / 2), int(box[2]) + 3] = 0
    return out


def digit_edit(img: np.ndarray, box: list[float], word: str) -> np.ndarray | None:
    idx = max((i for i, ch in enumerate(word) if ch.isdigit()), default=None)
    if idx is None:
        return None
    x0, y0, x1, y1 = box
    cw = (x1 - x0) / max(1, len(word))
    cx0, cx1 = x0 + idx * cw, x0 + (idx + 1) * cw
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    d.rectangle([cx0 - 1, y0 - 2, cx1 + 1, y1 + 2], fill=(250, 250, 250))
    new = str((int(word[idx]) + 3) % 10)
    d.text((cx0, y0 - 1), new, fill=(20, 20, 20), font=ImageFont.load_default(size=max(10, int((y1 - y0) * 1.05))))
    return np.asarray(im).copy()


def screen(img: np.ndarray, seed: int) -> bytes:
    """A phone photo of a screen, simulated: horizontal and diagonal moire bands, a bright glare patch, then the phone-like capture."""
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rng = np.random.default_rng(seed)
    f1, f2 = rng.uniform(0.5, 0.8), rng.uniform(0.3, 0.5)
    moire = 0.06 * np.sin(yy * f1) + 0.05 * np.sin((xx + yy) * f2)
    gx, gy = rng.uniform(0.2, 0.8) * w, rng.uniform(0.2, 0.8) * h
    glare = 0.35 * np.exp(-(((xx - gx) / (0.18 * w)) ** 2 + ((yy - gy) / (0.12 * h)) ** 2))
    out = img.astype(np.float32) / 255.0
    out = np.clip(out * (1 + moire[..., None]) + glare[..., None], 0, 1)
    return phone((out * 255).astype(np.uint8))


def staff_check(io: Any, doc_id: str, shots: list[bytes], media: str = "image/png") -> dict[str, Any]:
    r = io.post(f"/api/documents/{doc_id}/versions/1/verify", data={"redacted": "false"},
                files=[("files", (f"page{i}.png" if "png" in media else f"page{i}.jpg", b, media)) for i, b in enumerate(shots)])
    if r.status_code not in (200, 201, 202):
        return {"verdict": f"HTTP {r.status_code}", "detail": r.text[:150]}
    vid = r.json()["verification_id"]
    for _ in range(300):
        v = lib.get(io, f"/api/verifications/{vid}")
        if v["status"] in ("done", "failed"):
            vd = v["verdict"] or {}
            return {"verdict": vd.get("verdict") or v["status"], "severity": vd.get("severity")}
        time.sleep(3)
    return {"verdict": "timeout"}


def outcome(kind: str, verdict: str) -> str:
    if kind in ("screen_clean",):
        return "false_alarm" if verdict == "Tampered" else ("flagged" if verdict == "Inconclusive" else "ok")
    if verdict == "Tampered":
        return "caught"
    return "flagged" if verdict == "Inconclusive" else "missed"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=lib.BASE)
    base = ap.parse_args(argv).base
    from app.verify import qr

    io, sho = (lib.signed_in(lib.USERS[r], base) for r in ("IO", "SUPERVISOR"))
    val_bases = json.loads((ROOT / "analysis" / "fields" / "pairs_val.json").read_text(encoding="utf-8"))["bases"]
    firs = [b for b in val_bases if b.startswith("FIR-")]
    docs = []
    for b in firs:
        src = ROOT / "dataset_v3" / "base_docs" / f"{b}.pdf"
        case_id, doc_id, job_id = lib.make_demo_case(io, f"Adversarial {b}", src.read_bytes(), src.name,
                                                     {lib.USERS["SUPERVISOR"]: "SUPERVISOR"})
        fields = lib.get(io, f"/api/ocr-jobs/{job_id}/fields")["fields"]
        ocr = lib.get(io, f"/api/ocr-jobs/{job_id}/result")
        docs.append({"base": b, "pdf": src.read_bytes(), "doc_id": doc_id, "fields": fields,
                     "width": {p["page"]: p["width"] for p in ocr["pages"]}})
        print(f"{b}: demo case made, document {doc_id}", flush=True)

    cases: list[dict[str, Any]] = []
    jobs: list[tuple[str, str, str, Any]] = []  # kind, document, what, a function that returns the verdict text

    for d in docs:
        pages = [render(d["pdf"], i) for i in range(n_pages(d["pdf"]))]
        picks = [f for name in FIELDS for f in d["fields"] if f["field"] == name and f["boxes"]][:5]
        print(f"{d['base']}: {len(picks)} fields picked: {[f['field'] for f in picks]}", flush=True)
        for n, f in enumerate(picks):
            page_no, *box = f["boxes"][-1]
            k = pages[page_no - 1].shape[1] / d["width"][page_no]
            b = [v * k for v in box]
            word = str(f["raw"]).split()[-1]
            e1, e2 = pixel1(pages[page_no - 1], b), digit_edit(pages[page_no - 1], b, word)
            put = lambda img, pages=pages, pn=page_no: [img if i == pn - 1 else p for i, p in enumerate(pages)]  # noqa: E731
            if n < 3:
                jobs.append(("pixel1", d["base"], f["field"], lambda d=d, e=e1, put=put: staff_check(io, d["doc_id"], [png(x) for x in put(e)])["verdict"]))
            if e2 is None:
                continue
            jobs.append(("digit_edit", d["base"], f["field"], lambda d=d, e=e2, put=put: staff_check(io, d["doc_id"], [png(x) for x in put(e)])["verdict"]))
            if n < 3:  # screen photos: 3 fields per document, each as clean and as edited
                seed = 100 * n
                jobs.append(("screen_clean", d["base"], f"seed {seed}", lambda d=d, s=seed, pages=pages: staff_check(
                    io, d["doc_id"], [screen(p, s + i) for i, p in enumerate(pages)], "image/jpeg")["verdict"]))
                jobs.append(("screen_edit", d["base"], f["field"], lambda d=d, s=seed, e=e2, put=put: staff_check(
                    io, d["doc_id"], [screen(x, s + i) for i, x in enumerate(put(e))], "image/jpeg")["verdict"]))

    # QR replay: one real copy of document 0, its QR printed on pages of other dataset FIRs
    d0 = docs[0]
    issued = lib.post(sho, f"/api/documents/{d0['doc_id']}/versions/1/qr-copies", json={"reason": "Adversarial test: QR replay"})
    copy_pdf = sho.get(f"/api/qr-copies/{issued['copy_id']}/download").content
    payload = qr.read_qr_texts(qr.images_from_upload(copy_pdf, "application/pdf")[0])[0]
    others = [p for p in sorted((ROOT / "dataset_v3" / "base_docs").glob("FIR-*.pdf")) if p.stem not in firs][:8]
    for p in others:
        def replay(p: Path = p) -> str:
            paper = qr.stamp_pdf(p.read_bytes(), "application/pdf", payload, issued["copy_id"], "2026-12-04")
            a = public_check(base, photos(paper))
            return f"{a.get('outcome')}: {a.get('message')}"
        jobs.append(("qr_replay", p.stem, "QR of " + d0["base"], replay))

    def run(job: tuple[str, str, str, Any]) -> dict[str, Any]:
        kind, doc, what, fn = job
        verdict = fn()
        if kind == "qr_replay":  # a replayed QR on another document must not give "match"
            oc = verdict.split(":")[0]
            out = "caught" if oc in ("critical_change", "minor_change", "qr_invalid") else (
                "flagged" if oc in ("unreadable", "no_qr", "unavailable") else "missed")
        else:
            out = outcome(kind, verdict)
        print(f"  {kind:12} {doc} {what:28} -> {verdict:40} {out}", flush=True)
        return {"kind": kind, "document": doc, "what": what, "verdict": verdict, "outcome": out}

    with ThreadPoolExecutor(2) as ex:  # the worker runs two jobs at a time
        cases = list(ex.map(run, jobs))

    summary = {k: dict(Counter(c["outcome"] for c in cases if c["kind"] == k)) for k in
               ("pixel1", "digit_edit", "screen_clean", "screen_edit", "qr_replay")}
    n = {k: sum(1 for c in cases if c["kind"] == k) for k in summary}
    OUT.write_text(json.dumps({"cases": n, "summary": summary, "detail": cases}, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"cases": n, "summary": summary}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
