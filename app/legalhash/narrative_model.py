"""Narrative hash inference with ONNX Runtime (Phase 12; used by verify from Phase 15).

A model folder holds `narrative_hash.onnx` (or the int8 copy), `vocab.txt` and `export.json`
(made by ml/train/narrative_hash/export.py). `NarrativeModel.load` checks the SHA-256 of the
model and vocab files against the expected values before it builds a session, and refuses a
mismatch (LEGAL_HASH_SPEC.md section 11). From Phase 15 the expected values come from the signed
model registry, not from the folder itself.

`codes(texts)` returns the tanh outputs; `bits(texts)` the 256-bit codes as strings of 0 and 1.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .wordpiece import WordPiece


class ModelIntegrityError(RuntimeError):
    pass


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


@dataclass
class NarrativeModel:
    session: Any
    wordpiece: WordPiece
    max_len: int
    bits_n: int
    meta: dict[str, Any]
    vocab_file: Path

    @classmethod
    def load(cls, folder: Path, variant: str = "fp32", expected: dict[str, str] | None = None,
             verify: bool = True, threads: int = 2) -> NarrativeModel:
        """`expected` maps file name to SHA-256. With verify and no `expected`, the values in
        export.json are used (enough to catch a corrupt file, not a swapped folder)."""
        import onnxruntime as ort

        meta = json.loads((folder / "export.json").read_text(encoding="utf-8"))
        onnx_file = folder / meta["onnx"][variant]["file"]
        vocab = folder / meta["vocab"]["file"]
        if verify:
            want = expected if expected is not None else {onnx_file.name: meta["onnx"][variant]["sha256"],
                                                          vocab.name: meta["vocab"]["sha256"]}
            for p in (onnx_file, vocab):
                if want.get(p.name) != sha256_file(p):
                    raise ModelIntegrityError(f"{p.name} does not match its expected SHA-256; the model is not loaded")
        if hasattr(ort, "disable_telemetry_events"):
            ort.disable_telemetry_events()  # evidence software sends nothing out (as the OCR engine, ocr.py)
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        session = ort.InferenceSession(str(onnx_file), so, providers=["CPUExecutionProvider"])
        return cls(session, WordPiece(vocab), int(meta["max_len"]), int(meta["bits"]), meta, vocab)

    def codes(self, texts: list[str], batch: int = 32) -> np.ndarray:
        out = []
        for i in range(0, len(texts), batch):
            ids = [self.wordpiece.encode(t, self.max_len) for t in texts[i:i + batch]]
            width = max(len(x) for x in ids)
            arr = np.full((len(ids), width), self.wordpiece.pad, dtype=np.int64)
            mask = np.zeros((len(ids), width), dtype=np.int64)
            for k, x in enumerate(ids):
                arr[k, :len(x)] = x
                mask[k, :len(x)] = 1
            out.append(self.session.run(["codes"], {"input_ids": arr, "attention_mask": mask})[0])
        return np.concatenate(out) if out else np.zeros((0, self.bits_n), dtype=np.float32)

    def bits(self, texts: list[str]) -> list[str]:
        return ["".join("1" if x > 0 else "0" for x in row) for row in self.codes(texts)]
