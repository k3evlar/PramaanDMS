"""Prepare the real phone-photo set (Phase 6 step 6; reused and extended in Phase 10).

Picks 10 FIR-Tamper v3 versions from the val and test splits (real captures are never used for
training, BUILD_PLAN.md Phase 10), mixing untouched copies and versions with an edit on page 1,
and writes page 1 of each as a print-ready PDF plus a manifest of the 40 expected photos
(10 documents x 2 phones x 2 conditions).

Usage: python analysis/ocr/make_real_capture_set.py   (writes real_capture_set/)
"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dataset_v3"
OUT = ROOT / "real_capture_set"
SEED = 20261025
PLAN = [("FIR", 4), ("CHARGESHEET", 3), ("STATEMENT", 3)]
PHONES = ("P1", "P2")
CONDITIONS = ("C1", "C2")


def main() -> None:
    versions = json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]
    eclass = {r["version_id"]: r["e_class"] for r in csv.DictReader(open(DATA / "labels_eclass.csv", encoding="utf-8"))}
    rng = random.Random(SEED)
    picked, used = [], set()
    for doc_type, n in PLAN:
        pool = [v for v in versions if v["doc_type"] == doc_type and v["split"] in ("val", "test")]
        clean = sorted((v for v in pool if v["tamper_class"] == "NONE"), key=lambda v: v["version_id"])
        edited = sorted((v for v in pool if v["group"] == "field" and v["changes"]
                         and all(c["pages"] == [1] for c in v["changes"])), key=lambda v: v["version_id"])
        n_clean = n // 2
        picked += rng.sample(clean, n_clean)
        rng.shuffle(edited)
        for v in edited:  # a different kind of edit for each edited document
            if len(picked) == sum(k for _, k in PLAN[:PLAN.index((doc_type, n)) + 1]):
                break
            if eclass.get(v["version_id"]) not in used:
                used.add(eclass.get(v["version_id"]))
                picked.append(v)
    (OUT / "print").mkdir(parents=True, exist_ok=True)
    rows = []
    for i, v in enumerate(picked, 1):
        doc_no = f"RP{i:02d}"
        src = pdfium.PdfDocument(str(DATA / v["files"]["digital"]))
        dst = pdfium.PdfDocument.new()
        dst.import_pages(src, [0])
        dst.save(str(OUT / "print" / f"{doc_no}.pdf"))
        src.close()
        dst.close()
        for phone in PHONES:
            for cond in CONDITIONS:
                rows.append({"photo_file": f"{doc_no}_{phone}_{cond}_01.jpg", "set_doc": doc_no,
                             "version_id": v["version_id"], "original_id": v["original_id"], "doc_type": v["doc_type"],
                             "split": v["split"], "e_class": eclass.get(v["version_id"], ""), "page": 1,
                             "phone": phone, "condition": cond, "shot": "01",
                             "phone_model": "", "taken_on": "", "notes": ""})
    with open(OUT / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(picked)} documents, {len(rows)} expected photos")
    for v in picked:
        print(v["doc_type"], v["split"], v["tamper_class"], eclass.get(v["version_id"]))


if __name__ == "__main__":
    main()
