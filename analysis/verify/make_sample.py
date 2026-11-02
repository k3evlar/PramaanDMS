"""Fixed sample for the Phase 8 verify evaluation (re-runnable: same bases, same order).

The six base documents of the Phase 7 pairs sample (analysis/fields/make_pairs.py, same seed),
with EVERY version of each base: all tamper classes, redaction, blur, page and visual changes, in
all three captures (digital, scan_sim, photo_sim), every page. The untouched version (NONE) is
the stored original: its digital PDF is byte-identical to the base document.
Versions listed in ml/data/eval_exclude_v3.csv repeat another version and are left out (D112).

Pages already read by OCR for Phase 7 (analysis/fields/ocr/pairs_<split>) are reused; only the
other pages go to `todo_<split>.json` for analysis/ocr/run_benchmark.py.

Usage: python analysis/verify/make_sample.py --split val
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

import pypdfium2 as pdfium

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from ml.data.eval_exclusions import load_excluded  # noqa: E402

DATA = ROOT / "dataset_v3"
PAIRS = ROOT / "analysis" / "fields"
RUN = "ppocrv5_mobile__clean__side2000"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=("val", "test", "test_unseen"))
    a = ap.parse_args()
    bases = json.loads((PAIRS / f"pairs_{a.split}.json").read_text(encoding="utf-8"))["bases"]
    excluded = load_excluded(ROOT / "ml" / "data" / "eval_exclude_v3.csv")
    versions = [v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]
                if v["original_id"] in bases and v["version_id"] not in excluded]
    items, kinds = [], Counter()
    for v in sorted(versions, key=lambda v: v["version_id"]):
        kinds[v["group"]] += 1
        doc = pdfium.PdfDocument(str(DATA / v["files"]["digital"]))
        n = len(doc)
        doc.close()
        for cap in ("digital", "scan_sim", "photo_sim"):
            f = v["files"][cap]
            for page in range(1, n + 1):
                items.append({"sample_id": f"{v['version_id']}-{cap}", "version_id": v["version_id"],
                              "original_id": v["original_id"], "split": a.split, "doc_type": v["doc_type"],
                              "capture": cap, "tamper_class": v["tamper_class"], "page": page, "pages_in_doc": n,
                              "file": f[page - 1] if isinstance(f, list) else f})
    done = set()
    cached = PAIRS / "ocr" / f"pairs_{a.split}" / f"{RUN}.jsonl.gz"
    for line in gzip.open(cached, "rt", encoding="utf-8"):
        r = json.loads(line)
        if "meta" not in r and r["ok"]:
            done.add((r["sample_id"], r["page"]))
    todo = [it for it in items if (it["sample_id"], it["page"]) not in done]
    (HERE / f"sample_{a.split}.json").write_text(json.dumps(
        {"split": a.split, "bases": bases, "groups": dict(kinds), "versions": len(versions), "items": items},
        indent=1) + "\n", encoding="utf-8")
    (HERE / f"todo_{a.split}.json").write_text(json.dumps({"items": todo}, indent=1) + "\n", encoding="utf-8")
    print(a.split, "bases", bases, "versions", len(versions), dict(kinds))
    print("pages", len(items), "reused", len(items) - len(todo), "to read", len(todo))


if __name__ == "__main__":
    main()
