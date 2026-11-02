"""List the dataset versions that evaluation must skip because they repeat another version.

Usage (from the repo root):
    .venv/Scripts/python -m ml.data.eval_exclusions --data dataset_v3 --out ml/data/eval_exclude_v3.csv

It only reads the dataset (D112). Two versions are duplicates when their digital PDFs are
byte-identical. Within a group the version with the smallest version_id is kept; every other
version is listed, and evaluation drops all of its rows (digital and every capture), so each
piece of content is counted once. Exit code 0 when the list is written, 1 when a duplicate
group has different labels (that would be a labelling error, not a repeat), 2 when the input
cannot be read.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from collections import defaultdict
from pathlib import Path

# Labels that must agree inside a group for the repeat to be harmless.
SAME = ("original_id", "tamper_class", "field_changed", "severity", "expected_verdict", "split")
COLUMNS = ["version_id", "kept_version_id", "e_class", "tamper_class", "split", "digital_sha256"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def find_repeats(data: Path) -> tuple[list[dict[str, str]], list[str]]:
    """Return (rows to write, problems). A problem is a group whose labels disagree."""
    with open(data / "labels_eclass.csv", newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["capture_type"] == "digital"]
    groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        groups[sha256(data / r["files"])].append(r)
    out: list[dict[str, str]] = []
    problems: list[str] = []
    for digest, group in sorted(groups.items()):
        if len(group) < 2:
            continue
        group.sort(key=lambda r: r["version_id"])
        kept = group[0]
        for r in group[1:]:
            diff = [k for k in SAME if r[k] != kept[k]]
            if diff:
                problems.append(f"{r['version_id']} repeats {kept['version_id']} but differs in {', '.join(diff)}")
            out.append({"version_id": r["version_id"], "kept_version_id": kept["version_id"],
                        "e_class": r.get("e_class", ""), "tamper_class": r["tamper_class"],
                        "split": r["split"], "digital_sha256": digest})
    out.sort(key=lambda r: r["version_id"])
    return out, problems


def load_excluded(path: Path) -> frozenset[str]:
    """Version IDs to drop from evaluation, read from a list written by this module."""
    with open(path, newline="", encoding="utf-8") as f:
        return frozenset(r["version_id"] for r in csv.DictReader(f))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        repeats, problems = find_repeats(args.data)
    except (OSError, KeyError) as e:
        print(f"cannot read the dataset: {e}", file=sys.stderr)
        return 2
    for p in problems:
        print(f"ERROR {p}", file=sys.stderr)
    if problems:
        return 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(repeats)
    by_split: dict[str, int] = defaultdict(int)
    for r in repeats:
        by_split[f"{r['e_class']} {r['split']}"] += 1
    print(f"{len(repeats)} repeated versions written to {args.out}")
    for k in sorted(by_split):
        print(f"  {k}: {by_split[k]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
