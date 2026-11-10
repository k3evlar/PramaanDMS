"""Write the baseline tables into docs/RESULTS.md from the results JSON (Phase 11).

Every number in the tables comes from analysis/baselines/results/baselines_<set>.json, made by
`run evaluate`; nothing is typed by hand. The tables sit between marker comments
(`<!-- baselines:<name>:start -->` and `end`), so a re-run replaces them in place.

    python -m ml.eval.baselines.report
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from .data import ROOT
from .methods import SIX

# The six baselines, then ppdeep: a second ssdeep implementation shown for comparison (D124).
SHOWN = (*SIX, "ppdeep")

RESULTS = ROOT / "analysis" / "baselines" / "results"
DOC = ROOT / "docs" / "RESULTS.md"
VERIFY = ROOT / "analysis" / "verify" / "results" / "verify_val.json"
CAPS = ("all", "digital", "scan_sim", "photo_sim")
FILE_BASELINES = ("sha256", "ssdeep", "tlsh", "phash", "ppdeep")  # the ones that need no OCR, run on all of val


def cell(r: dict[str, Any]) -> str:
    if r["value"] is None:
        return "n/a"
    return f"{r['value']:.3f} ({r['k']} of {r['n']})"


def thr(t: Any, cap: str) -> str:
    if isinstance(t, dict):
        t = t.get(cap)
    if t is None:
        return "-"
    return f"{t:.3g}"


def ms(lat: dict[str, Any] | None, key: str = "median") -> str:
    return "n/a" if not lat else f"{lat[key] * 1000:.1f}"


def main_table(rep: dict[str, Any], point: str, caps: tuple[str, ...] = CAPS, names: tuple[str, ...] = SHOWN) -> str:
    rows = ["| Baseline | Capture | Threshold | Tampered caught | Major caught | Minor caught | False alarm on Equivalent | Inconclusive |",
            "|---|---|---|---|---|---|---|---|"]
    for name in names:
        e = rep["baselines"].get(name)
        if e is None:
            if name in SIX:
                rows.append(f"| {name} | all | not run yet | | | | | |")
            continue
        op = point if point in e["operating_points"] else "exact"
        r = e["operating_points"][op]
        for cap in caps:
            m = r["metrics"][cap]
            rows.append(f"| {name}{' (exact)' if op == 'exact' and point != 'exact' else ''} | {cap} | {thr(r['threshold'], cap)} | "
                        f"{cell(m['tampered_recall'])} | {cell(m['major_recall'])} | {cell(m['minor_recall'])} | "
                        f"{cell(m['false_alarm_on_equivalent'])} | {cell(m['inconclusive_rate'])} |")
    return "\n".join(rows)


def verify_rows() -> str:
    """Verify v1 at min_conf 0.80 on the same 167 versions (Phase 8, analysis/verify/results)."""
    if not VERIFY.exists():
        return "verify v1 results not found"
    v = json.loads(VERIFY.read_text(encoding="utf-8"))["by_threshold"]["0.8"]
    rows = ["| Method | Capture | Tampered caught | False alarm on Equivalent | Inconclusive on Equivalent |",
            "|---|---|---|---|---|"]
    for cap in ("digital", "scan_sim", "photo_sim"):
        r = v[cap]
        rows.append(f"| verify v1 (Phase 8, min_conf 0.80) | {cap} | {r['tampered_recall']:.3f} (of {r['tampered_n']}) | "
                    f"{r['false_alarm_on_equivalent']:.3f} (of {r['equivalent_n']}) | {r['inconclusive_on_equivalent']:.3f} |")
    return "\n".join(rows)


def auc_table(rep: dict[str, Any]) -> str:
    rows = ["| Baseline | all | digital | scan_sim | photo_sim |", "|---|---|---|---|---|"]
    for name in SHOWN:
        e = rep["baselines"].get(name)
        if e is None or name == "sha256":
            continue
        by = e.get("auc_tune_by_capture", {})
        f = lambda x: "n/a" if x is None else f"{x:.3f}"  # noqa: E731
        rows.append(f"| {name} | {f(e['auc_tune'])} | {f(by.get('digital'))} | {f(by.get('scan_sim'))} | {f(by.get('photo_sim'))} |")
    return "\n".join(rows)


def group_table(rep: dict[str, Any], point: str = "balanced") -> str:
    names = [n for n in SHOWN if n in rep["baselines"]]
    groups = sorted({g for n in names for g in rep["baselines"][n]["operating_points"].get(
        point if point in rep["baselines"][n]["operating_points"] else "exact")["tampered_by_group"]})
    rows = ["| Kind of change | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for g in groups:
        out = []
        for n in names:
            ops = rep["baselines"][n]["operating_points"]
            c = ops[point if point in ops else "exact"]["tampered_by_group"].get(g, {}).get("all")
            out.append("n/a" if not c else f"{c['k']} of {c['n']}")
        rows.append(f"| {g} | " + " | ".join(out) + " |")
    return "\n".join(rows)


def latency_table(rep: dict[str, Any]) -> str:
    rows = ["| Baseline | Workers | Median ms per page | 95th percentile ms per page | With OCR: median s per page |",
            "|---|---|---|---|---|"]
    for name in SHOWN:
        e = rep["baselines"].get(name)
        if e is None:
            continue
        op = next(iter(e["operating_points"].values()))
        lat = op["metrics"]["all"]["latency"]["per_page_s"]
        ocr = op.get("latency_with_ocr", {}).get("all", {}).get("per_page_s")
        rows.append(f"| {name} | {e['score_runs']['eval']['workers']} | {ms(lat)} | {ms(lat, 'p95')} | "
                    f"{'-' if not ocr else f'{ocr['median']:.2f}'} |")
    return "\n".join(rows)


def runs_table(rep: dict[str, Any]) -> str:
    rows = ["| Baseline | Python | Platform | Libraries | git commit | Wall time (s) |", "|---|---|---|---|---|---|"]
    for name in SHOWN:
        e = rep["baselines"].get(name)
        if e is None:
            continue
        m = e["score_runs"]["eval"]
        libs = ", ".join(f"{k} {v}" for k, v in m["libraries"].items()) or "standard library"
        rows.append(f"| {name} | {m['python']} | {m['platform']} | {libs} | {str(m['git_commit'])[:10]} | {m['wall_seconds']} |")
    return "\n".join(rows)


def blocks() -> dict[str, str]:
    out: dict[str, str] = {}
    sample = RESULTS / "baselines_val_sample.json"
    if sample.exists():
        rep = json.loads(sample.read_text(encoding="utf-8"))
        out["sample_balanced"] = main_table(rep, "balanced")
        out["sample_capped"] = main_table(rep, "capped", ("all",))
        out["sample_per_capture"] = main_table(rep, "per_capture")
        out["sample_auc"] = auc_table(rep)
        out["sample_groups"] = group_table(rep)
        out["sample_latency"] = latency_table(rep)
        out["sample_runs"] = runs_table(rep)
        out["verify_v1"] = verify_rows()
        out["sample_meta"] = (f"Dataset `{rep['dataset']}`, dataset hash `{rep['dataset_hash']}`, val split hash "
                              f"`{rep['split_hashes']['val']}`. Results file `analysis/baselines/results/baselines_val_sample.json` "
                              f"(made {rep['made']}).")
    full = RESULTS / "baselines_val.json"
    if full.exists():
        rep = json.loads(full.read_text(encoding="utf-8"))
        out["val_balanced"] = main_table(rep, "balanced", names=FILE_BASELINES)
        out["val_auc"] = auc_table(rep)
    return out


def main() -> int:
    text = DOC.read_text(encoding="utf-8")
    found = 0
    for name, body in blocks().items():
        pat = re.compile(rf"(<!-- baselines:{name}:start -->)\n.*?(<!-- baselines:{name}:end -->)", re.S)
        if not pat.search(text):
            print(f"marker for {name} not in {DOC.name}", file=sys.stderr)
            continue
        text = pat.sub(lambda mt, b=body: f"{mt.group(1)}\n{b}\n{mt.group(2)}", text)
        found += 1
    DOC.write_text(text, encoding="utf-8", newline="\n")
    print(f"{found} tables written to {DOC}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
