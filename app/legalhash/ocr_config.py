"""OCR settings and version numbers, without any image library (Phase 6).

The API image has no OpenCV or OCR engine, but it must still compute an OCR job's identity
(which depends on these settings). So the plain settings live here; preprocess.py and ocr.py
import them, and the API imports only this module.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass

PREPROCESS_VERSION = "1"
OCR_SCHEMA_VERSION = "1"
A4_SHORT_IN, A4_LONG_IN = 8.27, 11.69
OK, LOW_QUALITY = "ok", "low_quality_input"

# Engine settings that change the output, so they are part of a job's identity (D103).
# max_side_len 2000 won the train/val benchmark: as accurate as 4000 and about twice as fast.
RAPIDOCR_MAX_SIDE_LEN = 2000
ENGINE_SETTINGS: dict[str, dict[str, object]] = {"ppocrv5_mobile": {"max_side_len": RAPIDOCR_MAX_SIDE_LEN, "use_cls": False}}


@dataclass(frozen=True)
class PreprocessConfig:
    exif: bool = True
    orientation: bool = True
    page: bool = True
    deskew: bool = True
    illumination: bool = True
    contrast: bool = True
    denoise: bool = True
    resize: bool = True
    target_dpi: int = 300
    max_skew_deg: float = 10.0
    # Tesseract OSD below this confidence leaves the page as it is. 5.0 was the lowest value with
    # no wrong turns on the train/val sample, upright and rotated (D103).
    min_orientation_confidence: float = 5.0
    min_page_area: float = 0.20  # a page quad must cover at least this share of the photo
    page_aspect: float | None = A4_LONG_IN / A4_SHORT_IN  # long/short side after flattening (None: keep measured)
    edge_margin: float = 0.005  # a corner this close to the frame edge means the page is cut off
    paper_border_share: float = 0.90  # border this bright counts as "page fills the frame"


def ocr_input_key(document_sha256: str, engine: str, config: PreprocessConfig, engine_options: dict | None = None) -> str:
    """Identity of one OCR run: same file, engine, settings and versions give the same key.

    Used to make jobs idempotent: asking again for the same OCR returns the existing job.
    """
    from .ocr_models import VARIANTS, MODELS
    models = {n: MODELS[n][1] for n in VARIANTS.get(engine, ())}
    options = {**ENGINE_SETTINGS.get(engine, {}), **(engine_options or {})}
    payload = {"sha256": document_sha256, "engine": engine, "engine_options": options,
               "models": models, "preprocess": asdict(config), "preprocess_version": PREPROCESS_VERSION,
               "schema_version": OCR_SCHEMA_VERSION}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
