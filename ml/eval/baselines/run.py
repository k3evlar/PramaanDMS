"""Run the baselines and build their results (Phase 11).

Two steps, so each environment runs only the baselines it has libraries for:

    score     every copy of a set against its stored original: one distance and its timing per
              copy, written to analysis/baselines/scores/<set>/<baseline>.jsonl (first line: how
              it was run: libraries, dataset hash, git commit, workers).
    evaluate  thresholds tuned on the --tune set, applied to the --eval set, metrics per capture
              (ml/eval/metrics.py), written to analysis/baselines/results/baselines_<eval>.json.

    python -m ml.eval.baselines.run score --set val_sample --baselines sha256,ppdeep,phash,ocr_diff,embed_cosine
    python -m ml.eval.baselines.run score --set val_sample --baselines tlsh,ssdeep       (eval container)
    python -m ml.eval.baselines.run evaluate --tune val_sample --eval val_sample

Latency is the time to fingerprint the candidate copy and compare it (the original's
fingerprint is stored ahead, as in the system). For the two OCR baselines the stored OCR time
of the copy's pages is reported next to it, because they cannot run without OCR. Latency is
only meaningful from a run with --workers 1.

Test sets (test_sample, test, test_unseen...) are refused until Phase 27 unless
--phase27 is given (BUILD_PLAN Definition of done, D119).
"""

from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from ..metrics import Outcome, auc, by_condition, choose_threshold, summarize, sweep
from .data import CAPTURES, DATA, OCR_RUN, ROOT, TEST_SETS, Copy, dataset_info, load_ocr, load_set, ocr_seconds, ocr_text, split_of
from .methods import BASELINES, SIX

SCORES = ROOT / "analysis" / "baselines" / "scores"
RESULTS = ROOT / "analysis" / "baselines" / "results"
FALSE_ALARM_CAP = 0.05


def git_commit(root: Path = ROOT) -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True,
                              timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        head = root / ".git" / "HEAD"
        if not head.exists():
            return None
        ref = head.read_text(encoding="utf-8").strip()
        if ref.startswith("ref: "):
            p = root / ".git" / ref[5:]
            return p.read_text(encoding="utf-8").strip() if p.exists() else None
        return ref


def lib_versions(names: tuple[str, ...]) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    for n in names:
        try:
            out[n] = metadata.version(n)
        except metadata.PackageNotFoundError:
            out[n] = None
    return out


def _input(c: Copy, reads: str, data: Path, ocr: dict[str, list[dict[str, Any]]]) -> Any:
    if reads == "files":
        return [data / f for f in c.files]
    return ocr_text(ocr[c.copy_id])


def _score_one(job: tuple[str, Copy, Any, str]) -> dict[str, Any]:
    name, c, orig_fp, data = job
    b = BASELINES[name]
    t0 = time.perf_counter()
    fp = b.fingerprint(_input(c, b.reads, Path(data), {}))
    d = b.distance(orig_fp, fp)
    return {"copy_id": c.copy_id, "distance": d, "seconds": round(time.perf_counter() - t0, 6), "pages": c.pages}


def score(set_name: str, names: list[str], data: Path, workers: int, out_root: Path, phase27: bool) -> int:
    if set_name in TEST_SETS and not phase27:
        print(f"{set_name} stays untouched until Phase 27 (D119); add --phase27 only for that final run", file=sys.stderr)
        return 2
    copies, originals = load_set(set_name, data)
    split = split_of(set_name)
    ocr: dict[str, list[dict[str, Any]]] = {}
    for name in names:
        b = BASELINES[name]
        if b.reads == "ocr" and not ocr:
            ocr = load_ocr(split)
            short = [c.copy_id for c in [*copies, *originals.values()] if len(ocr.get(c.copy_id, [])) != c.pages]
            if short:
                print(f"{len(short)} copies have no complete OCR, for example {short[0]}; OCR them first", file=sys.stderr)
                return 2
        started = datetime.now(UTC).isoformat(timespec="seconds")
        t_all = time.perf_counter()
        orig_fp = {oid: b.fingerprint(_input(o, b.reads, data, ocr)) for oid, o in originals.items()}
        rows: list[dict[str, Any]] = []
        if b.reads == "files" and workers > 1:
            jobs = [(name, c, orig_fp[c.original_id], str(data)) for c in copies]
            with ProcessPoolExecutor(workers) as ex:
                rows = list(ex.map(_score_one, jobs, chunksize=8))
        else:
            for c in copies:
                t0 = time.perf_counter()
                fp = b.fingerprint(_input(c, b.reads, data, ocr))
                d = b.distance(orig_fp[c.original_id], fp)
                row = {"copy_id": c.copy_id, "distance": d, "seconds": round(time.perf_counter() - t0, 6),
                       "pages": c.pages}
                if b.reads == "ocr":
                    row["ocr_seconds"] = round(ocr_seconds(ocr[c.copy_id]), 3)
                rows.append(row)
        meta: dict[str, Any] = {
            "baseline": name, "set": set_name, "split": split, "copies": len(copies), "originals": len(originals),
            "workers": workers if b.reads == "files" else 1, "started": started,
            "wall_seconds": round(time.perf_counter() - t_all, 1), "git_commit": git_commit(),
            "python": platform.python_version(), "platform": platform.platform(), "machine": platform.machine(),
            "libraries": lib_versions(b.libraries), **dataset_info(data),
            "command": " ".join(["python -m ml.eval.baselines.run", *sys.argv[1:]]),
        }
        if b.reads == "ocr":
            meta["ocr_run"] = OCR_RUN
        if name == "embed_cosine":
            from .embed import default_embedder

            meta["model"] = default_embedder().info
        out = out_root / set_name / f"{name}.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"meta": meta}) + "\n")
            for r in rows:
                f.write(json.dumps(r) + "\n")
        none = sum(r["distance"] is None for r in rows)
        print(f"{name}: {len(rows)} copies in {meta['wall_seconds']} s, {none} without a fingerprint -> {out}", flush=True)
    return 0


