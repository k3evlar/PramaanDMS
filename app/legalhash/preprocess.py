"""Image cleanup before OCR (Phase 6, step 1).

Every step is a small function that can be switched off in `PreprocessConfig`. The input
image is never changed: `preprocess` works on a copy and returns a new cleaned image plus a
record of what ran.

Coordinates: each step that moves pixels contributes a 3x3 matrix, and the product maps an
ORIGINAL pixel to the CLEANED image. `CleanResult.to_original` is its inverse, so a word box
found on the cleaned image can be mapped back onto the original page (Phase 9 highlights
changes on the original, not on the cleaned copy).

Steps, in order:
  exif         apply the EXIF orientation of a phone photo
  orientation  turn the page upright (0, 90, 180 or 270 degrees); needs a classifier from the
               OCR engine (Tesseract OSD or the PaddleOCR orientation model), wired in step 2
  page         find the four page corners on a photo and flatten the page to A4 proportions
               (a single photo cannot show the true proportions); skipped when the page fills
               the frame (a scan); "low_quality_input" when background is visible but no
               corners are found, or a corner touches the frame edge (page cut off)
  deskew       remove a small rotation (up to `max_skew_deg`)
  illumination divide out uneven lighting and shadows
  contrast     stretch grey levels between the 1st and 99th percentile
  denoise      3x3 median filter
  resize       scale the page to `target_dpi` (A4 assumed)

All operations are deterministic, so the same input and config give the same output bytes.
"""

from __future__ import annotations

import io
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

import cv2
import numpy as np
from PIL import Image

PREPROCESS_VERSION = "1"
A4_SHORT_IN, A4_LONG_IN = 8.27, 11.69
OK, LOW_QUALITY = "ok", "low_quality_input"

# Returns k in {0, 1, 2, 3}: the number of 90-degree counter-clockwise turns that make the
# text upright. Provided by the OCR engine adapter (step 2).
OrientationClassifier = Callable[[np.ndarray], int]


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
    min_page_area: float = 0.20  # a page quad must cover at least this share of the photo
    page_aspect: float | None = A4_LONG_IN / A4_SHORT_IN  # long/short side after flattening (None: keep measured)
    edge_margin: float = 0.005  # a corner this close to the frame edge means the page is cut off
    paper_border_share: float = 0.90  # border this bright counts as "page fills the frame"


@dataclass
class StepRecord:
    name: str
    applied: bool
    reason: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    ms: float = 0.0


@dataclass
class CleanResult:
    image: np.ndarray  # cleaned greyscale uint8
    to_original: np.ndarray  # 3x3: cleaned pixel -> original pixel
    original_size: tuple[int, int]  # (width, height) of the input after decoding
    steps: list[StepRecord]
    quality: str = OK
    quality_reasons: list[str] = field(default_factory=list)

    def points_to_original(self, pts: np.ndarray) -> np.ndarray:
        """Map (N, 2) cleaned-image points to original-image points."""
        p = np.asarray(pts, dtype=np.float64).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(p, self.to_original).reshape(-1, 2)

    def box_to_original(self, x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
        """Axis-aligned box (x, y, w, h) on the cleaned image -> enclosing box on the original."""
        corners = np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], dtype=np.float64)
        o = self.points_to_original(corners)
        x0, y0 = o.min(axis=0)
        x1, y1 = o.max(axis=0)
        return float(x0), float(y0), float(x1 - x0), float(y1 - y0)

    def record(self) -> dict[str, Any]:
        """JSON-ready description of what ran (stored with every OCR result)."""
        return {
            "preprocess_version": PREPROCESS_VERSION,
            "quality": self.quality,
            "quality_reasons": self.quality_reasons,
            "original_size": list(self.original_size),
            "clean_size": [int(self.image.shape[1]), int(self.image.shape[0])],
            "to_original": [[round(float(v), 8) for v in row] for row in self.to_original],
            "steps": [asdict(s) for s in self.steps],
        }


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_image(data: bytes) -> tuple[np.ndarray, int]:
    """Decode PNG, JPEG or TIFF bytes to an RGB array; also return the EXIF orientation (1 to 8)."""
    with Image.open(io.BytesIO(data)) as im:
        orientation = int(im.getexif().get(274, 1) or 1)
        rgb = np.asarray(im.convert("RGB")).copy()
    return rgb, orientation if 1 <= orientation <= 8 else 1


