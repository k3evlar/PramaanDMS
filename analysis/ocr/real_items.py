"""Benchmark items for the real phone photos in `real_capture_set/` (Phase 6 step 6, reused in Phase 10).

Only rows of manifest.csv whose photo file exists in `photos/` are used, so the set can be
scored while it is still being shot. Capture is `real_C1`, `real_C2` and so on (by condition).
"""
from __future__ import annotations

import csv
from pathlib import Path


def real_items(real_dir: Path, labels: dict) -> list[dict]:
    pdfs = {v["version_id"]: v["files"]["digital"] for v in labels["versions"]}
    items = []
    with open(real_dir / "manifest.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            photo = real_dir / "photos" / r["photo_file"]
            if not photo.is_file():
                continue
            items.append({"sample_id": photo.stem, "version_id": r["version_id"], "split": r["split"],
                          "doc_type": r["doc_type"], "capture": f"real_{r['condition']}", "e_class": r["e_class"],
                          "page": int(r["page"]), "phone": r["phone"], "file": str(photo.resolve()),
                          "digital_pdf": pdfs[r["version_id"]]})
    return items