def read_scores(path: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    meta = json.loads(lines[0])["meta"]
    return meta, {r["copy_id"]: r for r in map(json.loads, lines[1:])}


def predict(name: str, d: float | None, threshold: float | None) -> str:
    if d is None:
        return "Inconclusive"
    if name == "sha256":
        return "Identical" if d == 0 else "Tampered"
    assert threshold is not None
    return "Tampered" if d > threshold else "Equivalent"


Threshold = float | dict[str, float] | None  # one for every copy, or one per capture


def outcomes(name: str, copies: list[Copy], rows: dict[str, dict[str, Any]], threshold: Threshold,
             with_ocr: bool = False) -> list[Outcome]:
    out = []
    for c in copies:
        r = rows[c.copy_id]
        lat = r["seconds"] + (r.get("ocr_seconds", 0.0) if with_ocr else 0.0)
        t = threshold[c.capture] if isinstance(threshold, dict) else threshold
        out.append(Outcome(c.copy_id, c.expected, c.severity, predict(name, r["distance"], t), c.conditions,
                           lat, c.pages))
    return out


def by_group(items: list[Outcome], copies: list[Copy]) -> dict[str, dict[str, Any]]:
    """Tampered recall per kind of change (labels.json group) and capture."""
    group = {c.copy_id: c.group for c in copies}
    res: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for o in items:
        if o.expected != "Tampered":
            continue
        for cond in ("all", *o.conditions):
            cell = res[group[o.item_id]][cond]
            cell[0] += o.predicted == "Tampered"
            cell[1] += 1
    return {g: {c: {"k": k, "n": n} for c, (k, n) in sorted(v.items())} for g, v in sorted(res.items())}


def evaluate(tune: str, eval_set: str, names: list[str], data: Path, scores_root: Path, out_root: Path,
             phase27: bool) -> int:
    if eval_set in TEST_SETS and not phase27:
        print(f"{eval_set} stays untouched until Phase 27 (D119); add --phase27 only for that final run", file=sys.stderr)
        return 2
    if tune in TEST_SETS:
        print("thresholds are tuned on validation only", file=sys.stderr)
        return 2
    tune_copies, _ = load_set(tune, data)
    eval_copies, _ = load_set(eval_set, data)
    report: dict[str, Any] = {"tune_set": tune, "eval_set": eval_set, "made": datetime.now(UTC).isoformat(timespec="seconds"),
                              "git_commit": git_commit(), **dataset_info(data), "false_alarm_cap": FALSE_ALARM_CAP,
                              "baselines": {}}
    missing = []
    for name in names:
        tp, ep = scores_root / tune / f"{name}.jsonl", scores_root / eval_set / f"{name}.jsonl"
        if not tp.exists() or not ep.exists():
            missing.append(name)
            continue
        tmeta, trows = read_scores(tp)
        emeta, erows = read_scores(ep)
        for meta, rows, cps, label in ((tmeta, trows, tune_copies, tune), (emeta, erows, eval_copies, eval_set)):
            lost = [c.copy_id for c in cps if c.copy_id not in rows]
            if lost:
                raise ValueError(f"{name} scores for {label} miss {len(lost)} copies, for example {lost[0]}")
            if meta["dataset_hash"] != report["dataset_hash"]:
                raise ValueError(f"{name} {label} scores were made on another dataset build")
        entry: dict[str, Any] = {"score_runs": {"tune": tmeta, "eval": emeta}}
        scored = [(trows[c.copy_id]["distance"], c.expected) for c in tune_copies if trows[c.copy_id]["distance"] is not None]
        entry["auc_tune"] = auc(scored)
        entry["auc_eval"] = auc([(erows[c.copy_id]["distance"], c.expected) for c in eval_copies
                                 if erows[c.copy_id]["distance"] is not None])
        points: dict[str, Threshold] = {"exact": None}
        if BASELINES[name].tuned:
            pts = sweep(scored)
            # The third point gives the baseline a threshold per capture type, as if the verifier
            # knew how the copy was made: the most generous setting for the baseline.
            per_capture = {cap: choose_threshold(sweep([(trows[c.copy_id]["distance"], c.expected) for c in tune_copies
                                                        if c.capture == cap and trows[c.copy_id]["distance"] is not None]),
                                                 "balanced").threshold for cap in CAPTURES}
            points = {"balanced": choose_threshold(pts, "balanced").threshold,
                      "capped": choose_threshold(pts, "capped", FALSE_ALARM_CAP).threshold,
                      "per_capture": per_capture}
        entry["auc_tune_by_capture"] = {cap: auc([(trows[c.copy_id]["distance"], c.expected) for c in tune_copies
                                                  if c.capture == cap and trows[c.copy_id]["distance"] is not None])
                                        for cap in CAPTURES}
        entry["operating_points"] = {}
        for op, t in points.items():
            items = outcomes(name, eval_copies, erows, t)
            res = {"threshold": t, "metrics": by_condition(items), "tampered_by_group": by_group(items, eval_copies)}
            if BASELINES[name].reads == "ocr":
                res["latency_with_ocr"] = {cap: summarize([o for o in outcomes(name, eval_copies, erows, t, True)
                                                           if cap == "all" or cap in o.conditions])["latency"]
                                           for cap in ("all", "digital", "scan_sim", "photo_sim")}
            entry["operating_points"][op] = res
        report["baselines"][name] = entry
    if missing:
        print(f"no scores yet for: {', '.join(missing)} (run score first)", file=sys.stderr)
    out = out_root / f"baselines_{eval_set}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(table(report))
    print(f"-> {out}")
    return 1 if missing else 0


def _fmt(r: dict[str, Any]) -> str:
    return "n/a" if r["value"] is None else f"{r['value']:.3f}"


def table(report: dict[str, Any]) -> str:
    lines = [f"tune {report['tune_set']}, eval {report['eval_set']}",
             f"{'baseline':<13} {'point':<9} {'threshold':>9} {'capture':<10} {'T recall':>8} {'Major':>6} {'Minor':>6} "
             f"{'FA Eq':>6} {'Inc':>6} {'ms/page':>8}"]
    for name, e in report["baselines"].items():
        for op, r in e["operating_points"].items():
            for cap, m in r["metrics"].items():
                lat = m["latency"]["per_page_s"]
                th = r["threshold"]
                th = th.get(cap) if isinstance(th, dict) else th
                t = "-" if th is None else f"{th:.4g}"
                lines.append(f"{name:<13} {op:<9} {t:>9} {cap:<10} {_fmt(m['tampered_recall']):>8} "
                             f"{_fmt(m['major_recall']):>6} {_fmt(m['minor_recall']):>6} "
                             f"{_fmt(m['false_alarm_on_equivalent']):>6} {_fmt(m['inconclusive_rate']):>6} "
                             f"{(lat['median'] * 1000 if lat else float('nan')):>8.1f}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score")
    s.add_argument("--set", required=True)
    s.add_argument("--baselines", default=",".join(SIX))
    s.add_argument("--workers", type=int, default=1)
    s.add_argument("--data", type=Path, default=DATA)
    s.add_argument("--out", type=Path, default=SCORES)
    s.add_argument("--phase27", action="store_true")
    e = sub.add_parser("evaluate")
    e.add_argument("--tune", default="val_sample")
    e.add_argument("--eval", dest="eval_set", default="val_sample")
    e.add_argument("--baselines", default=",".join((*SIX, "ppdeep")))
    e.add_argument("--data", type=Path, default=DATA)
    e.add_argument("--scores", type=Path, default=SCORES)
    e.add_argument("--out", type=Path, default=RESULTS)
    e.add_argument("--phase27", action="store_true")
    a = ap.parse_args(argv)
    names = [n.strip() for n in a.baselines.split(",") if n.strip()]
    unknown = [n for n in names if n not in BASELINES]
    if unknown:
        ap.error(f"unknown baseline {unknown[0]!r}; use {', '.join(BASELINES)}")
    if a.cmd == "score":
        return score(a.set, names, a.data, a.workers, a.out, a.phase27)
    return evaluate(a.tune, a.eval_set, names, a.data, a.scores, a.out, a.phase27)


if __name__ == "__main__":
    raise SystemExit(main())
