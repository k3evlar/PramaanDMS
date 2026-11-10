"""Evaluation sets for the baselines (Phase 11): which copies, their labels, files and OCR.

A copy is one version of a document in one capture (digital PDF, scan_sim PDF, photo_sim JPGs).
Every copy is compared with its stored original: the untouched version's digital PDF, which is
byte-identical to the base document (as in the Phase 8 verify measurement). Labels come from
`labels_eclass.csv` (`expected_verdict`, `severity`, `e_class`). Versions listed in
`ml/data/eval_exclude_v3.csv` repeat another version and are left out (D112).

Sets:
- `val_sample`: the Phase 8 sample (analysis/verify/sample_val.json): 6 val bases, every version,
  167 versions, 501 copies. OCR is stored for every page, so all six baselines run on it.
- `val`: every val version (30 bases). Only the baselines that read files, not OCR.
- `test_sample`, `test`, `test_unseen_sample`, `test_unseen`: the same for the test splits. Run
  once, in Phase 27 (test stays untouched until then; BUILD_PLAN Definition of done, D119).

Only the standard library is imported here, so the TLSH container needs nothing else.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "dataset_v3"
OCR_RUN = "ppocrv5_mobile__clean__side2000"
CAPTURES = ("digital", "scan_sim", "photo_sim")
SETS = ("val_sample", "val", "test_sample", "test", "test_unseen_sample", "test_unseen")
TEST_SETS = ("test_sample", "test", "test_unseen_sample", "test_unseen")


@dataclass(frozen=True)
class Copy:
    copy_id: str
    version_id: str
    original_id: str
    doc_type: str
    capture: str
    tamper_class: str
    e_class: str
    group: str
    expected: str
    severity: str
    files: tuple[str, ...]
    pages: int

    @property
    def conditions(self) -> tuple[str, ...]:
        return (self.capture,)


def split_of(name: str) -> str:
    return name.removesuffix("_sample")


def _excluded(root: Path) -> set[str]:
    path = root / "ml" / "data" / "eval_exclude_v3.csv"
    return {r["version_id"] for r in csv.DictReader(open(path, encoding="utf-8"))}


def _version_pages(v: dict[str, Any]) -> int:
    photos = v["files"]["photo_sim"]
    if isinstance(photos, list):
        return len(photos)  # one simulated photo per page of the version
    raise ValueError(f"{v['version_id']}: photo_sim is not a page list")


def load_set(name: str, data: Path = DATA, root: Path = ROOT) -> tuple[list[Copy], dict[str, Copy]]:
    """The candidate copies of a set, and the stored original of each base (by original_id)."""
    if name not in SETS:
        raise ValueError(f"unknown set {name!r}; use one of {', '.join(SETS)}")
    split = split_of(name)
    versions = {v["version_id"]: v for v in json.loads((data / "labels.json").read_text(encoding="utf-8"))["versions"]}
    if name.endswith("_sample"):
        path = root / "analysis" / "verify" / f"sample_{split}.json"
        if not path.exists():
            raise FileNotFoundError(f"{path} is missing; make it with analysis/verify/make_sample.py --split {split}")
        sample = json.loads(path.read_text(encoding="utf-8"))
        chosen = sorted({it["version_id"] for it in sample["items"]})
    else:
        skip = _excluded(root)
        chosen = sorted(k for k, v in versions.items() if v["split"] == split and k not in skip)
    rows = {r["sample_id"]: r for r in csv.DictReader(open(data / "labels_eclass.csv", encoding="utf-8"))}
    copies: list[Copy] = []
    originals: dict[str, Copy] = {}
    for vid in chosen:
        v = versions[vid]
        if v["split"] != split:
            raise ValueError(f"{vid} is in split {v['split']}, not {split}")
        pages = _version_pages(v)
        for cap in CAPTURES:
            sid = f"{vid}-{cap}"
            r = rows[sid]
            f = v["files"][cap]
            c = Copy(sid, vid, v["original_id"], v["doc_type"], cap, v["tamper_class"], r["e_class"], v["group"],
                     r["expected_verdict"], r["severity"], tuple(f) if isinstance(f, list) else (f,), pages)
            copies.append(c)
            if v["tamper_class"] == "NONE" and cap == "digital":
                originals[v["original_id"]] = c
    missing = sorted({c.original_id for c in copies} - set(originals))
    if missing:
        raise ValueError(f"no untouched version (the stored original) for {', '.join(missing)}")
    return copies, originals


def load_ocr(split: str, root: Path = ROOT) -> dict[str, list[dict[str, Any]]]:
    """Stored OCR pages (Phase 6 engine, cleaned input) by copy id, in page order."""
    files = [root / "analysis" / "fields" / "ocr" / f"pairs_{split}" / f"{OCR_RUN}.jsonl.gz"]
    files += sorted((root / "analysis" / "verify" / "ocr").glob(f"{split}_*/{OCR_RUN}.jsonl.gz"))
    pages: dict[str, dict[int, dict[str, Any]]] = defaultdict(dict)
    for f in files:
        if not f.exists():
            continue
        for line in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(line)
            if "meta" not in r and r["ok"]:
                pages[r["sample_id"]][r["page"]] = r["result"]
    return {k: [v[p] for p in sorted(v)] for k, v in pages.items()}


def ocr_text(pages: list[dict[str, Any]]) -> str:
    """The OCR words of every page in reading order: words of a line joined by spaces, lines by
    newlines, pages by a blank line."""
    out = []
    for p in pages:
        lines: dict[tuple[int, int], list[str]] = defaultdict(list)
        for w in p["words"]:
            lines[(w["block"], w["line"])].append(w["text"])
        out.append("\n".join(" ".join(ws) for _, ws in sorted(lines.items())))
    return "\n\n".join(out)


def ocr_seconds(pages: list[dict[str, Any]]) -> float:
    """Measured preprocessing plus OCR time of these pages, from the stored OCR run."""
    return sum((p["ms"].get("preprocess", 0.0) + p["ms"].get("ocr", 0.0)) / 1000 for p in pages)


def dataset_info(data: Path = DATA) -> dict[str, Any]:
    raw = (data / "manifest.json").read_bytes()
    m = json.loads(raw)
    return {"dataset": data.name, "dataset_hash": m["dataset_hash"], "split_hashes": m["split_hashes"],
            "manifest_sha256": hashlib.sha256(raw).hexdigest()}
