"""Augmentation recipes (Phase 10): sample, apply, map boxes, encode.

A recipe is a JSON list of operations in the order a real capture goes through them:
paper (stamp, fold, crumple), camera (perspective), light (lighting, shadow), optics (blur),
sensor (downscale, noise), file (jpeg). A "scan" recipe is flat and grey with no desk, light or
shadow. `sample_recipe(seed)` draws one; `apply(page, recipe)` makes the image; the same recipe
always gives the same bytes with the pinned NumPy and OpenCV (D119).

The recipe records what was done, so labels can follow: a stamp is an added mark (its box is
kept), and field boxes are moved with `map_boxes`.
"""

from __future__ import annotations

import hashlib
from typing import Any

import cv2
import numpy as np

from .ops import OPS, Img, is_gray, map_points, output_size

AUGMENT_VERSION = "1"
JPEG_QUALITY = 92  # final file; the recipe's own jpeg step (if any) is the low-quality one
INKS = {"blue": [40, 60, 160], "violet": [90, 50, 140], "red": [170, 40, 40]}


def seed_for(*parts: object) -> int:
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:8], "big")


def _r(x: float) -> float:
    return round(float(x), 6)


def sample_recipe(seed: int, kind: str | None = None) -> dict[str, Any]:
    """Draw one recipe. `kind` is "photo" or "scan"; None picks one (photo 3 times in 4)."""
    rng = np.random.default_rng(seed)
    kind = kind or ("photo" if rng.random() < 0.75 else "scan")
    sub = lambda: int(rng.integers(0, 2**31 - 1))  # noqa: E731 - seeds for the operations' own random fields
    ops: list[dict[str, Any]] = []
    add = lambda name, **p: ops.append({"op": name, "params": p})  # noqa: E731

    if rng.random() < 0.15:
        add("stamp", seed=sub(), shape=str(rng.choice(["round", "square"])), size=_r(rng.uniform(0.12, 0.2)),
            x=_r(rng.uniform(0.15, 0.85)), y=_r(rng.uniform(0.6, 0.92)), angle=_r(rng.uniform(-25, 25)),
            opacity=_r(rng.uniform(0.5, 0.85)), dropout=_r(rng.uniform(0.05, 0.3)),
            ink=INKS[str(rng.choice(list(INKS)))])
    if rng.random() < 0.3:
        folds = [{"axis": str(rng.choice(["x", "y"])), "pos": _r(rng.uniform(0.3, 0.7)), "depth": _r(rng.uniform(0.08, 0.25)),
                  "width": _r(rng.uniform(2, 6))} for _ in range(int(rng.integers(1, 3)))]
        add("fold", folds=folds)
    if kind == "photo" and rng.random() < 0.2:
        add("crumple", seed=sub(), grid=int(rng.integers(4, 7)), amp=_r(rng.uniform(0.001, 0.004)),
            shade=_r(rng.uniform(0.5, 1.5)), creases=int(rng.integers(3, 9)))

    if kind == "photo":
        add("perspective", seed=sub(), margin=_r(rng.uniform(1.06, 1.16)),
            jitter=[_r(v) for v in rng.uniform(-0.045, 0.045, 8)], angle=_r(rng.uniform(-6, 6)),
            desk=[_r(v) for v in rng.uniform([90, 80, 60], [180, 160, 140])])
        light = str(rng.choice(["daylight", "tube", "low"], p=[0.45, 0.35, 0.2]))
        cast = {"daylight": [1.04, 1.0, 0.93], "tube": [0.94, 1.02, 1.04], "low": [1.05, 0.98, 0.85]}[light]
        add("lighting", kind=light, gain=_r(rng.uniform(0.35, 0.6) if light == "low" else rng.uniform(0.8, 1.05)),
            gx=_r(rng.uniform(-0.3, 0.3)), gy=_r(rng.uniform(-0.3, 0.3)), vignette=_r(rng.uniform(0.1, 0.35)),
            cast=[_r(c * rng.uniform(0.98, 1.02)) for c in cast], bands=_r(rng.uniform(3, 9)))
        if rng.random() < 0.35:
            edge = int(rng.integers(0, 4))  # the shadow comes in from the bottom, right, top or left
            along = rng.uniform(0.2, 0.8)
            centre = [[along, 1.05], [1.05, along], [along, -0.05], [-0.05, along]][edge]
            add("shadow", centre=[_r(c) for c in centre], axes=[_r(rng.uniform(0.25, 0.5)), _r(rng.uniform(0.15, 0.35))],
                angle=_r(rng.uniform(0, 180)), dark=_r(rng.uniform(0.12, 0.35)), soft=_r(rng.uniform(0.04, 0.09)))
    else:
        add("perspective", seed=sub(), margin=1.0, jitter=[_r(v) for v in rng.uniform(-0.004, 0.004, 8)],
            angle=_r(rng.uniform(-1.5, 1.5)), desk=[245.0, 245.0, 245.0])
        add("gray", contrast=_r(rng.uniform(0.9, 1.15)), bright=_r(rng.uniform(-12, 8)))

    b = rng.random()
    if b < 0.45:
        add("blur", kind="gauss", sigma=_r(rng.uniform(0.4, 1.8)))
    elif b < 0.65 and kind == "photo":
        add("blur", kind="motion", size=int(rng.integers(3, 10)), angle=_r(rng.uniform(0, 180)))
    elif b < 0.75:
        add("blur", kind="disk", size=int(rng.integers(3, 6)))
    if rng.random() < 0.3:
        add("downscale", factor=_r(rng.uniform(0.45, 0.8)))
    low = any(o["op"] == "lighting" and o["params"]["kind"] == "low" for o in ops)
    add("noise", seed=sub(), sigma=_r(rng.uniform(4, 10) if low else rng.uniform(1, 5)), shot=_r(rng.uniform(0, 0.4)))
    if rng.random() < 0.4:
        add("jpeg", quality=int(rng.integers(35, 80)))
    return {"version": AUGMENT_VERSION, "seed": seed, "kind": kind, "ops": ops}


