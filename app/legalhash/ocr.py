"""OCR engine wrapper (Phase 6, step 2).

One interface for every engine: `run_ocr` returns pages of words, each with its text, a box
(x, y, w, h) and its four corners in ORIGINAL-image pixels, a confidence from 0 to 1, and
its line, block and page number. Boxes are found on the cleaned image (preprocess.py) and
mapped back with the stored transform, so Phase 9 can highlight them on the original page.

Engines (D102):
  ppocrv5_mobile  PP-OCRv5 mobile ONNX models through RapidOCR and ONNX Runtime (the default, D103)
  tesseract       Tesseract 5 (LSTM), English
Page orientation (0, 90, 180, 270) comes from Tesseract OSD for every engine.

Inputs: PDF (every page rendered at `PDF_DPI`), PNG, JPEG, TIFF (first frame). English only (D39).
The output layout is versioned (`OCR_SCHEMA_VERSION`); Phases 7 and 8 read it.

Run `python -m app.legalhash.ocr --selfcheck` inside the worker image to test the real engines.
"""

from __future__ import annotations

import io
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from collections.abc import Callable
from typing import Any, Protocol

import cv2
import numpy as np

from .ocr_config import LOW_QUALITY, OCR_SCHEMA_VERSION, OK, RAPIDOCR_MAX_SIDE_LEN, PreprocessConfig
from .preprocess import load_image, preprocess
PDF_DPI = 300
PDF = "application/pdf"
TESSERACT_TIMEOUT_S = 120


@dataclass(frozen=True)
class RawWord:
    """A word as an engine reports it, on the CLEANED image."""

    text: str
    conf: float  # 0 to 1
    quad: tuple[tuple[float, float], ...]  # 4 corners, cleaned-image pixels
    line: int
    block: int


@dataclass
class Word:
    text: str
    x: float
    y: float
    w: float
    h: float
    conf: float
    line: int
    block: int
    page: int
    quad: list[list[float]]  # 4 corners, original-image pixels (exact shape for highlighting)


@dataclass
class PageResult:
    page: int  # 1-based
    width: int  # original-image pixels
    height: int
    source: str  # "pdf_render" or "image"
    render_dpi: int | None  # PDF pages: the dpi of the original-image render
    quality: str
    quality_reasons: list[str]
    preprocess: dict[str, Any]
    words: list[Word]
    ms: dict[str, float] = field(default_factory=dict)
    cleaned_image_key: str | None = None  # where the job stored the cleaned page (derived bucket)


class Engine(Protocol):
    name: str

    def describe(self) -> dict[str, Any]: ...
    def recognize(self, gray: np.ndarray) -> list[RawWord]: ...


# ---------------------------------------------------------------------------
# Tesseract
# ---------------------------------------------------------------------------

