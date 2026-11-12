"""Choose the train copies whose field page is read by OCR for field tagger training (Phase 13).

Only the train split is used (D119). For each of the 140 train bases, seeded: page 1 (the field
page) of the untouched version's scan_sim and photo_sim and one Phase 10 augmentation (variant 0,
the row in the Phase 10 manifest), of one format-only version's photo_sim, and of two field-edit
versions' photo_sim (other values in the same layout). Page 2 (officer and custody fields) of
many train copies was already read for Phase 12 (data/narrative_hash/ocr).

    python -m ml.train.field_tagger.select --out data/field_tagger
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any

import numpy as np
import pypdfium2 as pdfium

from ml.data.augment.pipeline import apply, encode, sample_recipe, seed_for

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "dataset_v3"
SEED = 20261113
AUG_SEED = "20261104"
GROUPS = 2


def _item(v: dict[str, Any], capture: str, file: str, sample_id: str) -> dict[str, Any]:
    return {"sample_id": sample_id, "version_id": v["version_id"], "original_id": v["original_id"], "split": v["split"],
            "doc_type": v["doc_type"], "capture": capture, "tamper_class": v["tamper_class"], "page": 1,
            "pages_in_doc": len(v["files"]["photo_sim"]), "file": file}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "field_tagger")
    a = ap.parse_args(argv)
    versions = json.loads((a.data / "labels.json").read_text(encoding="utf-8"))["versions"]
    rng = random.Random(SEED)
    by_base: dict[str, list[dict[str, Any]]] = {}
    for v in versions:
        if v["split"] == "train":
            by_base.setdefault(v["original_id"], []).append(v)
    items: list[dict[str, Any]] = []
    aug = a.out / "aug"
    aug.mkdir(parents=True, exist_ok=True)
    for base in sorted(by_base):
        vs = sorted(by_base[base], key=lambda v: v["version_id"])
        u = next(v for v in vs if v["tamper_class"] == "NONE")
        items.append(_item(u, "scan_sim", u["files"]["scan_sim"], f"{u['version_id']}-scan_sim"))
        items.append(_item(u, "photo_sim", u["files"]["photo_sim"][0], f"{u['version_id']}-photo_sim"))
        name = f"{u['version_id']}_p1_a0.jpg"
        if not (aug / name).exists():
            doc = pdfium.PdfDocument(str(a.data / u["files"]["digital"]))
            try:
                page = np.asarray(doc[0].render(scale=200 / 72).to_pil().convert("RGB")).copy()
            finally:
                doc.close()
            (aug / name).write_bytes(encode(apply(page, sample_recipe(seed_for(AUG_SEED, u["version_id"], 1, 0)))))
        items.append(_item(u, "aug0", f"/aug/{name}", f"{u['version_id']}-aug0"))
        fmt = rng.choice([v for v in vs if v["group"] == "format"])
        items.append(_item(fmt, "photo_sim", fmt["files"]["photo_sim"][0], f"{fmt['version_id']}-photo_sim"))
        fields = [v for v in vs if v["group"] == "field"]
        for v in rng.sample(fields, min(2, len(fields))):
            items.append(_item(v, "photo_sim", v["files"]["photo_sim"][0], f"{v['version_id']}-photo_sim"))
    for g in range(GROUPS):
        (a.out / f"items_p1_{g}.json").write_text(json.dumps({"items": items[g::GROUPS]}, indent=0) + "\n", encoding="utf-8")
    summary = {"seed": SEED, "pages": len(items), "groups": GROUPS}
    (a.out / "selection.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
