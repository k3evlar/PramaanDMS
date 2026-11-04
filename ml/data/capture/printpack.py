"""Print pack for the real capture set (Phase 10).

Picks versions from the val, test and test_unseen splits only (never train, so a capture can
never show a model a document it trained on; D119), balanced over the label groups, and writes:

- `pack/<print_id>_<version_id>.pdf`: the version with a small capture tag (QR) in the bottom
  right margin of every page. The page content is unchanged; the tag is added on top. Sheets
  meant for a hand pen edit carry the field to edit in their tag.
- `pack/tag_cards.pdf` (with --cards): loose tag cards instead, to place beside an untagged print.
- `pack/checklist.csv`: what to print and how to photograph each one (three planned conditions
  per print, rotated so every condition is covered).

    python -m ml.data.capture.printpack --data dataset_v3 --out print_pack [--n 150] [--seed 20261104]
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import numpy as np
import pypdfium2 as pdfium
from PIL import Image

from ..eval_exclusions import load_excluded
from .tags import EVAL_SPLITS, Tag, qr_image

# Share of prints per label group (sums to 1); "pen_edit" prints untouched versions for hand edits.
QUOTA = {"none": 0.13, "format": 0.17, "field": 0.30, "narrative": 0.13, "page": 0.06, "visual": 0.05,
         "annotation": 0.05, "blur": 0.03, "redaction": 0.03, "pen_edit": 0.05}
# Three conditions per print, taken in turn from this list: (light, angle, extra conditions).
PLAN = [("daylight", "flat", ""), ("tube", "angled", ""), ("low", "flat", ""), ("daylight", "angled", "shadow"),
        ("tube", "flat", "folded"), ("scanner", "flat", ""), ("daylight", "flat", "crumpled"), ("low", "angled", ""),
        ("tube", "flat", "glare"), ("daylight", "angled", "folded"), ("flash", "flat", ""), ("scanner", "flat", "folded")]
PEN_FIELDS = {"FIR": ["fir_number", "date_of_report", "property_value"],
              "CHARGESHEET": ["charge_sheet_number", "charge_sheet_date", "property_value"],
              "STATEMENT": ["date_of_statement", "fir_number", "witness_names"]}
# Tag size on the page in points (30 mm). On 60 augmented val and test pages it was read on 58
# (16 mm: 24); the bottom right area it covers is empty on all 5,124 eval pages.
TAG_PT = 85
MARGIN_PT = 22


def select(versions: list[dict[str, Any]], excluded: frozenset[str], n: int, seed: int) -> list[tuple[dict[str, Any], str | None]]:
    """(version, pen-edit field or None) for each print, deterministic for a seed."""
    rng = np.random.default_rng(seed)
    pool = [v for v in versions if v["split"] in EVAL_SPLITS and v["version_id"] not in excluded]
    out: list[tuple[dict[str, Any], str | None]] = []
    used: set[str] = set()
    for group, share in QUOTA.items():
        want = max(1, round(share * n))
        src = "none" if group == "pen_edit" else group
        cands = sorted((v for v in pool if v["group"] == src and v["version_id"] not in used), key=lambda v: v["version_id"])
        for i in rng.permutation(len(cands))[:want]:
            v = cands[int(i)]
            used.add(v["version_id"])
            field = str(rng.choice(PEN_FIELDS[v["doc_type"]])) if group == "pen_edit" else None
            out.append((v, field))
    return out[:n]


def tag_pdf(src: Path, dst: Path, tags: list[Tag]) -> None:
    """Copy a PDF and draw one capture tag on each page, bottom right, over the margin."""
    pdf = pdfium.PdfDocument(str(src))
    try:
        for i, tag in enumerate(tags):
            page = pdf[i]
            w, _ = page.get_size()
            img = pdfium.PdfImage.new(pdf)
            img.set_bitmap(pdfium.PdfBitmap.from_pil(Image.fromarray(qr_image(tag)).convert("RGB")))
            img.set_matrix(pdfium.PdfMatrix().scale(TAG_PT, TAG_PT).translate(w - TAG_PT - MARGIN_PT, MARGIN_PT))
            page.insert_obj(img)
            page.gen_content()
        dst.parent.mkdir(parents=True, exist_ok=True)
        pdf.save(str(dst))
    finally:
        pdf.close()


def cards_pdf(dst: Path, tags: list[tuple[str, Tag]]) -> None:
    """A4 sheets of loose tag cards (3 x 5 per sheet), each with its print id written under it."""
    import cv2
    w, h, cols, rows = 1654, 2339, 3, 5  # A4 at 200 dpi
    sheets = []
    for k in range(0, len(tags), cols * rows):
        sheet = np.full((h, w), 255, np.uint8)
        for j, (label, tag) in enumerate(tags[k:k + cols * rows]):
            x, y = 80 + (j % cols) * 520, 80 + (j // cols) * 450
            q = cv2.resize(qr_image(tag), (300, 300), interpolation=cv2.INTER_NEAREST)
            sheet[y:y + 300, x:x + 300] = q
            cv2.putText(sheet, label, (x, y + 340), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 0, 2)
            cv2.rectangle(sheet, (x - 30, y - 30), (x + 470, y + 380), 160, 1)  # cut line
        sheets.append(Image.fromarray(sheet))
    dst.parent.mkdir(parents=True, exist_ok=True)
    sheets[0].save(str(dst), "PDF", resolution=200, save_all=True, append_images=sheets[1:])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=Path("dataset_v3"))
    ap.add_argument("--out", type=Path, default=Path("print_pack"))
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--seed", type=int, default=20261104)
    ap.add_argument("--cards", action="store_true", help="also write loose tag cards")
    ap.add_argument("--exclude", type=Path, default=Path("ml/data/eval_exclude_v3.csv"))
    a = ap.parse_args(argv)

    versions = json.loads((a.data / "labels.json").read_text(encoding="utf-8"))["versions"]
    excluded = load_excluded(a.exclude) if a.exclude.exists() else frozenset()
    picks = select(versions, excluded, a.n, a.seed)
    rows, cards = [], []
    for k, (v, pen) in enumerate(picks):
        print_id = f"P{k + 1:03d}"
        pages = len(v["files"]["photo_sim"]) if isinstance(v["files"]["photo_sim"], list) else 1
        tags = [Tag(v["version_id"], p, pen) for p in range(1, pages + 1)]
        tag_pdf(a.data / v["files"]["digital"], a.out / "pack" / f"{print_id}_{v['version_id']}.pdf", tags)
        cards += [(f"{print_id} p{t.page}", t) for t in tags]
        plan = [PLAN[(3 * k + j) % len(PLAN)] for j in range(3)]
        rows.append({"print_id": print_id, "version_id": v["version_id"], "doc_type": v["doc_type"], "split": v["split"],
                     "group": "pen_edit" if pen else v["group"], "pages": pages,
                     "pen_edit": f"With a pen, change {pen.replace('_', ' ')} on the printed page (overwrite one digit or letter)" if pen else "",
                     "capture_1": "__".join(x for x in plan[0] if x), "capture_2": "__".join(x for x in plan[1] if x),
                     "capture_3": "__".join(x for x in plan[2] if x)})
    with open(a.out / "checklist.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    if a.cards:
        cards_pdf(a.out / "tag_cards.pdf", cards)
    print(f"{len(rows)} prints, {sum(r['pages'] for r in rows)} pages, {3 * len(rows)} planned captures -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
