"""Phase 8 measurement: the verify pipeline on dataset samples, against the labelled verdicts.

For each version of the sample (make_sample.py) and each capture, the same steps as the worker:
1. Identical when the candidate file's SHA-256 equals the original's (digital PDFs only);
2. Not supported when the redaction check (check_redaction.py) found a box on any page;
3. otherwise rules.decide(original's field map, candidate's field map), with the original read
   from the untouched version's digital PDF, exactly as a stored original is read.
Field maps are built from the stored OCR pages (Phase 6 engine, cleaned input), with a
measurement-only key. Repeated versions (D112) are not in the sample.

Reports, per capture and per threshold: the confusion matrix (labelled verdict x result),
Tampered recall (Major and Minor), the false alarm rate on Equivalent copies, the Inconclusive
rate, and per tamper class the results. Localization: for each Tampered result, the share of
labelled changed fields (fields this version compares) that appear in its change list.

Usage: python analysis/verify/evaluate_verify.py --split val [--thresholds 0.5,0.6,...]
Rules and the threshold are tuned on val; test and test_unseen are run once at the end (Phase 27).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from app.legalhash.fields import extract, pages_from_ocr  # noqa: E402
from app.legalhash.ocr_config import LOW_QUALITY  # noqa: E402
from app.verify.rules import decide  # noqa: E402

DATA = ROOT / "dataset_v3"
KEY = b"phase8-evaluation-key-not-a-secret!!"  # measurement only; the app key comes from the env
RUN = "ppocrv5_mobile__clean__side2000"
CAPTURES = ("digital", "scan_sim", "photo_sim")
VERDICTS = ("Identical", "Equivalent", "Tampered", "Inconclusive", "Not supported")


def load_pages(split: str) -> dict[str, list[dict[str, Any]]]:
    files = [ROOT / "analysis" / "fields" / "ocr" / f"pairs_{split}" / f"{RUN}.jsonl.gz"]
    files += sorted((HERE / "ocr").glob(f"{split}_*/{RUN}.jsonl.gz"))
    pages: dict[str, dict[int, dict[str, Any]]] = defaultdict(dict)
    for f in files:
        for line in gzip.open(f, "rt", encoding="utf-8"):
            r = json.loads(line)
            if "meta" not in r and r["ok"]:
                pages[r["sample_id"]][r["page"]] = r["result"]
    return {k: [v[p] for p in sorted(v)] for k, v in pages.items()}


def sha(paths: str | list[str]) -> str | None:
    if isinstance(paths, list):
        return None  # several page images never equal one stored PDF
    return hashlib.sha256((DATA / paths).read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="val")
    ap.add_argument("--thresholds", default="0.5,0.6,0.7,0.75,0.8,0.85,0.9,0.95")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    sample = json.loads((HERE / f"sample_{a.split}.json").read_text(encoding="utf-8"))
    labels = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    import csv
    expected = {r["sample_id"]: r["expected_verdict"]
                for r in csv.DictReader(open(DATA / "labels_eclass.csv", encoding="utf-8"))}
    eclass = {r["version_id"]: r["e_class"] for r in csv.DictReader(open(DATA / "labels_eclass.csv", encoding="utf-8"))}
    red_path = HERE / f"redaction_{a.split}.json"
    red = json.loads(red_path.read_text(encoding="utf-8")) if red_path.exists() else {}
    if not red:
        print("WARNING: no redaction results; redacted copies are compared like any other copy")
    pages = load_pages(a.split)

    versions = sorted({it["version_id"] for it in sample["items"]})
    n_pages = {it["version_id"]: it["pages_in_doc"] for it in sample["items"]}
    base = {labels[v]["original_id"]: v for v in versions if labels[v]["tamper_class"] == "NONE"}
    maps: dict[str, dict[str, Any]] = {}
    missing = []
    for v in versions:
        for cap in CAPTURES:
            sid = f"{v}-{cap}"
            got = pages.get(sid, [])
            if len(got) != n_pages[v]:
                missing.append(sid)
                continue
            maps[sid] = extract(pages_from_ocr({"pages": got}), KEY, labels[v]["doc_type"])
    low = {sid: frozenset(p["page"] for p in got if p["quality"] == LOW_QUALITY) for sid, got in pages.items()}

    thresholds = [float(x) for x in a.thresholds.split(",")]
    report: dict[str, Any] = {"split": a.split, "versions": len(versions), "missing_ocr": missing, "by_threshold": {}}
    for t in thresholds:
        res: dict[str, Any] = {}
        for cap in CAPTURES:
            conf = Counter()
            per_class: dict[str, Counter] = defaultdict(Counter)
            per_group: dict[str, Counter] = defaultdict(Counter)
            loc_n = loc_hit = 0
            for v in versions:
                sid = f"{v}-{cap}"
                lab = labels[v]
                orig_sid = f"{base[lab['original_id']]}-digital"
                if sid not in maps or orig_sid not in maps:
                    continue
                exp = expected[sid]
                if cap == "digital" and sha(lab["files"]["digital"]) == sha(labels[base[lab["original_id"]]]["files"]["digital"]):
                    got, out = "Identical", None
                elif sid in red and any(n > 0 for n in red[sid]["pages"].values()):
                    got, out = "Not supported", None
                else:
                    out = decide(maps[orig_sid], maps[sid], original_pages=n_pages[base[lab["original_id"]]],
                                 candidate_pages=n_pages[v], min_conf=t, original_low_pages=low.get(orig_sid, frozenset()),
                                 candidate_low_pages=low.get(sid, frozenset()))
                    got = out.verdict
                conf[(exp, got)] += 1
                per_class[f"{eclass[v]} {lab['tamper_class']}"][got] += 1
                if exp == "Tampered":
                    per_group[lab["group"]]["n"] += 1
                    per_group[lab["group"]][got] += 1
                if got == "Tampered" and exp == "Tampered" and out is not None:
                    keys = {c["key"] for c in out.changes}
                    labelled = {c["key"] for c in lab["changes"] if c["kind"] == "field_changed"}
                    loc_n += len(labelled)
                    loc_hit += len(labelled & keys)
            tot = lambda e: sum(n for (x, _), n in conf.items() if x == e)  # noqa: E731
            eq = tot("Equivalent")
            res[cap] = {
                "n": sum(conf.values()),
                "confusion": {f"{e} -> {g}": n for (e, g), n in sorted(conf.items())},
                "tampered_recall": round(conf[("Tampered", "Tampered")] / max(1, tot("Tampered")), 4),
                "tampered_n": tot("Tampered"),
                "false_alarm_on_equivalent": round(conf[("Equivalent", "Tampered")] / max(1, eq), 4),
                "inconclusive_on_equivalent": round(conf[("Equivalent", "Inconclusive")] / max(1, eq), 4),
                "equivalent_n": eq,
                "field_localization": round(loc_hit / max(1, loc_n), 4), "field_localization_n": loc_n,
                "tampered_by_group": {k: dict(c) for k, c in sorted(per_group.items())},
                "per_class": {k: dict(c) for k, c in sorted(per_class.items())},
            }
        report["by_threshold"][str(t)] = res
    out_path = a.out or HERE / "results" / f"verify_{a.split}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print("missing OCR:", len(missing))
    print(f"{'min_conf':>8} {'capture':>10} {'n':>4} {'T recall':>9} {'FA on Eq':>9} {'Inc on Eq':>9} {'loc':>6}")
    for t, res in report["by_threshold"].items():
        for cap, r in res.items():
            print(f"{t:>8} {cap:>10} {r['n']:>4} {r['tampered_recall']:>9} {r['false_alarm_on_equivalent']:>9} "
                  f"{r['inconclusive_on_equivalent']:>9} {r['field_localization']:>6}")


if __name__ == "__main__":
    main()
