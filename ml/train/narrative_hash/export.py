"""Export a trained narrative hash to ONNX and check it (Phase 12).

    .venv-eval/Scripts/python -m ml.train.narrative_hash.export --run data/models/narrative_hash/<run> [--int8]

Writes <run>/narrative_hash.onnx (inputs input_ids and attention_mask, int64, any batch and
length; output codes, float, tanh values) and, with --int8, a dynamically quantized copy. Each
file is checked: its sign bits must equal the PyTorch model's on every val window, or the
number of differing bits is reported. Writes <run>/export.json with the SHA-256 of every file
the worker needs (ONNX model, vocab) and the settings (bits, max length, tokenizer).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import torch

from app.legalhash.narrative import windows
from app.legalhash.wordpiece import WordPiece

from .evaluate import load_views
from .model import Config, HashModel
from .train import ENCODERS, encode_texts, load_encoder


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_run(run: Path) -> tuple[HashModel, Any, Config, dict[str, Any]]:
    cfg = Config(**json.loads((run / "config.json").read_text(encoding="utf-8")))
    tok, enc, hidden, info = load_encoder(cfg.encoder)
    model = HashModel(enc, hidden, cfg.bits)
    model.load_state_dict(torch.load(run / "model.pt", map_location="cpu", weights_only=True))
    model.eval()
    return model, tok, cfg, info


def onnx_codes(path: Path, wp: WordPiece, texts: list[str], max_len: int, batch: int = 64) -> np.ndarray:
    import onnxruntime as ort

    sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    out = []
    for i in range(0, len(texts), batch):
        ids = [wp.encode(t, max_len) for t in texts[i:i + batch]]
        width = max(len(x) for x in ids)
        arr = np.full((len(ids), width), wp.pad, dtype=np.int64)
        mask = np.zeros((len(ids), width), dtype=np.int64)
        for k, x in enumerate(ids):
            arr[k, :len(x)] = x
            mask[k, :len(x)] = 1
        out.append(sess.run(["codes"], {"input_ids": arr, "attention_mask": mask})[0])
    return np.concatenate(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--int8", action="store_true")
    a = ap.parse_args(argv)
    model, tok, cfg, info = load_run(a.run)
    dummy = tok(["a short example.", "another one"], padding=True, return_tensors="pt")
    path = a.run / "narrative_hash.onnx"
    torch.onnx.export(model, (dummy["input_ids"], dummy["attention_mask"]), str(path), dynamo=False,
                      input_names=["input_ids", "attention_mask"], output_names=["codes"],
                      dynamic_axes={"input_ids": {0: "batch", 1: "length"}, "attention_mask": {0: "batch", 1: "length"},
                                    "codes": {0: "batch"}}, opset_version=17)
    folder = ENCODERS[cfg.encoder][0]
    vocab = a.run / "vocab.txt"
    shutil.copyfile(folder / "vocab.txt", vocab)
    wp = WordPiece(vocab)
    views = load_views("val_sample")
    texts = sorted({w.text for sv in views.view.values() if sv for w in windows(sv)})
    ref = encode_texts(model, tok, texts, cfg.max_len) > 0
    files: dict[str, Any] = {}
    candidates = [("fp32", path)]
    if a.int8:
        from onnxruntime.quantization import QuantType, quantize_dynamic

        q = a.run / "narrative_hash.int8.onnx"
        quantize_dynamic(str(path), str(q), weight_type=QuantType.QInt8)
        candidates.append(("int8", q))
    for name, p in candidates:
        got = onnx_codes(p, wp, texts, cfg.max_len) > 0
        diff_bits = int((got != ref).sum())
        files[name] = {"file": p.name, "sha256": sha256_file(p), "bytes": p.stat().st_size,
                       "val_windows": len(texts), "bits_differing_from_torch": diff_bits,
                       "windows_with_any_difference": int((got != ref).any(axis=1).sum())}
        print(json.dumps({name: files[name]}), flush=True)
    meta = {"bits": cfg.bits, "max_len": cfg.max_len, "encoder": info, "tokenizer": "wordpiece-cased",
            "vocab": {"file": vocab.name, "sha256": sha256_file(vocab)}, "onnx": files,
            "model_pt_sha256": sha256_file(a.run / "model.pt"), "opset": 17}
    (a.run / "export.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
