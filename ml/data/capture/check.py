"""Check the capture set (Phase 10): every capture matched to a source, files unchanged, val and
test only, tags from the fixed words, and the counts against the exit target.

    python -m ml.data.capture.check --set data/capture_v1 [--data dataset_v3] [--target 400]

Exit code 0 when no problem is found (a count below the target is reported, not an error),
1 when there is a problem.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from .tags import ANGLES, CONDITIONS, EVAL_SPLITS, LIGHTS


def check(set_dir: Path, data_dir: Path, target: int = 400) -> dict[str, Any]:
    versions = {v["version_id"]: v for v in json.loads((data_dir / "labels.json").read_text(encoding="utf-8"))["versions"]}
    rows = list(csv.DictReader(open(set_dir / "manifest.csv", encoding="utf-8")))
    problems: list[str] = []
    for r in rows:
        cid = r["capture_id"]
        v = versions.get(r["version_id"])
        if v is None:
            problems.append(f"{cid}: version {r['version_id']} is not in the dataset")
            continue
        if r["split"] not in EVAL_SPLITS or v["split"] != r["split"]:
            problems.append(f"{cid}: split {r['split']} (dataset says {v['split']}); captures are for val and test only")
        if r["match"] not in ("qr", "manual"):
            problems.append(f"{cid}: not matched to a source")
        f = set_dir / r["file"]
        if not f.exists():
            problems.append(f"{cid}: file {r['file']} is missing")
        elif hashlib.sha256(f.read_bytes()).hexdigest() != r["sha256"]:
            problems.append(f"{cid}: file {r['file']} does not match its recorded SHA-256")
        if r["light"] not in LIGHTS or r["angle"] not in ANGLES:
            problems.append(f"{cid}: light or angle not in the fixed words")
        bad = [c for c in r["conditions"].split(";") if c and c not in CONDITIONS]
        if bad:
            problems.append(f"{cid}: unknown condition {bad[0]}")
    dup = [k for k, n in Counter(r["source_sha256"] for r in rows).items() if n > 1]
    problems += [f"file {d[:12]} ingested twice" for d in dup]
    copies: dict[str, set[int]] = {}
    need: dict[str, int] = {}
    for r in rows:
        copies.setdefault(r["copy_id"], set()).add(int(r["page"]))
        need[r["copy_id"]] = int(r["pages_in_version"])
    incomplete = sorted(c for c, pages in copies.items() if len(pages) < need[c])
    conds = Counter(c for r in rows for c in r["conditions"].split(";") if c)
    return {"captures": len(rows), "target": target, "target_met": len(rows) >= target, "copies": len(copies),
            "incomplete_copies": len(incomplete), "devices": len({r["device"] for r in rows}),
            "by_light": dict(Counter(r["light"] for r in rows)), "by_angle": dict(Counter(r["angle"] for r in rows)),
            "by_condition": dict(conds), "by_split": dict(Counter(r["split"] for r in rows)),
            "by_match": dict(Counter(r["match"] for r in rows)), "problems": problems}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", type=Path, default=Path("data/capture_v1"))
    ap.add_argument("--data", type=Path, default=Path("dataset_v3"))
    ap.add_argument("--target", type=int, default=400)
    a = ap.parse_args(argv)
    out = check(a.set, a.data, a.target)
    print(json.dumps(out, indent=1))
    return 1 if out["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
