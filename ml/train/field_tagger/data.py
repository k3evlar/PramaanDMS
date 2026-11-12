"""Labelled pages for the field tagger (Phase 13).

Pages: page 1 (the field page) of the 839 train copies chosen by `select.py`, and page 2
(officer and custody fields, and the narrative) of the untouched, augmented and format-only
train copies read for Phase 12. Every OCR word gets a BIO tag (`labels.py`). Train split only
(D119). Writes data/field_tagger/pages.jsonl and a summary with the data digest.

    python -m ml.train.field_tagger.data
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from app.legalhash.fields import FIELD_TYPES

from .labels import label, page_words, printed_values

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "dataset_v3"
OUT = ROOT / "data" / "field_tagger"
OCR_RUN = "ppocrv5_mobile__clean__side2000"
SOURCES = [(ROOT / "data" / "field_tagger" / "ocr", None),
           (ROOT / "data" / "narrative_hash" / "ocr", ("NONE", "format"))]
TAGS = ["O"] + [f"{p}-{f}" for f in sorted(FIELD_TYPES) for p in ("B", "I")]


def _rows(ocr_dir: Path) -> list[dict[str, Any]]:
    out = []
    for f in sorted(ocr_dir.glob(f"*/{OCR_RUN}.jsonl.gz")):
        if not (f.parent / f"{OCR_RUN}.summary.json").exists():
            raise RuntimeError(f"OCR group {f.parent.name} has not finished")
        for line in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(line)
            if "meta" not in r and r["ok"]:
                out.append(r)
    return out


def _job(args: tuple[dict[str, Any], dict[str, Any]]) -> dict[str, Any]:
    r, v = args
    vals = printed_values(DATA / v["files"]["digital"], v["doc_type"], r["page"])
    words, heights = page_words(r["result"])
    lab = label(words, vals, heights)
    return {"sample_id": r["sample_id"], "page": r["page"], "capture": r["capture"], "doc_type": v["doc_type"],
            "version_id": v["version_id"], "words": lab.words, "tags": lab.tags, "values": len(vals),
            "matched": lab.matched, "unmatched": [f for f, _ in lab.unmatched]}


VAL_SKIP_GROUPS = ("redaction", "page", "annotation", "blur")  # printed values differ from the labels by design
VAL_PAGES = 300


def val_main() -> int:
    """Labelled val pages (the Phase 8 val sample) for choosing the checkpoint: a seeded 300."""
    import random

    from ml.eval.baselines.data import load_ocr, load_set

    copies, _ = load_set("val_sample")
    ocr = load_ocr("val")
    versions = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    jobs = []
    for c in copies:
        v = versions[c.version_id]
        if v["group"] in VAL_SKIP_GROUPS:
            continue
        for res in ocr[c.copy_id]:
            jobs.append(({"sample_id": c.copy_id, "page": res["page"], "capture": c.capture, "result": res}, v))
    jobs = random.Random(20261113).sample(jobs, VAL_PAGES)
    with ProcessPoolExecutor(8) as ex:
        pages = sorted(ex.map(_job, jobs, chunksize=4), key=lambda p: (p["sample_id"], p["page"]))
    with open(OUT / "val_pages.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for pg in pages:
            f.write(json.dumps(pg, ensure_ascii=False) + "\n")
    print(json.dumps({"val_pages": len(pages), "values": sum(p["values"] for p in pages),
                      "matched": sum(p["matched"] for p in pages)}))
    return 0


def main() -> int:
    versions = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    jobs = []
    for ocr_dir, keep in SOURCES:
        for r in _rows(ocr_dir):
            v = versions[r["sample_id"].rsplit("-", 1)[0]]
            if v["split"] != "train":
                raise ValueError(f"{r['sample_id']}: not a train copy (D119)")
            if keep is not None and not (v["tamper_class"] in keep or v["group"] in keep):
                continue
            jobs.append((r, v))
    with ProcessPoolExecutor(8) as ex:
        pages = list(ex.map(_job, jobs, chunksize=4))
    pages.sort(key=lambda p: (p["sample_id"], p["page"]))
    OUT.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    with open(OUT / "pages.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for p in pages:
            line = json.dumps(p, ensure_ascii=False)
            f.write(line + "\n")
            h.update(line.encode())
    tags = Counter(t for p in pages for t in p["tags"])
    unmatched = Counter(u for p in pages for u in p["unmatched"])
    summary = {"pages": len(pages), "by_page": dict(Counter(p["page"] for p in pages)),
               "by_capture": dict(Counter(p["capture"] for p in pages)), "values": sum(p["values"] for p in pages),
               "matched": sum(p["matched"] for p in pages), "unmatched_by_field": dict(unmatched.most_common()),
               "words": sum(len(p["words"]) for p in pages), "words_in_a_field": sum(n for t, n in tags.items() if t != "O"),
               "digest": h.hexdigest(), "tags": len(TAGS)}
    (OUT / "pages.summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    import sys

    raise SystemExit(val_main() if "--val" in sys.argv else main())
