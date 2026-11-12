"""Measure the visual region check on val and choose its thresholds (Phase 14).

    python -m ml.eval.visual.run measure [--workers 3]
    python -m ml.eval.visual.run evaluate

`measure`: for every val version (30 bases, repeats left out, D112) that is a visual change
(stamp removed or swapped, signature swapped, court stamp added), an annotation (margin note,
note over a field) or an honest copy (labelled Equivalent or Identical), in all three captures,
every page is compared with the same page of the stored original (`app/legalhash/visual.py`,
`measure_page`). Raw measures go to analysis/visual/measures_val.jsonl.

`evaluate`: thresholds (t_v, removed share, added area) are swept on these measures; the point
with the best balanced accuracy (catch rate on visual and annotation copies, false alarm on
honest copies) is chosen, and also the best catch rate with false alarm at most 5%. Per class
and capture results, and whether a reported box overlaps the labelled box, go to
analysis/visual/results_val.json. Test is run once in Phase 27.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from app.legalhash.visual import (AddedMeasure, PageMeasure, RegionMeasure, Thresholds, decide_page, family,
                                  measure_page)
from ml.eval.metrics import rate

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "dataset_v3"
OUT = ROOT / "analysis" / "visual"
GROUPS = ("visual", "annotation")
CAPTURES = ("digital", "scan_sim", "photo_sim")
DPI = 150
PAGE_PT = (595.28, 841.89)  # A4 in points: labelled boxes are in points


def _pdf_page(path: Path, p: int) -> np.ndarray:
    import pypdfium2 as pdfium

    d = pdfium.PdfDocument(str(path))
    try:
        return np.asarray(d[p - 1].render(scale=DPI / 72).to_pil().convert("RGB")).copy()
    finally:
        d.close()


def _cand(v: dict[str, Any], cap: str, p: int) -> np.ndarray:
    from PIL import Image, ImageOps

    f = v["files"][cap]
    if isinstance(f, list):
        with Image.open(DATA / f[p - 1]) as im:
            return np.asarray(ImageOps.exif_transpose(im).convert("RGB")).copy()
    return _pdf_page(DATA / f, p)


def _job(job: tuple[dict[str, Any], dict[str, Any], str]) -> dict[str, Any]:
    v, base, cap = job
    n = min(len(v["files"]["photo_sim"]), len(base["files"]["photo_sim"]))
    pages = []
    for p in range(1, n + 1):
        m = measure_page(_pdf_page(DATA / base["files"]["digital"], p), _cand(v, cap, p), p)
        pages.append(asdict(m))
    return {"version_id": v["version_id"], "capture": cap, "pages": pages}


def chosen_versions() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, str]]:
    versions = json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]
    skip = {r["version_id"] for r in csv.DictReader(open(ROOT / "ml" / "data" / "eval_exclude_v3.csv", encoding="utf-8"))}
    rows = {r["sample_id"]: r["expected_verdict"] for r in csv.DictReader(open(DATA / "labels_eclass.csv", encoding="utf-8"))}
    base = {v["original_id"]: v for v in versions if v["tamper_class"] == "NONE"}
    out = []
    for v in versions:
        if v["split"] != "val" or v["version_id"] in skip:
            continue
        honest = all(rows[f"{v['version_id']}-{c}"] in ("Equivalent", "Identical") for c in CAPTURES)
        if v["group"] in GROUPS or honest:
            out.append(v)
    return out, base, rows


def measure(workers: int) -> int:
    chosen, base, _ = chosen_versions()
    jobs = [(v, base[v["original_id"]], cap) for v in chosen for cap in CAPTURES]
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(workers) as ex, open(OUT / "measures_val.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in ex.map(_job, jobs, chunksize=2):
            f.write(json.dumps(r) + "\n")
    print(json.dumps({"versions": len(chosen), "copies": len(jobs)}))
    return 0


def _load(rec: dict[str, Any]) -> list[PageMeasure]:
    out = []
    for p in rec["pages"]:
        out.append(PageMeasure(p["page"], p["aligned"], p["grey"], [RegionMeasure(**r) for r in p["regions"]],
                               [AddedMeasure(**a) for a in p["added"]], p.get("layout", 1.0),
                               p.get("marks_checked", True)))
    return out


def _overlap(a: tuple[float, ...], b: tuple[float, ...]) -> bool:
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


SEAL_CLASSES = ("V_STAMP_REMOVED", "V_STAMP_SWAPPED", "V_SIGNATURE_SWAPPED", "A_COURT_STAMP")
MARK_CLASSES = ("A_MARGIN_NOTE", "A_NOTE_OVER_FIELD")
FA_CAP = 0.05


def _choose(curve: list[dict[str, Any]]) -> dict[str, Any]:
    """Highest catch rate with false alarm at most FA_CAP; if none, the lowest false alarm."""
    ok = [c for c in curve if c["false_alarm"] <= FA_CAP]
    if ok:
        return max(ok, key=lambda c: (c["recall"], -c["false_alarm"]))
    return min(curve, key=lambda c: (c["false_alarm"], -c["recall"]))


def evaluate() -> int:
    chosen, _, _ = chosen_versions()
    vmap = {v["version_id"]: v for v in chosen}
    recs = [json.loads(x) for x in (OUT / "measures_val.jsonl").read_text(encoding="utf-8").splitlines()]
    pages = {(r["version_id"], r["capture"]): _load(r) for r in recs}

    def changes(key: tuple[str, str], t: Thresholds, fam: str) -> list[Any]:
        return [c for m in pages[key] for c in decide_page(m, t).changes if family(c) == fam]

    def curve_for(fam: str, positives: tuple[str, ...], grid: list[Thresholds]) -> list[dict[str, Any]]:
        out = []
        for t in grid:
            hit = n_c = fa = n_h = 0
            for key in pages:
                v = vmap[key[0]]
                if v["tamper_class"] in positives:
                    n_c += 1
                    hit += bool(changes(key, t, fam))
                elif v["group"] not in GROUPS:
                    n_h += 1
                    fa += bool(changes(key, t, fam))
            out.append({"thresholds": asdict(t), "recall": hit / n_c, "false_alarm": fa / n_h})
        return out

    seal_grid = [Thresholds(tv, rf, to, tr, sm, 1.0) for tv, rf, to, tr, sm in itertools.product(
        range(16, 41, 2), (0.1, 0.25, 0.4), (0.0, 0.5, 0.6, 0.7, 0.8), (0.0, 0.4, 0.5, 0.6, 0.7), (0.002, 0.003, 0.004, 0.006))]
    seal = _choose(curve_for("seal", SEAL_CLASSES, seal_grid))
    st_add = seal["thresholds"]["stamp_added_min"]
    mark_grid = [Thresholds(64, 0.0, 0.0, 0.0, st_add, mm) for mm in
                 (0.00005, 0.0001, 0.0002, 0.0003, 0.0004, 0.0006, 0.0008, 0.0012, 0.0016, 0.0024)]
    mark = _choose(curve_for("mark", MARK_CLASSES, mark_grid))
    st, mt = seal["thresholds"], mark["thresholds"]
    final = Thresholds(st["t_v"], st["removed_frac"], st["t_o"], st["t_r"], st["stamp_added_min"], mt["mark_added_min"])
    report: dict[str, Any] = {"set": "val (30 bases)", "copies": len(pages), "false_alarm_cap": FA_CAP,
                              "seal": seal, "mark": mark, "chosen": asdict(final), "cells": {}}
    cells: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    located = [0, 0]
    not_aligned = unchecked = 0
    for key, ms in pages.items():
        v = vmap[key[0]]
        res = [decide_page(m, final) for m in ms]
        not_aligned += not all(r.aligned for r in res)
        unchecked += not all(r.marks_checked for r in res)
        ch = [c for r in res for c in r.changes]
        fams = {family(c) for c in ch}
        role = v["tamper_class"] if v["group"] in GROUPS else "honest"
        for fam in ("seal", "mark", "any"):
            flagged = bool(ch) if fam == "any" else fam in fams
            for k in (f"{fam}:{role}", f"{fam}:{role}:{key[1]}"):
                cells[k][0] += flagged
                cells[k][1] += 1
        if role != "honest" and ch:
            boxes = [(b[0], (b[1] / PAGE_PT[0], b[2] / PAGE_PT[1], b[3] / PAGE_PT[0], b[4] / PAGE_PT[1]))
                     for c in v["changes"] for b in c.get("boxes", [])]
            located[1] += 1
            located[0] += any(c.page == p and _overlap(c.box, bx) for c in ch for p, bx in boxes)
    report["cells"] = {k: rate(*cells[k]) for k in sorted(cells)}
    report["located"] = rate(*located)
    report["copies_not_aligned"] = not_aligned
    report["copies_marks_unchecked"] = unchecked
    (OUT / "results_val.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("seal", {k: seal[k] for k in ("recall", "false_alarm")}, "mark", {k: mark[k] for k in ("recall", "false_alarm")})
    print("chosen", asdict(final), "located", report["located"]["value"], "not aligned", not_aligned, "marks unchecked", unchecked)
    for k, r in report["cells"].items():
        if k.count(":") == 1:
            print(f"  {k:32} {r['k']}/{r['n']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("measure", "evaluate"))
    ap.add_argument("--workers", type=int, default=3)
    a = ap.parse_args(argv)
    return measure(a.workers) if a.cmd == "measure" else evaluate()


if __name__ == "__main__":
    raise SystemExit(main())
