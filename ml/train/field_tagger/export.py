"""Export the trained field tagger to ONNX and check it (Phase 13).

    .venv-eval/Scripts/python -m ml.train.field_tagger.export --run data/models/field_tagger/<run>

Writes <run>/field_tagger.onnx (inputs input_ids and attention_mask, int64; output logits) and
<run>/export.json with the SHA-256 of the ONNX model and vocab. Checks that ONNX and PyTorch
pick the same tag for every word of the labelled val pages.
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import torch

from app.legalhash.tagger import TAGS, FieldTagger
from app.legalhash.wordpiece import WordPiece
from ml.train.narrative_hash.train import ENCODERS, load_encoder

from .train import Config, Tagger, predict_words, sha256_file

ROOT = Path(__file__).resolve().parents[3]


def load_run(run: Path) -> tuple[Tagger, Config]:
    cfg = Config(**json.loads((run / "config.json").read_text(encoding="utf-8")))
    _, enc, hidden, _ = load_encoder(cfg.encoder)
    model = Tagger(enc, hidden, len(TAGS))
    model.load_state_dict(torch.load(run / "model.pt", map_location="cpu", weights_only=True))
    model.eval()
    return model, cfg


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", type=Path, required=True)
    a = ap.parse_args(argv)
    model, cfg = load_run(a.run)
    vocab = a.run / "vocab.txt"
    shutil.copyfile(ENCODERS[cfg.encoder][0] / "vocab.txt", vocab)
    wp = WordPiece(vocab)
    ids = torch.tensor([[wp.cls, 5, 6, 7, wp.sep], [wp.cls, 8, 9, wp.sep, wp.pad]])
    mask = (ids != wp.pad).long()
    path = a.run / "field_tagger.onnx"
    torch.onnx.export(model, (ids, mask), str(path), dynamo=False, input_names=["input_ids", "attention_mask"],
                      output_names=["logits"], opset_version=17,
                      dynamic_axes={"input_ids": {0: "batch", 1: "length"}, "attention_mask": {0: "batch", 1: "length"},
                                    "logits": {0: "batch", 1: "length"}})
    meta = {"tags": TAGS, "max_len": cfg.max_len, "stride": cfg.stride, "vocab": {"file": vocab.name, "sha256": sha256_file(vocab)},
            "onnx": {"fp32": {"file": path.name, "sha256": sha256_file(path), "bytes": path.stat().st_size}},
            "model_pt_sha256": sha256_file(a.run / "model.pt"), "opset": 17}
    (a.run / "export.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    tagger = FieldTagger.load(a.run)
    pages = [json.loads(x) for x in (ROOT / "data" / "field_tagger" / "val_pages.jsonl").read_text(encoding="utf-8").splitlines()]
    words = differ = 0
    for p in pages:
        t1, _ = predict_words(model, wp, p["words"], cfg.max_len, cfg.stride)
        t2, _ = tagger.tag(p["words"])
        words += len(t1)
        differ += sum(x != y for x, y in zip(t1, t2, strict=True))
    meta["onnx"]["fp32"].update({"val_words": words, "tags_differing_from_torch": differ})
    (a.run / "export.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(meta["onnx"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
