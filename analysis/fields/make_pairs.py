"""Fixed OCR sample for the Phase 7 change tests on real OCR output (re-runnable: same seed).

Per split: 2 base documents per document type (6 bases). For each base: the untouched
original, every format-only version (equivalence traps) and every version whose labelled change
is a single-character edit of a field or narrative entity. Every page, in all three captures
(digital, scan_sim, photo_sim), so whole documents can be compared.

Usage: python analysis/fields/make_pairs.py --split val   (writes analysis/fields/pairs_<split>.json)
val is used while building; test and test_unseen are run once at the end.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

import pypdfium2 as pdfium

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from evaluate_fields import DATA, one_char  # noqa: E402

SEED = 20261026
PER_TYPE = 2
SKIP_GROUPS = {"blur", "redaction", "page", "annotation", "visual"}


def single_char(v: dict) -> bool:
    return any(c["kind"] in ("field_changed", "narrative_entity_changed") and one_char(c["old"], c["new"])
               for c in v["changes"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=("val", "test", "test_unseen"))
    a = ap.parse_args()
    versions = [v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]
                if v["split"] == a.split]
    rng = random.Random(f"{SEED}-{a.split}")
    bases = []
    for dt in ("FIR", "CHARGESHEET", "STATEMENT"):
        pool = sorted({v["original_id"] for v in versions if v["doc_type"] == dt})
        bases += rng.sample(pool, PER_TYPE)
    items, kinds = [], Counter()
    for b in bases:
        for v in versions:
            if v["original_id"] != b or v["group"] in SKIP_GROUPS:
                continue
            role = "base" if v["tamper_class"] == "NONE" else "trap" if v["group"] == "format" else \
                "single_char" if single_char(v) else None
            if role is None:
                continue
            kinds[role] += 1
            doc = pdfium.PdfDocument(str(DATA / v["files"]["digital"]))
            n = len(doc)
            doc.close()
            for cap in ("digital", "scan_sim", "photo_sim"):
                for page in range(1, n + 1):
                    f = v["files"][cap]
                    items.append({"sample_id": f"{v['version_id']}-{cap}", "version_id": v["version_id"],
                                  "original_id": b, "split": a.split, "doc_type": v["doc_type"], "capture": cap,
                                  "role": role, "tamper_class": v["tamper_class"], "page": page, "pages_in_doc": n,
                                  "file": f[page - 1] if isinstance(f, list) else f,
                                  "digital_pdf": v["files"]["digital"]})
    out = {"seed": SEED, "split": a.split, "bases": bases, "versions": dict(kinds), "items": items}
    (HERE / f"pairs_{a.split}.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(a.split, "bases", bases, dict(kinds), "pages", len(items))


if __name__ == "__main__":
    main()
