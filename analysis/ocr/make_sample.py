"""Fixed page sample for the Phase 6 OCR benchmark (re-runnable: same seed, same list).

trainval: 120 pages from train and val (40 digital, 40 scan_sim, 40 photo_sim), document
          types spread as evenly as possible. Used for every choice.
test_unseen: 60 pages (20 per capture type), run once at the end for the final number.
Pages are drawn from all pages of a sample, not only page 1.

Usage: python analysis/ocr/make_sample.py   (writes analysis/ocr/sample.json)
"""
from __future__ import annotations

import csv
import json
import random
from collections import defaultdict
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "dataset_v3"
SEED = 20261024
PLAN = {"trainval": (("train", "val"), 40), "test_unseen": (("test_unseen",), 20)}
TYPES = ("FIR", "CHARGESHEET", "STATEMENT")
CAPTURES = ("digital", "scan_sim", "photo_sim")


def main() -> None:
    rows = list(csv.DictReader(open(DATA / "labels_eclass.csv", encoding="utf-8")))
    versions = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    rng = random.Random(SEED)
    out = {"seed": SEED, "dataset_labels_sha256": __import__("hashlib").sha256((DATA / "labels_eclass.csv").read_bytes()).hexdigest(),
           "groups": {}}
    for group, (splits, per_capture) in PLAN.items():
        picked = []
        for cap in CAPTURES:
            pool = defaultdict(list)
            for r in rows:
                if r["split"] in splits and r["capture_type"] == cap:
                    pool[r["doc_type"]].append(r)
            counts = [per_capture // 3 + (1 if i < per_capture % 3 else 0) for i in range(3)]
            for doc_type, n in zip(TYPES, counts):
                for r in rng.sample(sorted(pool[doc_type], key=lambda x: x["sample_id"]), n):
                    v = versions[r["version_id"]]
                    doc = pdfium.PdfDocument(str(DATA / v["files"]["digital"]))
                    n_pages = len(doc)
                    doc.close()
                    page = rng.randint(1, n_pages)
                    picked.append({"sample_id": r["sample_id"], "version_id": r["version_id"], "split": r["split"],
                                   "doc_type": doc_type, "capture": cap, "e_class": r["e_class"], "page": page,
                                   "pages_in_doc": n_pages, "file": r["files"].split(";")[page - 1] if cap == "photo_sim" else r["files"],
                                   "digital_pdf": v["files"]["digital"]})
        out["groups"][group] = picked
    (ROOT / "analysis" / "ocr" / "sample.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for g, ps in out["groups"].items():
        by = defaultdict(int)
        for p in ps:
            by[(p["capture"], p["doc_type"])] += 1
        print(g, len(ps), dict(sorted(by.items())))


if __name__ == "__main__":
    main()
