"""Phase 6 step 2: OCR wrapper (app/legalhash/ocr.py) with a fake engine, parsers, model pins.

The real engines run in the worker image (`python -m app.legalhash.ocr --selfcheck`); these
tests check everything around them: box mapping to the original image, the output layout,
multi-page PDFs, low-quality inputs and determinism.
"""

from __future__ import annotations

import hashlib
import io
import json

import cv2
import numpy as np
import pytest
from PIL import Image

from app.legalhash import ocr_models
from app.legalhash.ocr import (OCR_SCHEMA_VERSION, PDF, RawWord, _blocks_from_lines, make_engine, page_text,
                               parse_tesseract_osd, parse_tesseract_tsv, run_ocr)
from tests.app.test_preprocess import DOT, H, W, dot_centre, page, photo


class DotEngine:
    """Reports one 'word' exactly around the landmark dot on the cleaned image."""

    name = "dot"

    def recognize(self, gray: np.ndarray) -> list[RawWord]:
        cx, cy = dot_centre(gray)
        r = 22 * gray.shape[1] / W  # dot radius scales with the cleaned page width
        quad = ((cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r))
        return [RawWord("DOT", 0.9, quad, 0, 0), RawWord("x", 0.5, ((1, 1), (5, 1), (5, 5), (1, 5)), 1, 0)]

    def describe(self) -> dict:
        return {"name": self.name, "version": "test", "models": {}, "config": {}}


def png(img: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, "PNG")
    return buf.getvalue()


def word_centre(w: dict) -> np.ndarray:
    return np.array([w["x"] + w["w"] / 2, w["y"] + w["h"] / 2])


def test_box_maps_back_to_original_after_deskew() -> None:
    rotated = np.asarray(Image.fromarray(page()).rotate(3.0, expand=True, fillcolor="white"))
    res = run_ocr(png(rotated), "image/png", DotEngine())
    dot = [w for w in res["pages"][0]["words"] if w["text"] == "DOT"][0]
    truth = dot_centre(cv2.cvtColor(rotated, cv2.COLOR_RGB2GRAY))
    assert np.linalg.norm(word_centre(dot) - truth) < 4.0
    assert 30 < dot["w"] < 70 and 30 < dot["h"] < 70  # original-image pixels, not the 300 dpi copy


def test_box_maps_back_to_original_on_a_photo() -> None:
    img, m = photo(page(), np.array([[160, 130], [1000, 170], [1050, 1390], [120, 1340]], float))
    res = run_ocr(png(img), "image/png", DotEngine())
    dot = [w for w in res["pages"][0]["words"] if w["text"] == "DOT"][0]
    truth = cv2.perspectiveTransform(np.float64([[DOT]]), m)[0, 0]
    assert np.linalg.norm(word_centre(dot) - truth) < 6.0
    assert res["pages"][0]["width"] == img.shape[1] and res["pages"][0]["height"] == img.shape[0]


def test_output_layout_is_stable_and_json_ready() -> None:
    res = run_ocr(png(page()), "image/png", DotEngine())
    json.dumps(res)
    assert res["schema_version"] == OCR_SCHEMA_VERSION == "1"
    assert set(res) == {"schema_version", "status", "low_quality_pages", "input", "engine", "orientation_engine",
                        "preprocess_config", "pages", "ms_total"}
    p = res["pages"][0]
    assert p["page"] == 1 and p["source"] == "image" and p["render_dpi"] is None
    for w in p["words"]:
        assert set(w) == {"text", "x", "y", "w", "h", "conf", "line", "block", "page", "quad"}
        assert 0.0 <= w["conf"] <= 1.0 and w["page"] == 1 and len(w["quad"]) == 4
    assert res["input"]["sha256"] == hashlib.sha256(png(page())).hexdigest()


def test_same_input_gives_same_output() -> None:
    a = run_ocr(png(page()), "image/png", DotEngine())
    b = run_ocr(png(page()), "image/png", DotEngine())
    for r in (a, b):
        r.pop("ms_total")
        for p in r["pages"]:
            p.pop("ms")
            p["preprocess"]["steps"] = [{k: v for k, v in s.items() if k != "ms"} for s in p["preprocess"]["steps"]]
    assert a == b


def test_multi_page_pdf() -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for _ in range(2):
        c.drawImage(ImageReader(Image.fromarray(page())), 0, 0, width=A4[0], height=A4[1])
        c.showPage()
    c.save()
    res = run_ocr(buf.getvalue(), PDF, DotEngine())
    assert res["input"]["page_count"] == 2
    assert [p["page"] for p in res["pages"]] == [1, 2]
    assert all(p["source"] == "pdf_render" and p["render_dpi"] == 300 for p in res["pages"])
    assert all(w["page"] == p["page"] for p in res["pages"] for w in p["words"])


