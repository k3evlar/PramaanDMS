"""Phase 6 step 1: image cleanup (app/legalhash/preprocess.py).

Synthetic pages are drawn in the test, so the tests do not depend on the git-ignored
dataset. A large black dot is the landmark used to check that cleaned-image coordinates
map back to the right place on the original image.
"""

from __future__ import annotations

import io

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.legalhash.preprocess import (LOW_QUALITY, OK, PreprocessConfig, estimate_skew, load_image,
                                      preprocess)

W, H = 827, 1169  # A4 at 100 dpi
DOT = (600, 260)  # landmark centre on the flat page
ALL_OFF = PreprocessConfig(exif=False, orientation=False, page=False, deskew=False, illumination=False,
                           contrast=False, denoise=False, resize=False)
GEOMETRY_ONLY = PreprocessConfig(illumination=False, contrast=False, denoise=False, resize=False)


def page() -> np.ndarray:
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    font = ImageFont.load_default(size=18)
    for i in range(28):
        d.text((70, 90 + i * 36), f"Line {i:02d}: the complainant reported the matter at the police station.",
               fill="black", font=font)
    d.ellipse([DOT[0] - 22, DOT[1] - 22, DOT[0] + 22, DOT[1] + 22], fill="black")
    return np.asarray(im).copy()


def dot_centre(gray: np.ndarray) -> np.ndarray:
    """Centre of the largest dark blob (the landmark dot is far larger than any letter)."""
    _, bw = cv2.threshold(gray, 100, 255, cv2.THRESH_BINARY_INV)
    n, _, stats, cents = cv2.connectedComponentsWithStats(bw)
    blobs = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] > 800
             and 0.6 < stats[i, cv2.CC_STAT_WIDTH] / max(1, stats[i, cv2.CC_STAT_HEIGHT]) < 1.6]
    best = max(blobs, key=lambda i: stats[i, cv2.CC_STAT_AREA])
    return cents[best]


