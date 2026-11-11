"""Train the narrative hash (Phase 12) on CPU.

    .venv-eval/Scripts/python -m ml.train.narrative_hash.train --out data/models/narrative_hash/<run> [--steps N]

Reads the train-split pools (data.py; OCR of train copies in data/narrative_hash/ocr), samples
triplets, trains the encoder's top layers and the hash head, and every `eval_every` steps
measures narrative change detection on the val sample (evaluate.py). The checkpoint with the
best val AUC is kept (chosen on val, never on test). Written to --out: config.json, log.jsonl
(loss curve and val checks), model.pt (best weights), summary.json (seed, data digest, model
hash, timings).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import time
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
import torch

from ml.eval.baselines.embed import MODEL_DIR as MURIL_DIR
from ml.eval.baselines.embed import REPO as MURIL_REPO
from ml.eval.baselines.embed import REVISION as MURIL_REV
from ml.eval.baselines.embed import SHA256 as MURIL_SHA
from ml.eval.baselines.embed import file_hashes

from .data import TripletSampler, build_pools, iter_texts, summarize
from .evaluate import hamming_dist, load_views, report, score_copies
from .model import Config, HashModel, freeze_lower, losses

CENTER_TEXTS = 512  # training texts used to fix the centre and scale before training
ENCODERS = {"muril": (MURIL_DIR, MURIL_REPO, MURIL_REV, MURIL_SHA)}


def load_encoder(name: str) -> tuple[Any, torch.nn.Module, int, dict[str, Any]]:
    from transformers import AutoModel, AutoTokenizer

    folder, repo, rev, sha = ENCODERS[name]
    got = file_hashes(folder)
    if got != sha:
        raise RuntimeError(f"{name} model files do not match the pinned SHA-256")
    # Local folder only, files checked against the pinned SHA-256 above.
    tok = AutoTokenizer.from_pretrained(str(folder), local_files_only=True)  # nosec B615
    enc = AutoModel.from_pretrained(str(folder), local_files_only=True)  # nosec B615
    return tok, enc, enc.config.hidden_size, {"name": name, "repo": repo, "revision": rev, "sha256": got}


def tokenize(tok: Any, texts: list[str], max_len: int) -> dict[str, torch.Tensor]:
    return tok(texts, padding=True, truncation=True, max_length=max_len, return_tensors="pt")


@torch.inference_mode()
def encode_texts(model: HashModel, tok: Any, texts: list[str], max_len: int, batch: int = 64) -> np.ndarray:
    was = model.training
    model.eval()
    out = []
    for i in range(0, len(texts), batch):
        t = tokenize(tok, texts[i:i + batch], max_len)
        out.append(model(t["input_ids"], t["attention_mask"]).numpy())
    model.train(was)
    return np.concatenate(out) if out else np.zeros((0, model.proj.out_features))


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--config", type=Path, help="JSON with Config fields to override")
    ap.add_argument("--steps", type=int)
    ap.add_argument("--eval-every", type=int)
    ap.add_argument("--partial-ocr", action="store_true", help="smoke runs only: use OCR groups still running")
    a = ap.parse_args(argv)
    cfg = Config(**(json.loads(a.config.read_text(encoding="utf-8")) if a.config else {}))
    if a.steps:
        cfg.steps = a.steps
    if a.eval_every:
        cfg.eval_every = a.eval_every
    a.out.mkdir(parents=True, exist_ok=True)
    random.seed(cfg.seed)
    np.random.seed(cfg.seed % 2**32)
    torch.manual_seed(cfg.seed)
    torch.set_num_threads(cfg.threads)
    t0 = time.time()
    from .data import load_ocr

    pools = build_pools(ocr=load_ocr(partial=a.partial_ocr))
    data_summary = summarize(pools)
    sampler = TripletSampler(pools, cfg.seed, cfg.real_edit_share)
    tok, enc, hidden, enc_info = load_encoder(cfg.encoder)
    freeze_lower(enc, cfg.frozen_layers)
    model = HashModel(enc, hidden, cfg.bits)
    torch.manual_seed(cfg.seed)
    torch.nn.init.normal_(model.proj.weight, std=hidden ** -0.5)
    torch.nn.init.zeros_(model.proj.bias)
    fit_texts = random.Random(cfg.seed).sample(sorted(set(iter_texts(pools))), CENTER_TEXTS)
    model.eval()
    vecs = []
    with torch.no_grad():
        for i in range(0, len(fit_texts), 64):
            t = tokenize(tok, fit_texts[i:i + 64], cfg.max_len)
            vecs.append(model.pooled(t["input_ids"], t["attention_mask"]))
        p = torch.cat(vecs)
        model.center.copy_(p.mean(0))
        model.scale.copy_((p - p.mean(0)).pow(2).mean().sqrt().clamp(min=1e-6))
    model.train()
    enc_params = [p for p in model.encoder.parameters() if p.requires_grad]
    opt = torch.optim.AdamW([{"params": enc_params, "lr": cfg.lr_encoder},
                             {"params": model.proj.parameters(), "lr": cfg.lr_head}], weight_decay=cfg.weight_decay)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / cfg.warmup) * max(0.0, (cfg.steps - s) / max(1, cfg.steps - cfg.warmup)))
    (a.out / "config.json").write_text(json.dumps(cfg.to_dict(), indent=1) + "\n", encoding="utf-8")
    views = load_views("val_sample")

    def val_check() -> dict[str, Any]:
        sc = score_copies(views, lambda xs: encode_texts(model, tok, xs, cfg.max_len), hamming_dist)
        r = report(views, sc, "matched")
        return {"auc": r["auc"], "by_capture_auc": r["by_capture_auc"]}

    log = open(a.out / "log.jsonl", "w", encoding="utf-8")
    first = val_check()
    log.write(json.dumps({"step": 0, "val": first}) + "\n")
    print(json.dumps({"step": 0, "val": first, "data": data_summary}), flush=True)
    best = {"auc": -1.0, "step": 0}
    model.train()
    t_train = time.time()
    for step in range(1, cfg.steps + 1):
        trip = sampler.batch(cfg.batch)
        texts = [t.anchor for t in trip] + [t.positive for t in trip] + [t.negative for t in trip]
        tk = tokenize(tok, texts, cfg.max_len)
        codes = model(tk["input_ids"], tk["attention_mask"])
        b = cfg.batch
        ls = losses(codes[:b], codes[b:2 * b], codes[2 * b:], cfg.margin, cfg.quant_weight)
        opt.zero_grad()
        ls["loss"].backward()
        torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
        opt.step()
        sched.step()
        rec: dict[str, Any] = {"step": step, **{k: round(float(v.detach()), 5) for k, v in ls.items()},
                               "s": round(time.time() - t_train, 1)}
        if step % cfg.eval_every == 0 or step == cfg.steps:
            rec["val"] = val_check()
            if rec["val"]["auc"] is not None and rec["val"]["auc"] > best["auc"]:
                best = {"auc": rec["val"]["auc"], "step": step}
                torch.save(model.state_dict(), a.out / "model.pt")
            print(json.dumps(rec), flush=True)
        elif step % 20 == 0:
            print(json.dumps(rec), flush=True)
        log.write(json.dumps(rec) + "\n")
        log.flush()
    log.close()
    summary = {"partial_ocr_smoke_run": a.partial_ocr, "config": cfg.to_dict(), "encoder": enc_info, "data": data_summary, "best": best, "val_at_start": first,
               "model_pt_sha256": sha256_file(a.out / "model.pt"), "train_seconds": round(time.time() - t_train),
               "total_seconds": round(time.time() - t0), "python": platform.python_version(),
               "platform": platform.platform(), "torch": torch.__version__,
               "transformers": metadata.version("transformers")}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"best": best, "model_pt_sha256": summary["model_pt_sha256"]}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
