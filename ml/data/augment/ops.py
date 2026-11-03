"""Augmentation operations (Phase 10). Each one is a pure function of the image and its params.

Params are plain JSON values (numbers rounded to 6 places), and every random field an
operation needs is drawn from an integer `seed` inside its params. So a recorded recipe rebuilds
the same image, byte for byte, with the same pinned libraries (NumPy, OpenCV).

Geometry: an operation that moves pixels also maps points, so field boxes can follow the page:
`map_points(name, params, pts, size)` returns where input points land in the output image.

Everything here is image processing on synthetic pages. A "stamp" is a made-up seal that reads
SYNTHETIC; it imitates no real office.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import cv2
import numpy as np

cv2.setNumThreads(1)

Img = np.ndarray  # H x W x 3, uint8 RGB
Params = dict[str, Any]


def _f(img: Img) -> np.ndarray:
    return img.astype(np.float32)


def _u8(img: np.ndarray) -> Img:
    return np.clip(img, 0, 255).astype(np.uint8)


def is_gray(img: Img) -> bool:
    """A grey page (after `gray`): three equal channels. Sensor and file steps keep it grey."""
    return bool(np.array_equal(img[..., 0], img[..., 1]) and np.array_equal(img[..., 1], img[..., 2]))


# ---- paper (before the camera) -----------------------------------------------------------

def stamp(img: Img, p: Params) -> Img:
    """A synthetic round or square seal in ink, partly faded, at p["x"], p["y"] (shares of the page)."""
    h, w = img.shape[:2]
    rng = np.random.default_rng(p["seed"])
    r = int(p["size"] * w / 2)
    layer = np.zeros((2 * r + 8, 2 * r + 8), np.uint8)
    c = r + 4
    thick = max(2, r // 18)
    if p["shape"] == "round":
        cv2.circle(layer, (c, c), r, 255, thick)
        cv2.circle(layer, (c, c), int(r * 0.78), 255, max(1, thick // 2))
    else:
        cv2.rectangle(layer, (4, int(c - r * 0.6)), (2 * r + 4, int(c + r * 0.6)), 255, thick)
    scale = r / 95
    for text, dy in (("SYNTHETIC", -0.12), ("SEAL", 0.28)):
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_DUPLEX, scale, max(1, thick // 2))
        cv2.putText(layer, text, (c - tw // 2, int(c + dy * r + th / 2)), cv2.FONT_HERSHEY_DUPLEX, scale, 255,
                    max(1, thick // 2), cv2.LINE_AA)
    m = cv2.getRotationMatrix2D((c, c), p["angle"], 1.0)
    layer = cv2.warpAffine(layer, m, layer.shape[::-1]).astype(np.float32) / 255
    layer *= (rng.random(layer.shape) > p["dropout"]).astype(np.float32)  # uneven ink
    layer = cv2.GaussianBlur(layer, (0, 0), 0.8) * p["opacity"]
    x0, y0 = int(p["x"] * w) - c, int(p["y"] * h) - c
    out = _f(img)
    a0, b0 = max(0, x0), max(0, y0)
    a1, b1 = min(w, x0 + layer.shape[1]), min(h, y0 + layer.shape[0])
    if a1 <= a0 or b1 <= b0:
        return img.copy()
    alpha = layer[b0 - y0:b1 - y0, a0 - x0:a1 - x0, None]
    ink = np.array(p["ink"], np.float32)
    out[b0:b1, a0:a1] = out[b0:b1, a0:a1] * (1 - alpha) + ink * alpha
    return _u8(out)


def fold(img: Img, p: Params) -> Img:
    """Fold lines: a dark crease with a lighter band beside it, across or down the page."""
    h, w = img.shape[:2]
    out = _f(img)
    for f in p["folds"]:
        n = w if f["axis"] == "x" else h
        pos = f["pos"] * n
        d = np.abs(np.arange(n, dtype=np.float32) - pos)
        crease = 1 - f["depth"] * np.exp(-(d / f["width"]) ** 2)
        band = 1 + 0.06 * np.exp(-((np.arange(n) - pos - 4 * f["width"]) / (6 * f["width"])) ** 2)
        prof = (crease * band).astype(np.float32)
        out *= prof[None, :, None] if f["axis"] == "x" else prof[:, None, None]
    return _u8(out)


def _crumple_field(h: int, w: int, p: Params) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(p["seed"])
    gx, gy = (rng.normal(0, 1, (p["grid"], p["grid"])).astype(np.float32) for _ in range(2))
    amp = p["amp"] * w
    dx = cv2.resize(gx, (w, h), interpolation=cv2.INTER_CUBIC) * amp
    dy = cv2.resize(gy, (w, h), interpolation=cv2.INTER_CUBIC) * amp
    return dx, dy


def crumple(img: Img, p: Params) -> Img:
    """Crumpled, then flattened paper: a small smooth warp, faint broad shading, and a few sharp
    creases at random angles (each a thin dark line with a light edge)."""
    h, w = img.shape[:2]
    dx, dy = _crumple_field(h, w, p)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    out = _f(cv2.remap(img, xx - dx, yy - dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))
    rng = np.random.default_rng(p["seed"] + 1)
    broad = cv2.resize(rng.normal(0, 1, (3, 3)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    shade = 1 + np.float32(p["shade"]) * 0.04 * broad
    for _ in range(p["creases"]):
        x0, y0 = rng.uniform(0, w), rng.uniform(0, h)
        ang = rng.uniform(0, np.pi)
        n = np.array([-np.sin(ang), np.cos(ang)], np.float32)  # distance to the crease line
        d = (xx - x0) * n[0] + (yy - y0) * n[1]
        along = (xx - x0) * n[1] - (yy - y0) * n[0]
        reach = np.exp(-(along / (rng.uniform(0.15, 0.5) * max(w, h))) ** 2)  # creases fade out
        shade *= 1 - 0.12 * np.exp(-(d / 1.5) ** 2) * reach + 0.04 * np.exp(-((d - 4) / 3) ** 2) * reach
    return _u8(out * shade[..., None])


# ---- camera ------------------------------------------------------------------------------

def _persp_matrix(h: int, w: int, p: Params) -> tuple[np.ndarray, int, int]:
    cw, ch = int(w * p["margin"]), int(h * p["margin"])
    ox, oy = (cw - w) / 2, (ch - h) / 2
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    j = np.array(p["jitter"], np.float32).reshape(4, 2) * [w, h]
    dst = src + [ox, oy] + j
    ang = np.deg2rad(p["angle"])
    rot = np.array([[np.cos(ang), -np.sin(ang)], [np.sin(ang), np.cos(ang)]], np.float32)
    dst = ((dst - [cw / 2, ch / 2]) @ rot.T + [cw / 2, ch / 2]).astype(np.float32)
    return cv2.getPerspectiveTransform(src, dst), cw, ch


def perspective(img: Img, p: Params) -> Img:
    """The page seen at an angle on a desk (p["desk"] RGB), on a canvas p["margin"] times larger."""
    h, w = img.shape[:2]
    m, cw, ch = _persp_matrix(h, w, p)
    desk = np.full((ch, cw, 3), p["desk"], np.float32)
    rng = np.random.default_rng(p["seed"])
    desk += cv2.resize(rng.normal(0, 12, (ch // 50 + 1, cw // 50 + 1)).astype(np.float32), (cw, ch))[..., None]
    warped = cv2.warpPerspective(_f(img), m, (cw, ch), flags=cv2.INTER_LINEAR)
    mask = cv2.warpPerspective(np.ones((h, w), np.float32), m, (cw, ch), flags=cv2.INTER_LINEAR)[..., None]
    return _u8(warped * mask + desk * (1 - mask))


def lighting(img: Img, p: Params) -> Img:
    """Daylight, tube light or low light: overall gain, colour cast, gradient and vignette."""
    h, w = img.shape[:2]
    xs = (np.arange(w, dtype=np.float32) / w - 0.5)[None, :]
    ys = (np.arange(h, dtype=np.float32) / h - 0.5)[:, None]
    light = np.float32(p["gain"]) * (1 + np.float32(p["gx"]) * xs + np.float32(p["gy"]) * ys)
    light *= 1 - np.float32(p["vignette"]) * (xs**2 + ys**2) * 2
    if p["kind"] == "tube":  # mains flicker shows as faint bands on a rolling shutter
        light *= 1 + np.float32(0.025) * np.sin((ys + 0.5) * np.float32(p["bands"] * 2 * np.pi))
    return _u8(_f(img) * light[..., None] * np.array(p["cast"], np.float32))


def shadow(img: Img, p: Params) -> Img:
    """A soft shadow (a hand or the phone) coming in from one edge: a wide ellipse, blurred."""
    h, w = img.shape[:2]
    k = 8  # the soft edge is wide, so draw and blur it at 1/8 size
    mask = np.zeros((h // k + 1, w // k + 1), np.float32)
    cx, cy = p["centre"]
    cv2.ellipse(mask, (int(cx * w / k), int(cy * h / k)), (int(p["axes"][0] * w / k), int(p["axes"][1] * h / k)),
                p["angle"], 0, 360, 1.0, -1)
    mask = cv2.resize(cv2.GaussianBlur(mask, (0, 0), p["soft"] * w / k), (w, h), interpolation=cv2.INTER_LINEAR)
    return _u8(_f(img) * (1 - np.float32(p["dark"]) * mask)[..., None])


# ---- optics, sensor, file -----------------------------------------------------------------

def blur(img: Img, p: Params) -> Img:
    """Out of focus (Gaussian or disk) or hand shake (a short line kernel)."""
    if p["kind"] == "gauss":
        return cv2.GaussianBlur(img, (0, 0), p["sigma"])
    k = int(p["size"]) | 1
    kernel = np.zeros((k, k), np.float32)
    if p["kind"] == "disk":
        cv2.circle(kernel, (k // 2, k // 2), k // 2, 1.0, -1)
    else:  # motion
        kernel[k // 2, :] = 1.0
        kernel = cv2.warpAffine(kernel, cv2.getRotationMatrix2D((k / 2 - 0.5, k / 2 - 0.5), p["angle"], 1.0), (k, k))
    kernel /= max(float(kernel.sum()), 1e-6)
    return cv2.filter2D(img, -1, kernel)


def downscale(img: Img, p: Params) -> Img:
    """A low-resolution camera or a zoomed-out photo: down, then back up to the same size."""
    h, w = img.shape[:2]
    small = cv2.resize(img, (max(1, int(w * p["factor"])), max(1, int(h * p["factor"]))), interpolation=cv2.INTER_AREA)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)


def noise(img: Img, p: Params) -> Img:
    """Sensor noise: Gaussian, plus noise that grows with brightness (shot noise)."""
    rng = np.random.default_rng(p["seed"])
    grey = is_gray(img)
    x = _f(img[..., :1] if grey else img)
    x += rng.standard_normal(x.shape, dtype=np.float32) * np.float32(p["sigma"])
    x += rng.standard_normal(x.shape, dtype=np.float32) * np.sqrt(np.maximum(x, 0)) * np.float32(p["shot"])
    x = _u8(x)
    return np.repeat(x, 3, axis=2) if grey else x


def jpeg(img: Img, p: Params) -> Img:
    """A JPEG round trip at a low quality (messaging apps, old phones)."""
    grey = is_gray(img)
    src = np.ascontiguousarray(img[..., 0] if grey else img[..., ::-1])
    ok, buf = cv2.imencode(".jpg", src, [cv2.IMWRITE_JPEG_QUALITY, int(p["quality"])])
    assert ok
    if grey:
        return np.repeat(cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE)[..., None], 3, axis=2)
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)[..., ::-1].copy()


def gray(img: Img, p: Params) -> Img:
    """A greyscale scan (kept as three equal channels)."""
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    g = _u8((_f(g) - 128) * p["contrast"] + 128 + p["bright"])
    return np.repeat(g[..., None], 3, axis=2)


OPS: dict[str, Callable[[Img, Params], Img]] = {
    "stamp": stamp, "fold": fold, "crumple": crumple, "perspective": perspective, "lighting": lighting,
    "shadow": shadow, "blur": blur, "downscale": downscale, "noise": noise, "jpeg": jpeg, "gray": gray,
}


def output_size(name: str, p: Params, size: tuple[int, int]) -> tuple[int, int]:
    """(width, height) after the operation."""
    w, h = size
    if name == "perspective":
        return int(w * p["margin"]), int(h * p["margin"])
    return w, h


def map_points(name: str, p: Params, pts: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Where points (N x 2, input pixels) land in the output. Only perspective and crumple move pixels."""
    w, h = size
    if name == "perspective":
        m, _, _ = _persp_matrix(h, w, p)
        return cv2.perspectiveTransform(pts.reshape(-1, 1, 2).astype(np.float32), m).reshape(-1, 2)
    if name == "crumple":
        dx, dy = _crumple_field(h, w, p)
        xi = np.clip(pts[:, 0].astype(int), 0, w - 1)
        yi = np.clip(pts[:, 1].astype(int), 0, h - 1)
        return np.stack([pts[:, 0] + dx[yi, xi], pts[:, 1] + dy[yi, xi]], axis=1)  # first-order inverse of the remap
    return pts.astype(np.float32)