def photo(img: np.ndarray, corners: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Place the page on a dark desk with perspective and uneven light; return photo and page->photo matrix."""
    ph, pw = 1500, 1150
    src = np.float32([[0, 0], [W - 1, 0], [W - 1, H - 1], [0, H - 1]])
    m = cv2.getPerspectiveTransform(src, np.float32(corners))
    desk = np.full((ph, pw, 3), (120, 90, 60), np.uint8)
    warped = cv2.warpPerspective(img, m, (pw, ph))
    mask = cv2.warpPerspective(np.full((H, W), 255, np.uint8), m, (pw, ph)) > 0
    out = desk.copy()
    out[mask] = warped[mask]
    light = np.linspace(1.0, 0.75, pw)[None, :, None]
    return np.clip(out * light, 0, 255).astype(np.uint8), m


def test_input_is_not_modified() -> None:
    img = page()
    before = img.copy()
    preprocess(img)
    assert np.array_equal(img, before)


def test_all_steps_off_is_identity() -> None:
    img = page()
    res = preprocess(img, config=ALL_OFF)
    assert np.array_equal(res.image, cv2.cvtColor(img, cv2.COLOR_RGB2GRAY))
    assert np.allclose(res.to_original, np.eye(3))
    assert all(not s.applied and s.reason == "disabled in config" for s in res.steps)
    assert res.quality == OK


def test_same_input_gives_same_output() -> None:
    a, b = preprocess(page()), preprocess(page())
    assert np.array_equal(a.image, b.image)
    assert a.record()["to_original"] == b.record()["to_original"]


def test_flat_scan_skips_page_detection_and_is_ok() -> None:
    res = preprocess(page())
    rec = {s.name: s for s in res.steps}
    assert not rec["page"].applied and rec["page"].reason == "page fills the frame"
    assert res.quality == OK


@pytest.mark.parametrize("angle", [-4.0, -1.5, 2.5, 6.0])
def test_deskew_finds_the_angle(angle: float) -> None:
    rotated = np.asarray(Image.fromarray(page()).rotate(angle, expand=True, fillcolor="white"))
    found = estimate_skew(cv2.cvtColor(rotated, cv2.COLOR_RGB2GRAY), 10.0)
    assert abs(found + angle) <= 0.3  # the fix turns back by the same angle


def test_deskew_maps_boxes_back_to_the_original() -> None:
    rotated = np.asarray(Image.fromarray(page()).rotate(4.0, expand=True, fillcolor="white"))
    res = preprocess(rotated, config=GEOMETRY_ONLY)
    assert {s.name: s for s in res.steps}["deskew"].applied
    back = res.points_to_original(dot_centre(res.image)[None, :])[0]
    assert np.linalg.norm(back - dot_centre(cv2.cvtColor(rotated, cv2.COLOR_RGB2GRAY))) < 3.0


def test_photo_is_flattened_and_maps_back() -> None:
    corners = np.array([[180, 140], [1010, 200], [1060, 1380], [120, 1320]], float)
    img, m = photo(page(), corners)
    res = preprocess(img, config=GEOMETRY_ONLY)
    rec = {s.name: s for s in res.steps}
    assert rec["page"].applied, rec["page"].reason
    assert res.quality == OK
    h, w = res.image.shape
    assert abs((h / w) - (H / W)) / (H / W) < 0.05  # flattened back to A4 proportions
    expected = cv2.perspectiveTransform(np.float64([[DOT]]), m)[0, 0]  # dot on the photo
    back = res.points_to_original(dot_centre(res.image)[None, :])[0]
    assert np.linalg.norm(back - expected) < 4.0


def test_full_pipeline_on_a_photo_is_ok() -> None:
    img, _ = photo(page(), np.array([[150, 120], [1000, 160], [1040, 1400], [110, 1350]], float))
    res = preprocess(img)
    assert res.quality == OK
    assert res.image.dtype == np.uint8 and res.image.ndim == 2
    assert abs(res.image.shape[1] - round(300 * 8.27)) <= 3  # resized to 300 dpi A4 width


def test_no_page_corners_is_low_quality_not_a_crash() -> None:
    rng = np.random.default_rng(1)
    clutter = rng.integers(0, 256, size=(900, 700, 3), dtype=np.uint8)
    res = preprocess(clutter)
    assert res.quality == LOW_QUALITY
    assert any("page corners not found" in r for r in res.quality_reasons)
    assert res.image.size > 0


def test_page_cut_off_by_the_frame_is_low_quality() -> None:
    # Two page corners lie outside the photo: the true corners are unknown.
    img, _ = photo(page(), np.array([[200, 150], [1300, 180], [1340, 1700], [160, 1650]], float))
    res = preprocess(img)
    assert res.quality == LOW_QUALITY
    assert not {s.name: s for s in res.steps}["page"].applied


def test_tiny_image_is_low_quality() -> None:
    res = preprocess(page()[:300, :300], config=PreprocessConfig(resize=False))
    assert res.quality == LOW_QUALITY


@pytest.mark.parametrize("orientation", [3, 6, 8])
def test_exif_orientation_is_applied_and_maps_back(orientation: int) -> None:
    # A phone stores the pixels as shot and an EXIF tag saying how to turn them for display.
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[274] = orientation
    Image.fromarray(page()).save(buf, "JPEG", quality=95, exif=exif)
    rgb, orient = load_image(buf.getvalue())
    assert orient == orientation
    res = preprocess(rgb, exif_orientation=orient, config=GEOMETRY_ONLY)
    with Image.open(io.BytesIO(buf.getvalue())) as im:
        displayed = np.asarray(ImageOps.exif_transpose(im).convert("L"))
    assert res.image.shape == displayed.shape
    assert np.array_equal(res.image, displayed)  # same as a viewer shows it
    back = res.points_to_original(dot_centre(res.image)[None, :])[0]
    assert np.linalg.norm(back - dot_centre(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY))) < 3.0  # stored pixels


def test_orientation_classifier_turns_the_page() -> None:
    upside_down = np.ascontiguousarray(np.rot90(page(), 2))
    res = preprocess(upside_down, config=GEOMETRY_ONLY, orientation_classifier=lambda g: 2)
    assert {s.name: s for s in res.steps}["orientation"].params["quarter_turns"] == 2
    assert abs(dot_centre(res.image)[0] - DOT[0]) < 3 and abs(dot_centre(res.image)[1] - DOT[1]) < 3
    back = res.points_to_original(dot_centre(res.image)[None, :])[0]
    assert np.linalg.norm(back - dot_centre(cv2.cvtColor(upside_down, cv2.COLOR_RGB2GRAY))) < 3.0


def test_no_classifier_is_recorded_not_guessed() -> None:
    rec = {s.name: s for s in preprocess(page()).steps}["orientation"]
    assert not rec.applied and rec.reason == "no classifier supplied"


def test_record_is_json_ready() -> None:
    import json
    rec = preprocess(page()).record()
    json.dumps(rec)
    assert rec["preprocess_version"] == "1" and len(rec["steps"]) == 8
    assert [s["name"] for s in rec["steps"]] == ["exif", "orientation", "page", "deskew", "illumination",
                                                 "contrast", "denoise", "resize"]
