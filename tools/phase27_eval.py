"""Phase 27: the one command that makes the final test-set results (docs/RESULTS.md section 7).

    python tools/phase27_eval.py run         # every step below, in order (hours; see the notes)
    python tools/phase27_eval.py run --from 5   # continue from a step
    python tools/phase27_eval.py tables      # only the tables of section 7 and app/reports/error_rates.json

Run it from the repository root with the project's `.venv`, with `.venv-eval` made (`ml/requirements-eval.txt`) and Docker
running. The test split is run ONCE at the frozen thresholds of the signed registry (D119, D132). If a run is invalid because
of a bug in the evaluation script (not the model), fix the script and run again, and record both commits in RESULTS.md.

Steps
 1. analysis/verify/make_sample.py --split test        the test sample (same method as the val sample)
 2. OCR of the pages not yet read, in the worker image (3 containers, 2 CPUs each), same engine settings as val
 3. the redaction check of the test pages, in the worker image
 4. ml.eval.legal_hash.run measure-v --set test_sample (one worker, so the timings are single-worker)
 5. ml.eval.legal_hash.run final --set val_sample       the same code on val, for the side-by-side
 6. ml.eval.legal_hash.run final --set test_sample --phase27 --timing
 7. baselines: score on the host (.venv-eval) and in the eval container (TLSH, ssdeep), then evaluate with the val thresholds
 8. tables: fill the marked tables of docs/RESULTS.md section 7 and write app/reports/error_rates.json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / ".venv" / "Scripts" / "python.exe"
PYE = ROOT / ".venv-eval" / "Scripts" / "python.exe"
if not PY.exists():  # Linux and macOS
    PY, PYE = ROOT / ".venv" / "bin" / "python", ROOT / ".venv-eval" / "bin" / "python"
DOC = ROOT / "docs" / "RESULTS.md"
LH = ROOT / "analysis" / "legal_hash"
CAPS = ("all", "digital", "scan_sim", "photo_sim")
CAP_NAME = {"all": "all", "digital": "digital", "scan_sim": "scan (simulated)", "photo_sim": "photo (simulated)"}


def sh(cmd: list[str | Path]) -> None:
    print("+", " ".join(str(c) for c in cmd), flush=True)
    subprocess.run([str(c) for c in cmd], cwd=ROOT, check=True)


def docker_ocr() -> None:
    todo = json.loads((ROOT / "analysis" / "verify" / "todo_test.json").read_text(encoding="utf-8"))["items"]
    k = -(-len(todo) // 3)
    names = []
    for i in range(3):
        (ROOT / "analysis" / "verify" / f"todo_test_{i}.json").write_text(
            json.dumps({"items": todo[i * k:(i + 1) * k]}, indent=1) + "\n", encoding="utf-8")
        names.append(f"ocr_test_{i}")
    r = str(ROOT)
    procs = []
    for i, n in enumerate(names):
        subprocess.run(["docker", "rm", "-f", n], capture_output=True, check=False)
        procs.append(subprocess.Popen(["docker", "run", "--rm", "--name", n, "--cpus", "2", "--read-only", "--tmpfs", "/tmp",  # nosec B108 - a path inside the container
                                       "-e", "PYTHONPATH=/srv", "-v", f"{r}/app:/srv/app:ro", "-v", f"{r}/dataset_v3:/data:ro",
                                       "-v", f"{r}/analysis/ocr:/bench:ro", "-v", f"{r}/analysis/verify:/work", "pramaan-worker:dev",
                                       "python", "/bench/run_benchmark.py", "--group", f"test_{i}", "--items", f"/work/todo_test_{i}.json",
                                       "--engines", "ppocrv5_mobile", "--modes", "clean", "--max-side", "2000", "--data", "/data",
                                       "--out", "/work/ocr"], cwd=ROOT))
    for p in procs:
        p.wait()
        if p.returncode:
            raise SystemExit("an OCR container failed")


def docker_redaction() -> None:
    """The redaction check, in 3 parallel containers (every third page each), then the parts are merged."""
    r = str(ROOT)
    base = ["docker", "run", "--rm", "--cpus", "2", "--read-only", "--tmpfs", "/tmp", "-e", "PYTHONPATH=/srv",  # nosec B108
            "-v", f"{r}/app:/srv/app:ro", "-v", f"{r}/dataset_v3:/data:ro", "-v", f"{r}/analysis/verify:/work",
            "-v", f"{r}/analysis/ocr:/bench:ro", "pramaan-worker:dev", "python", "/work/check_redaction.py", "--split", "test"]
    procs = [subprocess.Popen([*base, "--shard", f"{i}/3"], cwd=ROOT) for i in range(3)]
    for p in procs:
        p.wait()
        if p.returncode:
            raise SystemExit("a redaction container failed")
    sh([*base, "--merge", "3"])


def run(start: int) -> int:
    ev = ["-m", "ml.eval.baselines.run"]
    steps = [
        lambda: sh([PY, "analysis/verify/make_sample.py", "--split", "test"]),
        docker_ocr,
        docker_redaction,
        lambda: sh([PY, "-m", "ml.eval.legal_hash.run", "measure-v", "--set", "test_sample", "--phase27", "--workers", "1"]),
        lambda: sh([PY, "-m", "ml.eval.legal_hash.run", "final", "--set", "val_sample"]),
        lambda: sh([PY, "-m", "ml.eval.legal_hash.run", "final", "--set", "test_sample", "--phase27", "--timing"]),
        lambda: (sh([PYE, *ev, "score", "--set", "test_sample", "--phase27", "--workers", "1", "--baselines",
                     "sha256,ppdeep,phash,ocr_diff,embed_cosine"]),
                 sh(["docker", "compose", "-f", "docker/compose.eval.yml", "run", "--rm", "eval", "score", "--set", "test_sample",
                     "--baselines", "tlsh,ssdeep", "--workers", "1", "--phase27"]),
                 sh([PYE, *ev, "evaluate", "--tune", "val_sample", "--eval", "test_sample", "--phase27"])),
        tables,
    ]
    for i, step in enumerate(steps, 1):
        if i >= start:
            print(f"== step {i}", flush=True)
            step()
    return 0


# ---- tables ------------------------------------------------------------------------------------------------------

def rate(r: dict[str, Any] | None) -> str:
    if not r or r["value"] is None:
        return "n/a"
    lo, hi = r["ci95"]
    return f"{r['value']:.3f} ({r['k']} of {r['n']}; 95% CI {lo:.2f} to {hi:.2f})"


def short(r: dict[str, Any] | None) -> str:
    return "n/a" if not r or r["value"] is None else f"{r['value']:.3f} ({r['k']}/{r['n']})"


def side(key: str, val: dict[str, Any], test: dict[str, Any], f=short) -> str:  # noqa: ANN001
    return f"{f(val[key])} | {f(test[key])}"


def headline(val: dict[str, Any], test: dict[str, Any]) -> str:
    rows = ["| Measure (F+N+V, all captures) | Val sample | Test sample |", "|---|---|---|"]
    for label, key in (("Tampered caught", "tampered_recall"), ("Major caught", "major_recall"), ("Minor caught", "minor_recall"),
                       ("False alarm on Equivalent", "false_alarm_on_equivalent"),
                       ("Inconclusive on Equivalent", "inconclusive_on_equivalent"), ("Inconclusive on every copy", "inconclusive_rate")):
        rows.append(f"| {label} | {side(key, val['overall']['all'], test['overall']['all'], rate)} |")
    return "\n".join(rows)


def per_capture(val: dict[str, Any], test: dict[str, Any]) -> str:
    rows = ["| Capture | Set | Tampered caught | Major | Minor | False alarm on Equivalent | Inconclusive on Equivalent |",
            "|---|---|---|---|---|---|---|"]
    for cap in CAPS:
        for name, rep in (("val", val), ("test", test)):
            m = rep["overall"][cap]
            rows.append(f"| {CAP_NAME[cap]} | {name} | {short(m['tampered_recall'])} | {short(m['major_recall'])} | "
                        f"{short(m['minor_recall'])} | {short(m['false_alarm_on_equivalent'])} | {short(m['inconclusive_on_equivalent'])} |")
    return "\n".join(rows)


def ablation(val: dict[str, Any], test: dict[str, Any]) -> str:
    rows = ["| Parts | Set | Tampered caught | Major | Minor | False alarm on Equivalent | Inconclusive on Equivalent |",
            "|---|---|---|---|---|---|---|"]
    for name in ("F", "N", "V", "FN", "FV", "FNV"):
        for sname, rep in (("val", val), ("test", test)):
            m = rep["ablation"][name]["all"]
            label = "F+N+V" if name == "FNV" else "+".join(name)
            rows.append(f"| {label} | {sname} | {short(m['tampered_recall'])} | {short(m['major_recall'])} | {short(m['minor_recall'])} | "
                        f"{short(m['false_alarm_on_equivalent'])} | {short(m['inconclusive_on_equivalent'])} |")
    return "\n".join(rows)


def by_group(test: dict[str, Any], val: dict[str, Any]) -> str:
    rows = ["| Kind of change (dataset group) | Set | Copies by label and verdict, all captures | Tampered caught: digital | scan (simulated) | photo (simulated) |",
            "|---|---|---|---|---|---|"]
    for g in sorted(set(test["by_group"]) | set(val["by_group"])):
        for sname, rep in (("val", val), ("test", test)):
            e = rep["by_group"].get(g)
            if e is None:
                continue
            conf = ", ".join(f"{k} {n}" for k, n in e["confusion"].items())
            caps = []
            for cap in ("digital", "scan_sim", "photo_sim"):
                c = e["by_capture"].get(cap, {})
                t = sum(n for k, n in c.items() if k.startswith("Tampered ->"))
                caps.append(f"{c.get('Tampered -> Tampered', 0)} of {t}" if t else "-")
            rows.append(f"| {g} | {sname} | {conf} | {caps[0]} | {caps[1]} | {caps[2]} |")
    return "\n".join(rows)


def localisation(val: dict[str, Any], test: dict[str, Any]) -> str:
    rows = ["| Capture | Val sample | Test sample |", "|---|---|---|"]
    for cap in CAPS:
        rows.append(f"| {CAP_NAME[cap]} | {short(val['field_localisation'].get(cap))} | {short(test['field_localisation'].get(cap))} |")
    return "\n".join(rows)


def latency(test: dict[str, Any]) -> str:
    lat = test.get("latency")
    if not lat:
        return "latency not measured"
    rows = ["| Capture | Copies timed | Median s per page, no OCR | 95th percentile | Median s per page with stored OCR time | 95th percentile |",
            "|---|---|---|---|---|---|"]
    for cap in CAPS:
        a, b = lat["stats"][cap]["compute_without_ocr"], lat["stats"][cap]["with_stored_ocr_time"]
        rows.append(f"| {CAP_NAME[cap]} | {a['n_copies']} | {a['median_s_per_page']:.2f} | {a['p95_s_per_page']:.2f} | "
                    f"{b['median_s_per_page']:.2f} | {b['p95_s_per_page']:.2f} |")
    return "\n".join(rows)


def baselines(val_b: dict[str, Any], test_b: dict[str, Any]) -> str:
    rows = ["| Method | Set | Threshold (val, balanced) | Tampered caught | Major | Minor | False alarm on Equivalent | Inconclusive |",
            "|---|---|---|---|---|---|---|---|"]
    for name in ("sha256", "ssdeep", "tlsh", "phash", "ocr_diff", "embed_cosine"):
        for sname, rep in (("val", val_b), ("test", test_b)):
            e = rep["baselines"].get(name)
            if e is None:
                rows.append(f"| {name} | {sname} | not run | | | | | |")
                continue
            ops = e["operating_points"]
            op = ops["balanced"] if "balanced" in ops else ops["exact"]
            m = op["metrics"]["all"]
            t = op["threshold"]
            rows.append(f"| {name} | {sname} | {'-' if t is None else format(t, '.3g')} | {short(m['tampered_recall'])} | "
                        f"{short(m['major_recall'])} | {short(m['minor_recall'])} | {short(m['false_alarm_on_equivalent'])} | "
                        f"{short(m['inconclusive_rate'])} |")
    return "\n".join(rows)


def baselines_capture(test_b: dict[str, Any]) -> str:
    rows = ["| Method | Capture | Tampered caught | False alarm on Equivalent |", "|---|---|---|---|"]
    for name in ("sha256", "ssdeep", "tlsh", "phash", "ocr_diff", "embed_cosine"):
        e = test_b["baselines"].get(name)
        if e is None:
            continue
        ops = e["operating_points"]
        m = (ops["balanced"] if "balanced" in ops else ops["exact"])["metrics"]
        for cap in ("digital", "scan_sim", "photo_sim"):
            rows.append(f"| {name} | {CAP_NAME[cap]} | {short(m[cap]['tampered_recall'])} | {short(m[cap]['false_alarm_on_equivalent'])} |")
    return "\n".join(rows)


def error_rates(val: dict[str, Any], test: dict[str, Any]) -> dict[str, Any]:
    def one(r: dict[str, Any]) -> dict[str, Any]:
        return {"rate": r["value"], "count": r["k"], "of": r["n"]}

    o = test["overall"]
    cap = {"digital": "digital", "scan": "scan_sim", "photo": "photo_sim"}
    return {
        "source": "docs/RESULTS.md section 7 (the full Legal Hash, F+N+V, run once on the test sample at the frozen thresholds)",
        "sample": (f"{test['copies']} test copies made from the synthetic dataset (6 test documents, every version, 3 captures); "
                   f"git commit {test['git_commit'][:10]}, dataset hash {test['dataset_hash'][:12]}"),
        "statement": "Measured on a held-out test sample of synthetic documents with simulated captures (scan and phone photo made by software). "
                     "No real scans or real phone photos were measured.",
        "replaced_by": "This file holds the numbers of the Phase 27 test run. A new run replaces it.",
        "overall": {k: one(o["all"][m]) for k, m in (("tampered_caught", "tampered_recall"), ("major_caught", "major_recall"),
                                                      ("minor_caught", "minor_recall"),
                                                      ("false_alarm_on_equivalent", "false_alarm_on_equivalent"),
                                                      ("inconclusive_on_equivalent", "inconclusive_on_equivalent"))},
        "per_capture": {name: {k: one(o[c][m]) for k, m in (("tampered_caught", "tampered_recall"),
                                                            ("false_alarm_on_equivalent", "false_alarm_on_equivalent"),
                                                            ("inconclusive_on_equivalent", "inconclusive_on_equivalent"))}
                        for name, c in cap.items()},
    }


def fill(text: str, name: str, body: str) -> str:
    pat = re.compile(rf"(<!-- final:{name}:start -->)\n.*?(<!-- final:{name}:end -->)", re.S)
    if not pat.search(text):
        print(f"marker final:{name} not in RESULTS.md", file=sys.stderr)
        return text
    return pat.sub(lambda m: f"{m.group(1)}\n{body}\n{m.group(2)}", text)


def tables() -> int:
    val = json.loads((LH / "final_val_sample.json").read_text(encoding="utf-8"))
    test = json.loads((LH / "final_test_sample.json").read_text(encoding="utf-8"))
    bdir = ROOT / "analysis" / "baselines" / "results"
    val_b = json.loads((bdir / "baselines_val_sample.json").read_text(encoding="utf-8"))
    test_b = json.loads((bdir / "baselines_test_sample.json").read_text(encoding="utf-8"))
    text = DOC.read_text(encoding="utf-8")
    meta = (f"Frozen commit of the run: `{test['git_commit']}`. Dataset `{test['dataset']}`, dataset hash `{test['dataset_hash']}`, "
            f"test split hash `{test['split_hashes']['test']}`. Signed registry file SHA-256 `{test['frozen']['registry_sha256']}`. "
            f"Settings from the signed registry: {json.dumps(test['frozen']['setting'])}. Result files: "
            "`analysis/legal_hash/final_test_sample.json`, `analysis/legal_hash/final_val_sample.json`, "
            "`analysis/baselines/results/baselines_test_sample.json`. Made " + test["made"] + ".")
    for name, body in (("meta", meta), ("headline", headline(val, test)), ("capture", per_capture(val, test)),
                       ("ablation", ablation(val, test)), ("group", by_group(test, val)),
                       ("localisation", localisation(val, test)), ("latency", latency(test)),
                       ("baselines", baselines(val_b, test_b)), ("baselines_capture", baselines_capture(test_b))):
        text = fill(text, name, body)
    DOC.write_text(text, encoding="utf-8", newline="\n")
    (ROOT / "app" / "reports" / "error_rates.json").write_text(json.dumps(error_rates(val, test), indent=2) + "\n", encoding="utf-8",
                                                              newline="\n")
    print("tables written to docs/RESULTS.md and app/reports/error_rates.json")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("run", "tables"))
    ap.add_argument("--from", dest="start", type=int, default=1)
    a = ap.parse_args(argv)
    return tables() if a.cmd == "tables" else run(a.start)


if __name__ == "__main__":
    raise SystemExit(main())
