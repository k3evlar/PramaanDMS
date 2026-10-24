"""Pinned OCR model files (Phase 6, D102).

PP-OCRv5 ONNX models for RapidOCR 3.10.0. Each file's SHA-256 matches RapidOCR's own
registry (`default_models.yaml`); `verify` refuses any other bytes. The worker image runs
`python ocr_models.py fetch /opt/ocr-models` at build time, because the container's file
system is read-only at run time.

This file imports nothing from the app, so the Dockerfile can run it before copying the code.
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

BASE = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5"

# file name -> (sub-path under BASE, SHA-256)
MODELS: dict[str, tuple[str, str]] = {
    "ch_PP-OCRv5_det_mobile.onnx": ("det/ch_PP-OCRv5_det_mobile.onnx",
                                    "4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae"),
    "en_PP-OCRv5_rec_mobile.onnx": ("rec/en_PP-OCRv5_rec_mobile.onnx",
                                    "c3461add59bb4323ecba96a492ab75e06dda42467c9e3d0c18db5d1d21924be8"),
    "ch_PP-OCRv5_det_server.onnx": ("det/ch_PP-OCRv5_det_server.onnx",
                                    "0f8846b1d4bba223a2a2f9d9b44022fbc22cc019051a602b41a7fda9667e4cad"),
    "ch_PP-OCRv5_rec_server.onnx": ("rec/ch_PP-OCRv5_rec_server.onnx",
                                    "e09385400eaaaef34ceff54aeb7c4f0f1fe014c27fa8b9905d4709b65746562a"),
}

# Engine variant -> (detection model, recognition model)
VARIANTS: dict[str, tuple[str, str]] = {
    "ppocrv5_mobile": ("ch_PP-OCRv5_det_mobile.onnx", "en_PP-OCRv5_rec_mobile.onnx"),
    "ppocrv5_server": ("ch_PP-OCRv5_det_server.onnx", "ch_PP-OCRv5_rec_server.onnx"),
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(root: Path, names: list[str] | None = None) -> dict[str, str]:
    """Check each model file against its pinned hash. Returns name -> sha256; raises on mismatch."""
    out: dict[str, str] = {}
    for name in names or list(MODELS):
        path = root / name
        if not path.is_file():
            raise FileNotFoundError(f"OCR model missing: {path}")
        digest = sha256_file(path)
        if digest != MODELS[name][1]:
            raise ValueError(f"OCR model {name} has SHA-256 {digest}, expected {MODELS[name][1]}")
        out[name] = digest
    return out


def fetch(root: Path) -> None:
    """Download every pinned model into root and verify it (used at image build time)."""
    root.mkdir(parents=True, exist_ok=True)
    for name, (sub, _) in MODELS.items():
        path = root / name
        if not path.is_file():
            tmp = path.with_suffix(".part")
            with urllib.request.urlopen(f"{BASE}/{sub}", timeout=600) as r, open(tmp, "wb") as f:  # noqa: S310
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            tmp.replace(path)
    verify(root)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("fetch", "verify"):
        sys.exit("usage: python ocr_models.py fetch|verify <dir>")
    target = Path(sys.argv[2])
    if sys.argv[1] == "fetch":
        fetch(target)
    else:
        verify(target)
    print(f"OCR models ready in {target}")
