"""Run the augmentation pipeline over a dataset (Phase 10).

For every version's digital PDF, every page (rendered at 200 dpi, as the dataset's captures),
and every variant, a recipe is drawn from seed_for(seed, version, page, variant), applied and
encoded. One manifest row per image: the recipe, its SHA-256 and where it came from. With
--write the JPEGs are kept under OUT/files/<split>/<version_id>/; without it only the hashes
are computed, which is how the full-dataset reproducibility run is checked (two runs, same
manifest). A stopped run resumes from OUT/rows.jsonl when started again with the same settings.

Every split is augmented and each row keeps its split: training uses only rows with split
"train"; the others are for robustness checks on val and test (D119).

    python -m ml.data.augment.run --data dataset_v3 --out <dir> [--variants 1] [--seed 20261104]
           [--split train] [--limit N] [--write] [--workers 11]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import numpy as np
import pypdfium2 as pdfium

from .ops import output_size
from .pipeline import AUGMENT_VERSION, added_marks, apply, encode, sample_recipe, seed_for

DPI = 200
FIELDS = ["aug_id", "version_id", "original_id", "split", "tamper_class", "page", "variant", "kind", "ops",
          "width", "height", "sha256", "bytes", "added_marks", "recipe"]


def _job(job: dict[str, Any]) -> list[dict[str, Any]]:
    doc = pdfium.PdfDocument(job["pdf"])
    rows = []
    try:
        for i in range(len(doc)):
            page = np.asarray(doc[i].render(scale=DPI / 72).to_pil().convert("RGB")).copy()
            for k in range(job["variants"]):
                recipe = sample_recipe(seed_for(job["seed"], job["version_id"], i + 1, k))
                data = encode(apply(page, recipe))
                aug_id = f"{job['version_id']}_p{i + 1}_a{k}"
                if job["write"]:
                    out = Path(job["out"]) / "files" / job["split"] / job["version_id"] / f"{aug_id}.jpg"
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_bytes(data)
                h, w = page.shape[:2]
                size = (w, h)
                for o in recipe["ops"]:
                    size = output_size(o["op"], o["params"], size)
                rows.append({"aug_id": aug_id, "version_id": job["version_id"], "original_id": job["original_id"],
                             "split": job["split"], "tamper_class": job["tamper_class"], "page": i + 1, "variant": k,
                             "kind": recipe["kind"], "ops": "+".join(o["op"] for o in recipe["ops"]),
                             "width": size[0], "height": size[1], "sha256": hashlib.sha256(data).hexdigest(),
                             "bytes": len(data), "added_marks": json.dumps(added_marks(recipe, (w, h))),
                             "recipe": json.dumps(recipe, separators=(",", ":"))})
    finally:
        doc.close()
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=Path("dataset_v3"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--variants", type=int, default=1)
    ap.add_argument("--seed", default="20261104")
    ap.add_argument("--split", choices=["train", "val", "test", "test_unseen"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--write", action="store_true", help="keep the JPEG files, not only their hashes")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    a = ap.parse_args(argv)

    versions = json.loads((a.data / "labels.json").read_text(encoding="utf-8"))["versions"]
    versions = [v for v in versions if not a.split or v["split"] == a.split][: a.limit]
    jobs = [{"pdf": str(a.data / v["files"]["digital"]), "version_id": v["version_id"], "original_id": v["original_id"],
             "split": v["split"], "tamper_class": v["tamper_class"], "variants": a.variants, "seed": a.seed,
             "write": a.write, "out": str(a.out)} for v in versions]
    missing = [j["pdf"] for j in jobs if not Path(j["pdf"]).exists()]
    if missing:
        print(f"{len(missing)} digital PDFs are missing, for example {missing[0]}; rebuild the dataset first", file=sys.stderr)
        return 2
    a.out.mkdir(parents=True, exist_ok=True)
    # Resumable: each finished version is appended to rows.jsonl at once, so a stopped run goes on
    # where it stopped. The settings are kept beside it and must match to resume.
    settings = {"augment_version": AUGMENT_VERSION, "seed": a.seed, "variants": a.variants, "split": a.split or "all",
                "limit": a.limit}
    run_file, parts = a.out / "run.json", a.out / "rows.jsonl"
    if run_file.exists() and json.loads(run_file.read_text(encoding="utf-8")) != settings:
        print(f"{a.out} holds a run with other settings; use another --out", file=sys.stderr)
        return 2
    run_file.write_text(json.dumps(settings) + "\n", encoding="utf-8")
    done: dict[str, list[dict[str, Any]]] = {}
    if parts.exists():
        for line in parts.read_text(encoding="utf-8").splitlines():
            try:
                item = json.loads(line)
            except json.JSONDecodeError:
                break  # a line cut short when the run stopped; that version is done again
            done[item["version_id"]] = item["rows"]
        parts.write_text("".join(json.dumps({"version_id": k, "rows": v}) + "\n" for k, v in done.items()), encoding="utf-8")
    todo = [j for j in jobs if j["version_id"] not in done]
    print(f"{len(done)} versions already done, {len(todo)} to go", flush=True)
    t0 = time.time()
    with ProcessPoolExecutor(a.workers) as ex, open(parts, "a", encoding="utf-8") as fh:
        futures = {ex.submit(_job, j): j["version_id"] for j in todo}
        for n, fut in enumerate(as_completed(futures), 1):
            vid = futures[fut]
            done[vid] = fut.result()
            fh.write(json.dumps({"version_id": vid, "rows": done[vid]}) + "\n")
            fh.flush()
            if n % 250 == 0:
                print(f"{n} of {len(todo)} versions, {time.time() - t0:.0f} s", flush=True)
    rows: list[dict[str, Any]] = [r for j in jobs for r in done[j["version_id"]]]
    rows.sort(key=lambda r: r["aug_id"])
    with open(a.out / "manifest.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    digest = hashlib.sha256((a.out / "manifest.csv").read_bytes()).hexdigest()
    summary = {**settings, "versions": len(jobs), "images": len(rows), "manifest_sha256": digest,
               "seconds_this_session": round(time.time() - t0)}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