def _png(gray: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", gray)
    if not ok:
        raise ValueError("PNG encoding failed")
    return buf.tobytes()


def parse_tesseract_tsv(tsv: str) -> list[RawWord]:
    """Word rows (level 5) of `tesseract ... tsv` output."""
    lines = tsv.splitlines()
    if not lines:
        return []
    head = lines[0].split("\t")
    col = {name: i for i, name in enumerate(head)}
    words: list[RawWord] = []
    line_ids: dict[tuple[int, int, int], int] = {}
    for row in lines[1:]:
        f = row.split("\t")
        if len(f) < len(head) or f[col["level"]] != "5":
            continue
        text = f[col["text"]].strip()
        conf = float(f[col["conf"]])
        if not text or conf < 0:
            continue
        block, par, ln = int(f[col["block_num"]]), int(f[col["par_num"]]), int(f[col["line_num"]])
        line = line_ids.setdefault((block, par, ln), len(line_ids))
        x, y, w, h = (float(f[col[k]]) for k in ("left", "top", "width", "height"))
        words.append(RawWord(text, round(conf / 100.0, 4), ((x, y), (x + w, y), (x + w, y + h), (x, y + h)),
                             line, block))
    return words


def parse_tesseract_osd(out: str, min_confidence: float = 5.0) -> int:
    """Quarter turns counter-clockwise that make the page upright (0 when OSD is unsure)."""
    rot = re.search(r"Rotate:\s*(\d+)", out)
    conf = re.search(r"Orientation confidence:\s*([\d.]+)", out)
    if not rot or not conf or float(conf.group(1)) < min_confidence:
        return 0
    return (4 - int(rot.group(1)) // 90) % 4  # Tesseract reports degrees to turn clockwise


class TesseractEngine:
    name = "tesseract"

    def __init__(self, binary: str = "tesseract", lang: str = "eng", psm: int = 3, oem: int = 1) -> None:
        self.binary, self.lang, self.psm, self.oem = binary, lang, psm, oem

    def _run(self, args: list[str], data: bytes) -> str:
        p = subprocess.run([self.binary, "stdin", "stdout", *args], input=data, capture_output=True,  # noqa: S603
                           timeout=TESSERACT_TIMEOUT_S, check=False)
        if p.returncode != 0:
            raise RuntimeError(f"tesseract failed ({p.returncode}): {p.stderr.decode(errors='replace')[-300:]}")
        return p.stdout.decode("utf-8", errors="replace")

    def recognize(self, gray: np.ndarray) -> list[RawWord]:
        tsv = self._run(["-l", self.lang, "--oem", str(self.oem), "--psm", str(self.psm), "tsv"], _png(gray))
        return parse_tesseract_tsv(tsv)

    def orientation(self, gray: np.ndarray, min_confidence: float = 5.0) -> int:
        try:
            return parse_tesseract_osd(self._run(["--psm", "0"], _png(gray)), min_confidence)
        except RuntimeError:  # too little text for OSD: leave the page as it is
            return 0

    def describe(self) -> dict[str, Any]:
        ver = subprocess.run([self.binary, "--version"], capture_output=True, text=True, check=True)  # noqa: S603
        langs = subprocess.run([self.binary, "--list-langs"], capture_output=True, text=True, check=True)  # noqa: S603
        m = re.search(r'"(.+?)"', langs.stdout + langs.stderr)
        models = {}
        if m:
            for name in (f"{self.lang}.traineddata", "osd.traineddata"):
                p = Path(m.group(1)) / name
                if p.is_file():
                    from .ocr_models import sha256_file
                    models[name] = sha256_file(p)
        return {"name": self.name, "version": (ver.stdout or ver.stderr).splitlines()[0].strip(),
                "models": models, "config": {"lang": self.lang, "psm": self.psm, "oem": self.oem}}


# ---------------------------------------------------------------------------
# RapidOCR (PP-OCRv5)
# ---------------------------------------------------------------------------

def _blocks_from_lines(line_boxes: list[tuple[float, float]]) -> list[int]:
    """Block number per line: a new block starts after a vertical gap of 1.5 line heights."""
    if not line_boxes:
        return []
    heights = [b - t for t, b in line_boxes]
    med = float(np.median(heights)) or 1.0
    blocks, block, prev_bottom = [], 0, None
    for top, bottom in line_boxes:
        if prev_bottom is not None and top - prev_bottom > 1.5 * med:
            block += 1
        blocks.append(block)
        prev_bottom = bottom if prev_bottom is None else max(prev_bottom, bottom)
    return blocks


class RapidOcrEngine:
    def __init__(self, variant: str, model_dir: str | Path, threads: int = 2,
                 max_side_len: int = RAPIDOCR_MAX_SIDE_LEN) -> None:
        from .ocr_models import VARIANTS, verify
        if variant not in VARIANTS:
            raise ValueError(f"unknown variant {variant}")
        self.name, self.model_dir, self.threads, self.max_side_len = variant, Path(model_dir), threads, max_side_len
        det, rec = VARIANTS[variant]
        self.models = verify(self.model_dir, [det, rec])  # refuse unknown model bytes
        import onnxruntime
        onnxruntime.disable_telemetry_events()  # evidence software sends nothing out (the worker has no internet either)
        from rapidocr import EngineType, LangDet, LangRec, ModelType, OCRVersion, RapidOCR
        params = {
            "Global.use_cls": False, "Global.log_level": "error", "Global.model_root_dir": str(self.model_dir),
            "Global.max_side_len": max_side_len,
            "Det.engine_type": EngineType.ONNXRUNTIME, "Det.lang_type": LangDet.CH, "Det.model_type": ModelType.MOBILE,
            "Det.ocr_version": OCRVersion.PPOCRV5, "Det.model_path": str(self.model_dir / det),
            "Rec.engine_type": EngineType.ONNXRUNTIME, "Rec.lang_type": LangRec.EN,
            "Rec.model_type": ModelType.MOBILE, "Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_path": str(self.model_dir / rec),
            # A fixed thread count keeps results repeatable.
            "EngineConfig.onnxruntime.intra_op_num_threads": threads,
            "EngineConfig.onnxruntime.inter_op_num_threads": 1,
        }
        self._ocr = RapidOCR(params=params)  # loaded once, reused for every page

    def recognize(self, gray: np.ndarray) -> list[RawWord]:
        out = self._ocr(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), return_word_box=True)
        lines = out.word_results or ()
        spans = []
        for ln in lines:
            ys = [p[1] for _, _, quad in ln for p in quad] or [0.0]
            spans.append((float(min(ys)), float(max(ys))))
        blocks = _blocks_from_lines(spans)
        words: list[RawWord] = []
        for i, ln in enumerate(lines):
            for text, score, quad in ln:
                if str(text).strip():
                    words.append(RawWord(str(text).strip(), round(float(score), 4),
                                         tuple((float(x), float(y)) for x, y in quad), i, blocks[i]))
        return words

    def describe(self) -> dict[str, Any]:
        from importlib.metadata import version
        return {"name": self.name, "version": f"rapidocr {version('rapidocr')}, onnxruntime {version('onnxruntime')}",
                "models": self.models,
                "config": {"threads": self.threads, "max_side_len": self.max_side_len, "use_cls": False}}


def make_engine(name: str, model_dir: str | Path | None = None, **options: Any) -> Engine:
    """Engine by name. Options go to the adapter (RapidOCR: threads, max_side_len)."""
    if name == "tesseract":
        return TesseractEngine()
    root = model_dir or os.environ.get("PRAMAAN_OCR_MODEL_DIR")
    if not root:
        raise ValueError("PRAMAAN_OCR_MODEL_DIR is not set (folder with the pinned PP-OCRv5 models)")
    return RapidOcrEngine(name, root, **options)


# ---------------------------------------------------------------------------
# Pages and the full run
# ---------------------------------------------------------------------------

def load_pages(data: bytes, media_type: str) -> list[tuple[np.ndarray, int, str, int | None]]:
    """(RGB array, EXIF orientation, source, render dpi) per page."""
    if media_type == PDF:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(data)
        try:
            return [(np.asarray(doc[i].render(scale=PDF_DPI / 72).to_pil().convert("RGB")).copy(), 1, "pdf_render", PDF_DPI)
                    for i in range(len(doc))]
        finally:
            doc.close()
    rgb, orient = load_image(data)
    return [(rgb, orient, "image", None)]


def ocr_page(rgb: np.ndarray, page_no: int, engine: Engine, *, exif_orientation: int = 1,
             config: PreprocessConfig | None = None, orientation_engine: TesseractEngine | None = None,
             source: str = "image", render_dpi: int | None = None,
             on_clean_image: Callable[[int, np.ndarray], str] | None = None) -> PageResult:
    t0 = time.perf_counter()
    cfg = config or PreprocessConfig()
    classify = (lambda g: orientation_engine.orientation(g, cfg.min_orientation_confidence)) if orientation_engine else None
    clean = preprocess(rgb, exif_orientation=exif_orientation, config=cfg, orientation_classifier=classify)
    stored = on_clean_image(page_no, clean.image) if on_clean_image else None
    t1 = time.perf_counter()
    raw = engine.recognize(clean.image)
    t2 = time.perf_counter()
    words = []
    for r in raw:
        q = clean.points_to_original(np.array(r.quad))
        x0, y0 = q.min(axis=0)
        x1, y1 = q.max(axis=0)
        words.append(Word(r.text, round(float(x0), 1), round(float(y0), 1), round(float(x1 - x0), 1),
                          round(float(y1 - y0), 1), r.conf, r.line, r.block, page_no,
                          [[round(float(a), 1), round(float(b), 1)] for a, b in q]))
    h, w = rgb.shape[:2]
    return PageResult(page_no, w, h, source, render_dpi, clean.quality, clean.quality_reasons, clean.record(), words,
                      {"preprocess": round((t1 - t0) * 1000, 1), "ocr": round((t2 - t1) * 1000, 1)}, stored)


def run_ocr(data: bytes, media_type: str, engine: Engine, *, config: PreprocessConfig | None = None,
            orientation_engine: TesseractEngine | None = None,
            on_clean_image: Callable[[int, np.ndarray], str] | None = None) -> dict[str, Any]:
    """OCR every page; returns the stored JSON result (schema version OCR_SCHEMA_VERSION)."""
    import hashlib
    t0 = time.perf_counter()
    pages = [ocr_page(rgb, i + 1, engine, exif_orientation=orient, config=config, orientation_engine=orientation_engine,
                      source=src, render_dpi=dpi, on_clean_image=on_clean_image)
             for i, (rgb, orient, src, dpi) in enumerate(load_pages(data, media_type))]
    cfg = config or PreprocessConfig()
    low = [p.page for p in pages if p.quality == LOW_QUALITY]
    return {
        "schema_version": OCR_SCHEMA_VERSION,
        "status": LOW_QUALITY if low else OK,
        "low_quality_pages": low,
        "input": {"sha256": hashlib.sha256(data).hexdigest(), "media_type": media_type, "page_count": len(pages)},
        "engine": engine.describe(),
        "orientation_engine": orientation_engine.describe() if orientation_engine else None,
        "preprocess_config": asdict(cfg),
        "pages": [asdict(p) for p in pages],
        "ms_total": round((time.perf_counter() - t0) * 1000, 1),
    }


def page_text(page: dict[str, Any]) -> str:
    """Words joined in reading order: by line, then left to right."""
    lines: dict[int, list[dict[str, Any]]] = {}
    for w in page["words"]:
        lines.setdefault(w["line"], []).append(w)
    return "\n".join(" ".join(w["text"] for w in sorted(ws, key=lambda w: w["x"])) for _, ws in sorted(lines.items()))


def _selfcheck() -> int:
    """Run every engine on a small rendered page (used inside the worker image)."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (1240, 600), "white")
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=34)
    d.text((60, 80), "FIR No. 142/2026 dated 12/03/2026", fill="black", font=font)
    d.text((60, 180), "Accused: Suresh Yadav, Rs 45,000", fill="black", font=font)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    osd = TesseractEngine()
    ok = True
    for name in ("tesseract", "ppocrv5_mobile"):
        res = run_ocr(buf.getvalue(), "image/png", make_engine(name), orientation_engine=osd)
        text = page_text(res["pages"][0])
        good = "142/2026" in text and "12/03/2026" in text
        ok &= good
        print(json.dumps({"engine": name, "version": res["engine"]["version"], "ok": good, "text": text}))
    return 0 if ok else 1


if __name__ == "__main__":
    if sys.argv[1:] == ["--selfcheck"]:
        sys.exit(_selfcheck())
    sys.exit("usage: python -m app.legalhash.ocr --selfcheck")