def apply(page: Img, recipe: dict[str, Any]) -> Img:
    img = page
    for o in recipe["ops"]:
        img = OPS[o["op"]](img, o["params"])
    return img


def map_boxes(recipe: dict[str, Any], boxes: list[list[float]], size: tuple[int, int]) -> list[list[float]]:
    """Field boxes [x0, y0, x1, y1] on the input page (pixels, `size` = (w, h)) as the bounding
    boxes of their corners in the output image."""
    if not boxes:
        return []
    pts = np.array([[x, y] for x0, y0, x1, y1 in boxes for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))], np.float32)
    for o in recipe["ops"]:
        pts = map_points(o["op"], o["params"], pts, size)
        size = output_size(o["op"], o["params"], size)
    q = pts.reshape(-1, 4, 2)
    return [[round(float(v), 1) for v in (*c.min(axis=0), *c.max(axis=0))] for c in q]


def added_marks(recipe: dict[str, Any], size: tuple[int, int]) -> list[dict[str, Any]]:
    """Marks the recipe put on the paper (stamps), with their box in the output image."""
    w, h = size
    out = []
    for o in recipe["ops"]:
        if o["op"] == "stamp":
            p = o["params"]
            r = p["size"] * w / 2
            out.append({"kind": "stamp", "box": map_boxes(recipe, [[p["x"] * w - r, p["y"] * h - r, p["x"] * w + r, p["y"] * h + r]], size)[0]})
    return out


def encode(img: Img) -> bytes:
    """The final JPEG, written by OpenCV so the bytes do not depend on the Pillow version.
    A grey scan is written as a one-channel JPEG, as scanners do."""
    src = img[..., 0] if is_gray(img) else img[..., ::-1]
    ok, buf = cv2.imencode(".jpg", np.ascontiguousarray(src), [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    assert ok
    return buf.tobytes()
