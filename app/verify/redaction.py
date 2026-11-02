"""Find blacked-out text on a page image (Phase 8, FR-21, D47). Worker side: needs OpenCV.

A redaction box is one solid dark rectangle about one text line high and wider than it is tall.
Printed letters, table lines, stamps and signatures are strokes: an opening with a square about
0.4% of the page height wipes them out and leaves solid areas, even where a box touches the text
next to it. Shapes touching the image edge are skipped, so a dark background around a
photographed page is not taken for a box.

Sizes are fractions of the page height, so the rule works on renders and photos alike.
"""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

REDACTION_VERSION = "1"
DARK = 90  # gray level at or below which a pixel counts as ink
MIN_FILL = 0.88  # share of the bounding box that must stay dark after the opening
STROKE = 0.004  # opening square side as a share of page height (thicker than any printed stroke)
MIN_H, MAX_H = 0.007, 0.03  # box height as a share of page height (one text line)
MIN_ASPECT = 1.8  # width / height
MAX_W = 0.75  # box width as a share of page width


def find_boxes(gray: np.ndarray) -> list[list[int]]:
    """[x0, y0, x1, y1] of each redaction-like box, in the image's pixels."""
    h, w = gray.shape[:2]
    dark = (gray <= DARK).astype(np.uint8)
    # Close pin-holes left by scanning noise or JPEG, without joining separate letters.
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    k = max(3, round(STROKE * h))
    dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(dark, connectivity=8)
    out = []
    for i in range(1, n):
        x, y, bw, bh, area = (int(v) for v in stats[i])
        if x == 0 or y == 0 or x + bw >= w or y + bh >= h:
            continue
        if not (MIN_H * h <= bh <= MAX_H * h) or bw < MIN_ASPECT * bh or bw > MAX_W * w:
            continue
        if area < MIN_FILL * bw * bh:
            continue
        out.append([x, y, x + bw, y + bh])
    return out


def describe() -> dict[str, Any]:
    return {"version": REDACTION_VERSION, "dark": DARK, "stroke": STROKE, "min_fill": MIN_FILL, "min_h": MIN_H, "max_h": MAX_H,
            "min_aspect": MIN_ASPECT, "max_w": MAX_W}