# ---------------------------------------------------------------------------
# Geometry helpers. Each returns the new image and the 3x3 matrix old -> new pixel.
# ---------------------------------------------------------------------------

def _rot90(img: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
    """Rotate by k * 90 degrees counter-clockwise (numpy convention)."""
    h, w = img.shape[:2]
    k %= 4
    mats = {
        0: [[1, 0, 0], [0, 1, 0]],
        1: [[0, 1, 0], [-1, 0, w - 1]],
        2: [[-1, 0, w - 1], [0, -1, h - 1]],
        3: [[0, -1, h - 1], [1, 0, 0]],
    }
    return np.ascontiguousarray(np.rot90(img, k)), np.vstack([np.array(mats[k], float), [0, 0, 1]])


def _flip_lr(img: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    w = img.shape[1]
    return np.ascontiguousarray(img[:, ::-1]), np.array([[-1, 0, w - 1], [0, 1, 0], [0, 0, 1]], float)


def _exif_ops(img: np.ndarray, orientation: int) -> tuple[np.ndarray, np.ndarray]:
    """Apply EXIF orientation 1 to 8 (same result as PIL.ImageOps.exif_transpose)."""
    seq: dict[int, list[tuple[str, int]]] = {
        1: [], 2: [("flip", 0)], 3: [("rot", 2)], 4: [("rot", 2), ("flip", 0)],
        5: [("rot", 3), ("flip", 0)], 6: [("rot", 3)], 7: [("rot", 1), ("flip", 0)], 8: [("rot", 1)],
    }
    m = np.eye(3)
    for op, k in seq[orientation]:
        img, a = _rot90(img, k) if op == "rot" else _flip_lr(img)
        m = a @ m
    return img, m


def _rotate(img: np.ndarray, angle_deg: float, fill: int = 255) -> tuple[np.ndarray, np.ndarray]:
    """Rotate counter-clockwise by angle about the centre, enlarging the canvas (no cropping)."""
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), angle_deg, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(round(h * sin + w * cos)), int(round(h * cos + w * sin))
    m[0, 2] += nw / 2.0 - w / 2.0
    m[1, 2] += nh / 2.0 - h / 2.0
    out = cv2.warpAffine(img, m, (nw, nh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                         borderValue=fill)
    return out, np.vstack([m, [0, 0, 1]])


# ---------------------------------------------------------------------------
# Page detection
# ---------------------------------------------------------------------------

def _small(gray: np.ndarray, max_side: int = 1000) -> tuple[np.ndarray, float]:
    s = min(1.0, max_side / max(gray.shape))
    if s == 1.0:
        return gray, 1.0
    return cv2.resize(gray, (int(gray.shape[1] * s), int(gray.shape[0] * s)), interpolation=cv2.INTER_AREA), s


def page_fills_frame(gray: np.ndarray, paper_border_share: float) -> bool:
    """True when the outer border is almost all bright paper (a scan or a cropped photo)."""
    small, _ = _small(gray)
    t, _ = cv2.threshold(cv2.GaussianBlur(small, (5, 5), 0), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    h, w = small.shape
    b = max(2, int(0.03 * min(h, w)))
    ring = np.concatenate([small[:b].ravel(), small[-b:].ravel(), small[:, :b].ravel(), small[:, -b:].ravel()])
    return float((ring > t).mean()) >= paper_border_share


def _order_corners(pts: np.ndarray) -> np.ndarray:
    """Top-left, top-right, bottom-right, bottom-left."""
    pts = pts.reshape(4, 2).astype(np.float64)
    s, d = pts.sum(axis=1), np.diff(pts, axis=1).ravel()
    return np.array([pts[np.argmin(s)], pts[np.argmin(d)], pts[np.argmax(s)], pts[np.argmax(d)]])


def _plausible_quad(q: np.ndarray) -> bool:
    for i in range(4):
        a, b, c = q[i - 1], q[i], q[(i + 1) % 4]
        v1, v2 = a - b, c - b
        cosang = float(np.dot(v1, v2) / (np.linalg.norm(v1) * np.linalg.norm(v2) + 1e-9))
        if not 45.0 <= np.degrees(np.arccos(np.clip(cosang, -1, 1))) <= 135.0:
            return False
    return True


def find_page_quad(gray: np.ndarray, min_page_area: float, edge_margin: float = 0.005) -> np.ndarray | None:
    """Corners (4 x 2, original pixels, TL TR BR BL) of the page on a photo, or None.

    A quad with a corner on the frame edge is rejected: that is a page cut off by the photo
    (or no page at all), and its true corners are unknown.
    """
    small, s = _small(gray)
    blur = cv2.GaussianBlur(small, (5, 5), 0)
    _, bw = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15))
    bw = cv2.morphologyEx(cv2.morphologyEx(bw, cv2.MORPH_CLOSE, k), cv2.MORPH_OPEN, k)
    contours, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area = small.shape[0] * small.shape[1]
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:3]:
        if cv2.contourArea(c) < min_page_area * area:
            break
        hull = cv2.convexHull(c)
        peri = cv2.arcLength(hull, True)
        for eps in (0.01, 0.02, 0.03, 0.05):
            approx = cv2.approxPolyDP(hull, eps * peri, True)
            if len(approx) == 4 and cv2.isContourConvex(approx):
                q = _order_corners(approx)
                mh, mw = edge_margin * small.shape[0], edge_margin * small.shape[1]
                touches = ((q[:, 0] <= mw) | (q[:, 0] >= small.shape[1] - 1 - mw)
                           | (q[:, 1] <= mh) | (q[:, 1] >= small.shape[0] - 1 - mh)).any()
                if _plausible_quad(q) and not touches:
                    return q / s
    return None


