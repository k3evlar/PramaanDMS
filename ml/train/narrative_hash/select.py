"""Choose the train copies whose narrative page is read by OCR for narrative hash training (Phase 12).

Only the train split is used (D119). For each of the 140 train bases, seeded:

- positives (same wording as the original): the untouched version's digital PDF, scan_sim and
  photo_sim; two Phase 10 augmentations of its digital page (recipe variants 0 and 1, from the
  same seed scheme as `ml.data.augment.run`, so variant 0 is the row in the Phase 10 manifest);
  scan_sim and photo_sim of two format-only versions;
- negatives (real wording edits): scan_sim and photo_sim of every narrative wording version
  (negation, modal, sentence added or removed, word swap, reword, punctuation).

Only the pages that hold the narrative are read (page 2 onward: the narrative is on page 2 of
every base document). Writes the augmented JPGs and four OCR item lists for
`analysis/ocr/run_benchmark.py --items`, run inside the worker image.

    python -m ml.train.narrative_hash.select --out data/narrative_hash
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
SEED = 20261112
AUG_SEED = "20261104"  # the Phase 10 run's seed, so variant 0 matches its manifest
AUG_VARIANTS = (0, 1)
FORMAT_VERSIONS = 2
GROUPS = 4
WORDING = ("N_NEGATION", "N_MODAL", "N_SENTENCE_ADD", "N_SENTENCE_REMOVE", "N_SENTENCE_ADD_ENTITY",
           "N_SENTENCE_REMOVE_ENTITY", "N_WORD_SWAP", "N_REWORD", "N_PUNCT")


def _item(v: dict[str, Any], capture: str, page: int, n: int, file: str, sample_id: str) -> dict[str, Any]:
    return {"sample_id": sample_id, "version_id": v["version_id"], "original_id": v["original_id"], "split": v["split"],
            "doc_type": v["doc_type"], "capture": capture, "tamper_class": v["tamper_class"], "page": page,
            "pages_in_doc": n, "file": file}


def narrative_pages(v: dict[str, Any], capture: str) -> list[tuple[int, str]]:
    """(page number, file) of page 2 onward for one capture of a version."""
    photos = v["files"]["photo_sim"]
    n = len(photos)
    if capture == "photo_sim":
        return [(p, photos[p - 1]) for p in range(2, n + 1)]
    return [(p, v["files"][capture]) for p in range(2, n + 1)]


def choose(versions: list[dict[str, Any]], seed: int = SEED) -> dict[str, list[dict[str, Any]]]:
    rng = random.Random(seed)
    by_base: dict[str, list[dict[str, Any]]] = {}
    for v in versions:
        if v["split"] == "train":
            by_base.setdefault(v["original_id"], []).append(v)
    out: dict[str, list[dict[str, Any]]] = {"untouched": [], "format": [], "wording": []}
    for base in sorted(by_base):
        vs = sorted(by_base[base], key=lambda v: v["version_id"])
        out["untouched"] += [v for v in vs if v["tamper_class"] == "NONE"]
        fmt = [v for v in vs if v["group"] == "format"]
        out["format"] += rng.sample(fmt, min(FORMAT_VERSIONS, len(fmt)))
        out["wording"] += [v for v in vs if v["tamper_class"] in WORDING]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "narrative_hash")
    a = ap.parse_args(argv)
    versions = json.loads((a.data / "labels.json").read_text(encoding="utf-8"))["versions"]
    chosen = choose(versions)
    items: list[dict[str, Any]] = []
    aug_dir = a.out / "aug"
    aug_dir.mkdir(parents=True, exist_ok=True)
    for v in chosen["untouched"]:
        n = len(v["files"]["photo_sim"])
        for cap in ("digital", "scan_sim", "photo_sim"):
            for p, f in narrative_pages(v, cap):
                items.append(_item(v, cap, p, n, f, f"{v['version_id']}-{cap}"))
        doc = pdfium.PdfDocument(str(a.data / v["files"]["digital"]))
        try:
            for p in range(2, len(doc) + 1):
                page = np.asarray(doc[p - 1].render(scale=200 / 72).to_pil().convert("RGB")).copy()
                for k in AUG_VARIANTS:
                    name = f"{v['version_id']}_p{p}_a{k}.jpg"
                    path = aug_dir / name
                    if not path.exists():
                        path.write_bytes(encode(apply(page, sample_recipe(seed_for(AUG_SEED, v["version_id"], p, k)))))
                    items.append(_item(v, f"aug{k}", p, n, f"/aug/{name}", f"{v['version_id']}-aug{k}"))
        finally:
            doc.close()
    for kind in ("format", "wording"):
        for v in chosen[kind]:
            n = len(v["files"]["photo_sim"])
            for cap in ("scan_sim", "photo_sim"):
                for p, f in narrative_pages(v, cap):
                    items.append(_item(v, cap, p, n, f, f"{v['version_id']}-{cap}"))
    for g in range(GROUPS):
        part = items[g::GROUPS]
        (a.out / f"items_train_{g}.json").write_text(json.dumps({"items": part}, indent=0) + "\n", encoding="utf-8")
    counts = {k: len(v) for k, v in chosen.items()}
    summary = {"seed": SEED, "versions": counts, "pages": len(items), "groups": GROUPS}
    (a.out / "selection.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
