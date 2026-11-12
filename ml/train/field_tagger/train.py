"""Train the field tagger (Phase 13) on CPU.

    .venv-eval/Scripts/python -m ml.train.field_tagger.train --out data/models/field_tagger/<run>

MuRIL base (bottom layers frozen, as for the narrative hash) with a linear layer over BIO tags of
the critical fields. A page's OCR words are split into word pieces (the worker's WordPiece
tokenizer) and cut into windows of up to MAX_LEN pieces; each word is labelled on its first
piece. Every `eval_every` steps the field-word F1 is measured on val pages labelled the same way
(the Phase 8 val sample); the best checkpoint is kept (chosen on val, never on test).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import random
import time
from dataclasses import asdict, dataclass
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch import nn

from app.legalhash.wordpiece import WordPiece
from ml.train.narrative_hash.train import ENCODERS, load_encoder

from .data import TAGS

ROOT = Path(__file__).resolve().parents[3]
MAX_LEN = 256
STRIDE = 192


@dataclass
class Config:
    encoder: str = "muril"
    max_len: int = MAX_LEN
    stride: int = STRIDE
    frozen_layers: int = 6
    lr_encoder: float = 3e-5
    lr_head: float = 1e-3
    weight_decay: float = 0.01
    batch: int = 8
    steps: int = 900
    warmup: int = 60
    eval_every: int = 150
    seed: int = 20261113
    threads: int = 8


class Tagger(nn.Module):
    def __init__(self, encoder: nn.Module, hidden: int, n_tags: int) -> None:
        super().__init__()
        self.encoder = encoder
        self.drop = nn.Dropout(0.1)
        self.head = nn.Linear(hidden, n_tags)

    def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        h = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        return self.head(self.drop(h))


def windows(wp: WordPiece, words: list[str], tags: list[str] | None, max_len: int, stride: int) -> list[dict[str, Any]]:
    """Windows of word pieces: ids, the tag id of each first piece (-100 elsewhere) and, for
    each first piece, the index of its word."""
    pieces: list[int] = []
    first: list[int] = []  # word index for a first piece, -1 for a later piece
    for i, w in enumerate(words):
        ids = wp.ids(w) or [wp.unk]
        pieces += ids
        first += [i] + [-1] * (len(ids) - 1)
    body = max_len - 2
    out = []
    start = 0
    while True:
        end = min(len(pieces), start + body)
        ids = [wp.cls, *pieces[start:end], wp.sep]
        word_of = [-1, *first[start:end], -1]
        labels = [-100] * len(ids)
        if tags is not None:
            for k, wi in enumerate(word_of):
                if wi >= 0:
                    labels[k] = TAGS.index(tags[wi])
        out.append({"ids": ids, "labels": labels, "word_of": word_of})
        if end >= len(pieces):
            break
        start += stride
    return out


def batch_tensors(items: list[dict[str, Any]], pad: int) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    width = max(len(x["ids"]) for x in items)
    ids = torch.full((len(items), width), pad, dtype=torch.long)
    mask = torch.zeros((len(items), width), dtype=torch.long)
    labels = torch.full((len(items), width), -100, dtype=torch.long)
    for k, x in enumerate(items):
        n = len(x["ids"])
        ids[k, :n] = torch.tensor(x["ids"])
        mask[k, :n] = 1
        labels[k, :n] = torch.tensor(x["labels"])
    return ids, mask, labels


@torch.inference_mode()
def predict_words(model: Tagger, wp: WordPiece, words: list[str], max_len: int, stride: int) -> tuple[list[str], list[float]]:
    """Tag and probability for each word; a word in two windows takes the window where it sits
    furthest from an edge."""
    was = model.training
    model.eval()
    best: dict[int, tuple[float, int, float]] = {}
    for w in windows(wp, words, None, max_len, stride):
        ids, mask, _ = batch_tensors([w], wp.pad)
        probs = torch.softmax(model(ids, mask)[0], -1).numpy()
        n = len(w["ids"])
        for k, wi in enumerate(w["word_of"]):
            if wi < 0:
                continue
            margin = min(k, n - 1 - k)
            if wi not in best or margin > best[wi][0]:
                t = int(probs[k].argmax())
                best[wi] = (margin, t, float(probs[k, t]))
    model.train(was)
    return [TAGS[best[i][1]] for i in range(len(words))], [best[i][2] for i in range(len(words))]


def f1(gold: list[list[str]], pred: list[list[str]]) -> dict[str, float]:
    """Field-word F1: a word counts when its field (B or I ignored) is right."""
    tp = fp = fn = 0
    for g, p in zip(gold, pred, strict=True):
        for x, y in zip(g, p, strict=True):
            gx, py = x[2:] if x != "O" else None, y[2:] if y != "O" else None
            if py is not None and py == gx:
                tp += 1
            else:
                fp += py is not None
                fn += gx is not None
    prec, rec = tp / max(1, tp + fp), tp / max(1, tp + fn)
    return {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(2 * prec * rec / max(1e-9, prec + rec), 4)}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--steps", type=int)
    ap.add_argument("--val", type=Path, default=ROOT / "data" / "field_tagger" / "val_pages.jsonl")
    a = ap.parse_args(argv)
    cfg = Config()
    if a.steps:
        cfg.steps = a.steps
    a.out.mkdir(parents=True, exist_ok=True)
    random.seed(cfg.seed)
    np.random.seed(cfg.seed % 2**32)
    torch.manual_seed(cfg.seed)
    torch.set_num_threads(cfg.threads)
    wp = WordPiece(ENCODERS[cfg.encoder][0] / "vocab.txt")
    pages = [json.loads(x) for x in (ROOT / "data" / "field_tagger" / "pages.jsonl").read_text(encoding="utf-8").splitlines()]
    data_summary = json.loads((ROOT / "data" / "field_tagger" / "pages.summary.json").read_text(encoding="utf-8"))
    train_items = [w for p in pages for w in windows(wp, p["words"], p["tags"], cfg.max_len, cfg.stride)]
    val_pages = [json.loads(x) for x in a.val.read_text(encoding="utf-8").splitlines()]
    _, enc, hidden, enc_info = load_encoder(cfg.encoder)
    from ml.train.narrative_hash.model import freeze_lower

    freeze_lower(enc, cfg.frozen_layers)
    torch.manual_seed(cfg.seed)
    model = Tagger(enc, hidden, len(TAGS))
    opt = torch.optim.AdamW([{"params": [p for p in model.encoder.parameters() if p.requires_grad], "lr": cfg.lr_encoder},
                             {"params": model.head.parameters(), "lr": cfg.lr_head}], weight_decay=cfg.weight_decay)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / cfg.warmup) * max(0.0, (cfg.steps - s) / max(1, cfg.steps - cfg.warmup)))
    (a.out / "config.json").write_text(json.dumps(asdict(cfg), indent=1) + "\n", encoding="utf-8")
    loss_fn = nn.CrossEntropyLoss(ignore_index=-100)

    def val_check() -> dict[str, float]:
        pred = [predict_words(model, wp, p["words"], cfg.max_len, cfg.stride)[0] for p in val_pages]
        return f1([p["tags"] for p in val_pages], pred)

    log = open(a.out / "log.jsonl", "w", encoding="utf-8")
    print(json.dumps({"train_windows": len(train_items), "val_pages": len(val_pages), "data": data_summary["digest"]}), flush=True)
    rng = random.Random(cfg.seed)
    best = {"f1": -1.0, "step": 0}
    t0 = time.time()
    model.train()
    for step in range(1, cfg.steps + 1):
        ids, mask, labels = batch_tensors(rng.sample(train_items, cfg.batch), wp.pad)
        logits = model(ids, mask)
        loss = loss_fn(logits.reshape(-1, logits.shape[-1]), labels.reshape(-1))
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], 1.0)
        opt.step()
        sched.step()
        rec: dict[str, Any] = {"step": step, "loss": round(float(loss.detach()), 5), "s": round(time.time() - t0, 1)}
        if step % cfg.eval_every == 0 or step == cfg.steps:
            rec["val"] = val_check()
            if rec["val"]["f1"] > best["f1"]:
                best = {"f1": rec["val"]["f1"], "step": step}
                torch.save(model.state_dict(), a.out / "model.pt")
            print(json.dumps(rec), flush=True)
        elif step % 25 == 0:
            print(json.dumps(rec), flush=True)
        log.write(json.dumps(rec) + "\n")
        log.flush()
    log.close()
    summary = {"config": asdict(cfg), "encoder": enc_info, "data": data_summary, "train_windows": len(train_items),
               "val_pages": len(val_pages), "best": best, "model_pt_sha256": sha256_file(a.out / "model.pt"),
               "train_seconds": round(time.time() - t0), "python": platform.python_version(),
               "platform": platform.platform(), "torch": torch.__version__, "transformers": metadata.version("transformers")}
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"best": best, "model_pt_sha256": summary["model_pt_sha256"]}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
