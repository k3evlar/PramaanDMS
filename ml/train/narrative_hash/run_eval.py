"""Measure narrative change detection on the val sample (Phase 12).

    .venv-eval/Scripts/python -m ml.train.narrative_hash.run_eval --model baseline
    .venv-eval/Scripts/python -m ml.train.narrative_hash.run_eval --model data/models/narrative_hash/<run>          (PyTorch)
    .venv-eval/Scripts/python -m ml.train.narrative_hash.run_eval --model data/models/narrative_hash/<run>/narrative_hash.onnx

`baseline` is the plain embedding: MuRIL mean-pooled, no training, cosine distance per window
(the Phase 11 embed_cosine method, applied to the same narrative windows). Results go to
analysis/narrative_hash/results/<name>.json.
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from ml.eval.baselines.data import dataset_info
from ml.eval.baselines.run import git_commit

from .evaluate import cosine_dist, dump, hamming_dist, load_views, negation_only, report, score_copies

ROOT = Path(__file__).resolve().parents[3]
RESULTS = ROOT / "analysis" / "narrative_hash" / "results"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", required=True)
    ap.add_argument("--name")
    a = ap.parse_args(argv)
    t0 = time.time()
    views = load_views("val_sample")
    meta: dict[str, Any] = {"model": a.model}
    if a.model == "baseline":
        from ml.eval.baselines.embed import default_embedder

        emb = default_embedder()
        encode = lambda xs: np.stack([emb.embed(x) for x in xs])  # noqa: E731
        dist = cosine_dist
        meta["embedder"] = emb.info
        name = a.name or "plain_muril_cosine"
    elif a.model.endswith(".onnx"):
        from app.legalhash.narrative_model import NarrativeModel

        nm = NarrativeModel.load(Path(a.model).parent, verify=False)
        encode = nm.codes
        dist = hamming_dist
        meta["export"] = nm.meta
        name = a.name or f"{Path(a.model).parent.name}_{Path(a.model).stem}"
    else:
        from .export import load_run
        from .train import encode_texts

        model, tok, cfg, info = load_run(Path(a.model))
        encode = lambda xs: encode_texts(model, tok, xs, cfg.max_len)  # noqa: E731
        dist = hamming_dist
        meta["run"] = json.loads((Path(a.model) / "summary.json").read_text(encoding="utf-8"))
        name = a.name or f"{Path(a.model).name}_torch"
    scores = score_copies(views, encode, dist)
    out = {"name": name, "made": datetime.now(UTC).isoformat(timespec="seconds"), "git_commit": git_commit(),
           **dataset_info(), "set": "val_sample", "copies": len(views.copies), "meta": meta,
           "matched": report(views, scores, "matched"), "with_gaps": report(views, scores, "with_gaps"),
           "negation_only": negation_only(views, scores), "seconds": round(time.time() - t0, 1),
           "python": platform.python_version(),
           "scores": {k: v for k, v in sorted(scores.items())}}
    dump(out, RESULTS / f"{name}.json")
    m, g = out["matched"], out["with_gaps"]
    print(json.dumps({"name": name, "auc_matched": m["auc"], "auc_with_gaps": g["auc"], "by_capture": m["by_capture_auc"],
                      "no_narrative": m["no_narrative"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