def test_low_quality_page_sets_the_status() -> None:
    rng = np.random.default_rng(3)
    noise = rng.integers(0, 256, size=(900, 700, 3), dtype=np.uint8)

    class Empty(DotEngine):
        def recognize(self, gray: np.ndarray) -> list[RawWord]:
            return []

    res = run_ocr(png(noise), "image/png", Empty())
    assert res["status"] == "low_quality_input" and res["low_quality_pages"] == [1]
    assert res["pages"][0]["words"] == []


TSV = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
    "1\t1\t0\t0\t0\t0\t0\t0\t2480\t3508\t-1\t\n"
    "4\t1\t1\t1\t1\t0\t60\t80\t900\t40\t-1\t\n"
    "5\t1\t1\t1\t1\t1\t60\t80\t70\t40\t96.5\tFIR\n"
    "5\t1\t1\t1\t1\t2\t140\t80\t60\t40\t91.0\tNo.\n"
    "5\t1\t1\t1\t2\t1\t60\t140\t200\t40\t88.25\t142/2026\n"
    "5\t1\t2\t1\t1\t1\t60\t400\t120\t40\t-1\t \n"
    "5\t1\t2\t1\t1\t2\t200\t400\t150\t40\t40.0\tAccused\n"
)


def test_parse_tesseract_tsv() -> None:
    words = parse_tesseract_tsv(TSV)
    assert [w.text for w in words] == ["FIR", "No.", "142/2026", "Accused"]
    assert [w.line for w in words] == [0, 0, 1, 2]
    assert [w.block for w in words] == [1, 1, 1, 2]
    assert words[0].conf == 0.965 and words[0].quad[2] == (130.0, 120.0)


@pytest.mark.parametrize("rotate, expected", [(0, 0), (90, 3), (180, 2), (270, 1)])
def test_parse_tesseract_osd(rotate: int, expected: int) -> None:
    out = f"Page number: 0\nOrientation in degrees: {rotate}\nRotate: {rotate}\nOrientation confidence: 7.5\n"
    assert parse_tesseract_osd(out) == expected


def test_osd_with_low_confidence_leaves_the_page() -> None:
    assert parse_tesseract_osd("Rotate: 90\nOrientation confidence: 0.4\n") == 0
    assert parse_tesseract_osd("no output") == 0


def test_blocks_from_lines() -> None:
    lines = [(100, 130), (140, 170), (180, 210), (400, 430), (440, 470)]
    assert _blocks_from_lines(lines) == [0, 0, 0, 1, 1]
    assert _blocks_from_lines([]) == []


def test_page_text_orders_lines_then_words() -> None:
    p = {"words": [{"text": "b", "x": 50, "line": 1}, {"text": "a", "x": 10, "line": 1}, {"text": "z", "x": 0, "line": 0}]}
    assert page_text(p) == "z\na b"


def test_rapidocr_needs_the_model_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PRAMAAN_OCR_MODEL_DIR", raising=False)
    with pytest.raises(ValueError, match="PRAMAAN_OCR_MODEL_DIR"):
        make_engine("ppocrv5_mobile")


def test_model_verify_refuses_wrong_or_missing_files(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    good = b"model bytes"
    monkeypatch.setattr(ocr_models, "MODELS", {"a.onnx": ("x", hashlib.sha256(good).hexdigest()),
                                                "b.onnx": ("y", "0" * 64)})
    (tmp_path / "a.onnx").write_bytes(good)
    assert ocr_models.verify(tmp_path, ["a.onnx"]) == {"a.onnx": hashlib.sha256(good).hexdigest()}
    (tmp_path / "b.onnx").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="expected"):
        ocr_models.verify(tmp_path, ["b.onnx"])
    with pytest.raises(FileNotFoundError):
        ocr_models.verify(tmp_path / "nowhere", ["a.onnx"])


def test_pinned_models_match_rapidocr_registry_names() -> None:
    assert set(ocr_models.MODELS) == {n for pair in ocr_models.VARIANTS.values() for n in pair}
    for name, (sub, digest) in ocr_models.MODELS.items():
        assert sub.endswith(name) and len(digest) == 64


def test_osd_needs_confidence_five_by_default() -> None:
    out = "Rotate: 180\nOrientation confidence: 2.55\n"  # a wrong turn seen on an upright photo (D103)
    assert parse_tesseract_osd(out) == 0
    assert parse_tesseract_osd(out, min_confidence=2.0) == 2