def _flatten(img: np.ndarray, quad: np.ndarray, aspect: float | None) -> tuple[np.ndarray, np.ndarray]:
    tl, tr, br, bl = quad
    w = int(round(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl))))
    h = int(round(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr))))
    if aspect:
        if h >= w:
            h = int(round(w * aspect))  # portrait
        else:
            w = int(round(h * aspect))  # landscape
    dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float32)
    m = cv2.getPerspectiveTransform(quad.astype(np.float32), dst)
    out = cv2.warpPerspective(img, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    return out, m.astype(np.float64)


# ---------------------------------------------------------------------------
# Deskew, light, contrast, noise, size
# ---------------------------------------------------------------------------

def estimate_skew(gray: np.ndarray, max_deg: float) -> float:
    """Angle (degrees, counter-clockwise) that makes text lines horizontal.

    Projection-profile search: text lines give the sharpest row profile when level.
    Coarse 0.5-degree steps, then 0.1-degree steps around the best.
    """
    small, _ = _small(gray, 900)
    _, bw = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    def score(a: float) -> float:
        r, _ = _rotate(bw, a, fill=0)
        return float(np.var(r.sum(axis=1, dtype=np.float64)))

    coarse = np.arange(-max_deg, max_deg + 1e-9, 0.5)
    best = max(coarse, key=score)
    fine = np.arange(best - 0.5, best + 0.5 + 1e-9, 0.1)
    return round(float(max(fine, key=score)), 2)


def _illumination(gray: np.ndarray) -> np.ndarray:
    k = max(15, (gray.shape[1] // 30) | 1)
    bg = cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    bg = cv2.medianBlur(bg, 21)
    return cv2.divide(gray, np.maximum(bg, 1), scale=255)


def _contrast(gray: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
    lo, hi = (float(v) for v in np.percentile(gray, [1, 99]))
    if hi - lo < 10:
        return gray, {"skipped": "flat image", "p1": lo, "p99": hi}
    out = np.clip((gray.astype(np.float32) - lo) * (255.0 / (hi - lo)), 0, 255).astype(np.uint8)
    return out, {"p1": round(lo, 1), "p99": round(hi, 1)}


def _target_scale(gray: np.ndarray, dpi: int) -> float:
    h, w = gray.shape
    inches = A4_SHORT_IN if w <= h else A4_LONG_IN
    return dpi * inches / w


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def preprocess(image: np.ndarray, *, exif_orientation: int = 1, config: PreprocessConfig | None = None,
               orientation_classifier: OrientationClassifier | None = None) -> CleanResult:
    """Clean one page image. `image` is RGB (H x W x 3) or greyscale uint8; it is not modified."""
    cfg = config or PreprocessConfig()
    src = np.array(image, copy=True)
    h0, w0 = src.shape[:2]
    gray = src if src.ndim == 2 else cv2.cvtColor(src, cv2.COLOR_RGB2GRAY)
    to_clean = np.eye(3)
    steps: list[StepRecord] = []
    quality, reasons = OK, []

    def run(name: str, enabled: bool, fn: Callable[[], StepRecord]) -> None:
        t = time.perf_counter()
        rec = fn() if enabled else StepRecord(name, False, "disabled in config")
        rec.ms = round((time.perf_counter() - t) * 1000, 2)
        steps.append(rec)

    def step_exif() -> StepRecord:
        nonlocal gray, to_clean
        if exif_orientation == 1:
            return StepRecord("exif", False, "orientation 1 (upright)")
        gray, m = _exif_ops(gray, exif_orientation)
        to_clean = m @ to_clean
        return StepRecord("exif", True, params={"orientation": exif_orientation})

    def step_orientation() -> StepRecord:
        nonlocal gray, to_clean
        if orientation_classifier is None:
            return StepRecord("orientation", False, "no classifier supplied")
        k = int(orientation_classifier(gray)) % 4
        if k == 0:
            return StepRecord("orientation", False, "already upright", {"quarter_turns": 0})
        gray, m = _rot90(gray, k)
        to_clean = m @ to_clean
        return StepRecord("orientation", True, params={"quarter_turns": k})

    def step_page() -> StepRecord:
        nonlocal gray, to_clean, quality
        if page_fills_frame(gray, cfg.paper_border_share):
            return StepRecord("page", False, "page fills the frame")
        quad = find_page_quad(gray, cfg.min_page_area, cfg.edge_margin)
        if quad is None:
            quality = LOW_QUALITY
            reasons.append("page corners not found on a photo with visible background (or page cut off)")
            return StepRecord("page", False, "page corners not found")
        gray, m = _flatten(gray, quad, cfg.page_aspect)
        to_clean = m @ to_clean
        return StepRecord("page", True, params={"corners": [[round(float(v), 1) for v in p] for p in quad],
                                                "aspect": cfg.page_aspect})

    def step_deskew() -> StepRecord:
        nonlocal gray, to_clean
        angle = estimate_skew(gray, cfg.max_skew_deg)
        if abs(angle) < 0.05:
            return StepRecord("deskew", False, "no skew", {"angle_deg": angle})
        gray, m = _rotate(gray, angle)
        to_clean = m @ to_clean
        return StepRecord("deskew", True, params={"angle_deg": angle})

    def step_illumination() -> StepRecord:
        nonlocal gray
        gray = _illumination(gray)
        return StepRecord("illumination", True)

    def step_contrast() -> StepRecord:
        nonlocal gray
        gray, params = _contrast(gray)
        return StepRecord("contrast", "skipped" not in params, params.pop("skipped", ""), params)

    def step_denoise() -> StepRecord:
        nonlocal gray
        gray = cv2.medianBlur(gray, 3)
        return StepRecord("denoise", True, params={"median_ksize": 3})

    def step_resize() -> StepRecord:
        nonlocal gray, to_clean
        s = _target_scale(gray, cfg.target_dpi)
        if abs(s - 1.0) <= 0.05:
            return StepRecord("resize", False, "already near target", {"scale": round(s, 4)})
        interp = cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC
        gray = cv2.resize(gray, (int(round(gray.shape[1] * s)), int(round(gray.shape[0] * s))), interpolation=interp)
        to_clean = np.diag([s, s, 1.0]) @ to_clean
        return StepRecord("resize", True, params={"scale": round(s, 4), "target_dpi": cfg.target_dpi})

    run("exif", cfg.exif, step_exif)
    run("orientation", cfg.orientation, step_orientation)
    run("page", cfg.page, step_page)
    run("deskew", cfg.deskew, step_deskew)
    run("illumination", cfg.illumination, step_illumination)
    run("contrast", cfg.contrast, step_contrast)
    run("denoise", cfg.denoise, step_denoise)
    run("resize", cfg.resize, step_resize)

    if min(gray.shape) < 500:
        quality = LOW_QUALITY
        reasons.append(f"page too small after cleanup ({gray.shape[1]} x {gray.shape[0]} px)")
    return CleanResult(image=np.ascontiguousarray(gray), to_original=np.linalg.inv(to_clean),
                       original_size=(w0, h0), steps=steps, quality=quality, quality_reasons=reasons)


def encode_png(gray: np.ndarray) -> bytes:
    """PNG bytes of a cleaned image (stored as a new file; the original is never overwritten)."""
    ok, buf = cv2.imencode(".png", gray)
    if not ok:
        raise ValueError("PNG encoding failed")
    return buf.tobytes()
