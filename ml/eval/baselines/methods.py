"""The six baselines (Phase 11, LEGAL_HASH_SPEC.md section 12).

Each baseline turns a copy into a fingerprint and gives a distance between two fingerprints:
0 means the same, larger means more different. A copy is called Tampered when its distance to
the stored original is above a threshold chosen on validation (metrics.choose_threshold), and
Equivalent otherwise. SHA-256 has no threshold: same bytes is Identical, anything else Tampered.

| Name | Reads | Fingerprint | Distance |
|---|---|---|---|
| sha256 | file bytes | SHA-256 of each file | 0 if every file is equal, else 1 |
| ssdeep | file bytes | ssdeep (python-ssdeep and the reference libfuzzy, eval container) of the files joined in page order | 100 - match score |
| tlsh | file bytes | TLSH (py-tlsh, in the eval container) of the same bytes | TLSH diff score |
| phash | page images | pHash (imagehash, 64 bits) of each whole page | largest Hamming distance over pages; 64 if the page count differs |
| ocr_diff | stored OCR | the OCR words, case-folded | 1 - difflib word-sequence ratio |
| embed_cosine | stored OCR | MuRIL mean-pooled embedding of the OCR text | 1 - cosine similarity |

`ppdeep` (pure Python, Apache-2.0) is not a seventh baseline. D61 preferred it over the GPL
reference library where results match; they do not (check_ssdeep.py: the same hashes for every
file, but a different match score for about a quarter of the pairs), so the reported ssdeep
baseline uses the reference library and ppdeep is shown beside it (D124). A fingerprint that cannot be made (TLSH needs enough varied bytes) gives distance None,
counted as Inconclusive.

Libraries are imported only when a baseline is used, so each environment needs only its own.
"""

from __future__ import annotations

import difflib
import hashlib
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PHASH_DPI = 100  # page render for pHash; pHash shrinks every page to 32 x 32 first
PHASH_BITS = 64


@dataclass(frozen=True)
class Baseline:
    name: str
    reads: str  # "files" or "ocr"
    tuned: bool
    fingerprint: Callable[[Any], Any]
    distance: Callable[[Any, Any], float | None]
    libraries: tuple[str, ...]


def read_bytes(paths: list[Path]) -> bytes:
    return b"".join(p.read_bytes() for p in paths)


# sha256

def sha_fp(paths: list[Path]) -> tuple[str, ...]:
    return tuple(hashlib.sha256(p.read_bytes()).hexdigest() for p in paths)


def sha_distance(a: tuple[str, ...], b: tuple[str, ...]) -> float:
    return 0.0 if a == b else 1.0


# ssdeep: ppdeep (pure Python) and the reference library

def ppdeep_fp(paths: list[Path]) -> str:
    import ppdeep

    return str(ppdeep.hash(read_bytes(paths)))


def ppdeep_distance(a: str, b: str) -> float:
    import ppdeep

    return float(100 - ppdeep.compare(a, b))


def ssdeep_fp(paths: list[Path]) -> str:
    import ssdeep

    return str(ssdeep.hash(read_bytes(paths)))


def ssdeep_distance(a: str, b: str) -> float:
    import ssdeep

    return float(100 - ssdeep.compare(a, b))


# tlsh

def tlsh_fp(paths: list[Path]) -> str | None:
    import tlsh

    h = str(tlsh.hash(read_bytes(paths)))
    return None if h in ("", "TNULL") else h


def tlsh_distance(a: str | None, b: str | None) -> float | None:
    if a is None or b is None:
        return None
    import tlsh

    return float(tlsh.diff(a, b))


# phash

def page_images(paths: list[Path]) -> list[Any]:
    """Every page as a PIL image: PDFs rendered at PHASH_DPI, JPGs turned upright by EXIF."""
    from PIL import Image, ImageOps

    out = []
    for p in paths:
        if p.suffix.lower() == ".pdf":
            import pypdfium2 as pdfium

            doc = pdfium.PdfDocument(str(p))
            try:
                out += [doc[i].render(scale=PHASH_DPI / 72).to_pil().convert("RGB") for i in range(len(doc))]
            finally:
                doc.close()
        else:
            with Image.open(p) as im:
                out.append(ImageOps.exif_transpose(im).convert("RGB"))
    return out


def phash_fp(paths: list[Path]) -> list[str]:
    import imagehash

    return [str(imagehash.phash(im)) for im in page_images(paths)]


def hamming_hex(a: str, b: str) -> int:
    return (int(a, 16) ^ int(b, 16)).bit_count()


def phash_distance(a: list[str], b: list[str]) -> float:
    if len(a) != len(b):
        return float(PHASH_BITS)  # a page added or removed: the page compare cannot line up
    return float(max(hamming_hex(x, y) for x, y in zip(a, b, strict=True)))


# ocr_diff

def words(text: str) -> list[str]:
    return re.findall(r"\S+", unicodedata.normalize("NFKC", text).casefold())


def ocr_diff_fp(text: str) -> list[str]:
    return words(text)


def ocr_diff_distance(a: list[str], b: list[str]) -> float:
    if not a and not b:
        return 0.0
    return 1.0 - difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


# embed_cosine (the model lives in embed.py)

def embed_fp(text: str) -> Any:
    from .embed import default_embedder

    return default_embedder().embed(text)


def cosine_distance(a: Any, b: Any) -> float:
    import numpy as np

    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 1.0
    return float(1.0 - float(np.dot(a, b)) / (na * nb))


BASELINES: dict[str, Baseline] = {
    "sha256": Baseline("sha256", "files", False, sha_fp, sha_distance, ()),
    "ssdeep": Baseline("ssdeep", "files", True, ssdeep_fp, ssdeep_distance, ("ssdeep",)),
    "tlsh": Baseline("tlsh", "files", True, tlsh_fp, tlsh_distance, ("py-tlsh",)),
    "phash": Baseline("phash", "files", True, phash_fp, phash_distance, ("imagehash", "pypdfium2", "pillow")),
    "ocr_diff": Baseline("ocr_diff", "ocr", True, ocr_diff_fp, ocr_diff_distance, ()),
    "embed_cosine": Baseline("embed_cosine", "ocr", True, embed_fp, cosine_distance, ("torch", "transformers")),
    "ppdeep": Baseline("ppdeep", "files", True, ppdeep_fp, ppdeep_distance, ("ppdeep",)),
}
SIX = ("sha256", "ssdeep", "tlsh", "phash", "ocr_diff", "embed_cosine")
