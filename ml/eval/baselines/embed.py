"""Plain embedding baseline: MuRIL base, mean-pooled (Phase 11).

`google/muril-base-cased` (Apache-2.0) at a pinned revision, run on CPU in eval mode. A text is
tokenized without truncation, split into windows of at most 510 tokens (plus [CLS] and [SEP]),
and the last hidden states of every real token in every window are averaged into one vector.
No training, no projection: this is the "plain embedding cosine" the learned narrative hash
(Phase 12) has to beat.

The model is fetched once with `python -m ml.eval.baselines.embed --fetch` into
`data/models/` (git-ignored). Loading checks the SHA-256 of every model file against the values
pinned below and refuses a mismatch (LEGAL_HASH_SPEC.md section 11).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

REPO = "google/muril-base-cased"
REVISION = "afd9f36c7923d54e97903922ff1b260d091d202f"
FILES = ("config.json", "pytorch_model.bin", "special_tokens_map.json", "tokenizer_config.json", "vocab.txt")
MODEL_DIR = Path(__file__).resolve().parents[3] / "data" / "models" / f"muril-base-cased@{REVISION[:12]}"
# SHA-256 of each file at REVISION, recorded at the first fetch (2026-11-10) and checked on every
# load. pytorch_model.bin matches the LFS SHA-256 the Hugging Face API lists for this revision.
SHA256: dict[str, str] = {
    "config.json": "be7bd5c3ffdc23ce6151d589b6844a9fe488beab2324ac854060ae6ba61fd1af",
    "pytorch_model.bin": "e65e3b7aaa3ce16d23fc4218783efd0417880655f8f398e6cb1a111a0de0c95f",
    "special_tokens_map.json": "88bbdf754dd64c44fff9e61b2c7d4380ded1bdf5c6d386be827ee28d79596cb9",
    "tokenizer_config.json": "0f2c28bab3018be1dff3f9989db82107a21c802250864f4c63e8defaad39025f",
    "vocab.txt": "b96cc938b4009d063a605930cb82aef2c91ee52a94e94e6fcb78510d4ee5310b",
}
WINDOW = 510
THREADS = 4


def windows(ids: list[int], size: int = WINDOW) -> list[list[int]]:
    """Token ids split into consecutive windows of at most `size` (at least one, maybe empty)."""
    if size < 1:
        raise ValueError("window size must be at least 1")
    return [ids[i:i + size] for i in range(0, len(ids), size)] or [[]]


def masked_mean(hidden: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Mean of the rows of `hidden` (tokens x dims, or windows x tokens x dims) where mask is 1."""
    h = hidden.reshape(-1, hidden.shape[-1]).astype(np.float64)
    m = mask.reshape(-1).astype(np.float64)
    if m.sum() == 0:
        return np.zeros(hidden.shape[-1])
    return (h * m[:, None]).sum(axis=0) / m.sum()


def file_hashes(folder: Path) -> dict[str, str]:
    return {f: hashlib.sha256((folder / f).read_bytes()).hexdigest() for f in FILES}


class Embedder:
    def __init__(self, folder: Path = MODEL_DIR, expected: dict[str, str] | None = None) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        expected = SHA256 if expected is None else expected
        if not expected:
            raise RuntimeError("no model hashes pinned in ml/eval/baselines/embed.py; fetch the model first")
        got = file_hashes(folder)
        bad = [f for f in FILES if got[f] != expected.get(f)]
        if bad:
            raise RuntimeError(f"model files do not match the pinned SHA-256: {', '.join(bad)}")
        torch.set_num_threads(THREADS)
        self.torch = torch
        # B615 asks for a pinned revision on Hub downloads. This loads a local folder only
        # (local_files_only), whose files were checked against the pinned SHA-256 just above.
        self.tok = AutoTokenizer.from_pretrained(str(folder), local_files_only=True)  # nosec B615
        self.model = AutoModel.from_pretrained(str(folder), local_files_only=True).eval()  # nosec B615
        self.info = {"repo": REPO, "revision": REVISION, "sha256": got, "threads": THREADS, "window": WINDOW,
                     "torch": torch.__version__}

    def embed(self, text: str) -> np.ndarray:
        torch = self.torch
        ids = self.tok(text, add_special_tokens=False)["input_ids"]
        chunks = windows(ids)
        cls, sep, pad = self.tok.cls_token_id, self.tok.sep_token_id, self.tok.pad_token_id
        width = max(len(c) for c in chunks) + 2
        batch = np.full((len(chunks), width), pad, dtype=np.int64)
        attn = np.zeros((len(chunks), width), dtype=np.int64)
        real = np.zeros((len(chunks), width), dtype=np.int64)  # real tokens only, not [CLS] or [SEP]
        for i, c in enumerate(chunks):
            row = [cls, *c, sep]
            batch[i, :len(row)] = row
            attn[i, :len(row)] = 1
            real[i, 1:1 + len(c)] = 1
        with torch.inference_mode():
            out = self.model(input_ids=torch.from_numpy(batch), attention_mask=torch.from_numpy(attn))
        return masked_mean(out.last_hidden_state.numpy(), real)


@lru_cache(maxsize=1)
def default_embedder() -> Embedder:
    return Embedder()


def fetch(folder: Path = MODEL_DIR) -> dict[str, str]:
    from huggingface_hub import hf_hub_download

    folder.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        hf_hub_download(REPO, f, revision=REVISION, local_dir=str(folder))
    return file_hashes(folder)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fetch or check the MuRIL baseline model")
    ap.add_argument("--fetch", action="store_true")
    a = ap.parse_args(argv)
    hashes = fetch() if a.fetch else file_hashes(MODEL_DIR)
    print(json.dumps({"folder": str(MODEL_DIR), "sha256": hashes, "matches_pinned": hashes == SHA256}, indent=1))
    return 0 if hashes == SHA256 or a.fetch else 1


if __name__ == "__main__":
    raise SystemExit(main())
