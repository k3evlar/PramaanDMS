"""Capture tags and condition words (Phase 10).

Every printed page carries a small QR code (or a loose tag card is placed beside it) with
`PRM-CAP1|<version_id>|<page>` and, for a sheet meant for a hand pen edit, `|pen:<field>`. The
ingest tool reads it to match a photo to its source page without guessing.

Conditions come from the inbox folder name, `<device>__<light>__<angle>[__<condition>...]`,
using only the words below, so every capture is tagged the same way.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import cv2
import numpy as np

PREFIX = "PRM-CAP1"
# Captures come only from these splits: they are for validation and testing, never training (D119).
EVAL_SPLITS = ("val", "test", "test_unseen")
LIGHTS = ("daylight", "tube", "low", "flash", "scanner")
ANGLES = ("flat", "angled")
CONDITIONS = ("folded", "crumpled", "shadow", "glare", "blur", "partial", "pen_edit")
DEVICE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")


@dataclass(frozen=True)
class Tag:
    version_id: str
    page: int
    pen_field: str | None = None

    def payload(self) -> str:
        return f"{PREFIX}|{self.version_id}|{self.page}" + (f"|pen:{self.pen_field}" if self.pen_field else "")


def parse(payload: str) -> Tag | None:
    parts = payload.strip().split("|")
    if len(parts) not in (3, 4) or parts[0] != PREFIX or not parts[2].isdigit():
        return None
    pen = None
    if len(parts) == 4:
        if not parts[3].startswith("pen:"):
            return None
        pen = parts[3][4:]
    return Tag(parts[1], int(parts[2]), pen)


def qr_image(tag: Tag, module_px: int = 8) -> np.ndarray:
    """The tag as a black and white QR image (with its quiet zone), `module_px` pixels a module."""
    qr = cv2.QRCodeEncoder.create().encode(tag.payload())
    return cv2.resize(qr, (qr.shape[1] * module_px, qr.shape[0] * module_px), interpolation=cv2.INTER_NEAREST)


def read_tags(img: np.ndarray) -> list[Tag]:
    """Every capture tag found in an image (RGB or grey). Tries the full image and smaller copies,
    because a phone photo can be larger than the QR detector handles well."""
    gray = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    # Two detectors: the ArUco-based one reads more blurred and dark tags, the classic one some others.
    dets = (cv2.QRCodeDetectorAruco(), cv2.QRCodeDetector())
    found: dict[str, Tag] = {}
    for side in (None, 2400, 1600, 1000):
        g = gray
        if side and max(gray.shape) > side:
            s = side / max(gray.shape)
            g = cv2.resize(gray, (int(gray.shape[1] * s), int(gray.shape[0] * s)), interpolation=cv2.INTER_AREA)
        elif side:
            continue
        for det in dets:
            ok, texts, _, _ = det.detectAndDecodeMulti(g)
            if not ok:
                text, _, _ = det.detectAndDecode(g)
                texts = [text] if text else []
            for t in texts:
                tag = parse(t) if t else None
                if tag:
                    found[t] = tag
            if found:
                return list(found.values())
    return list(found.values())


@dataclass(frozen=True)
class Conditions:
    device: str
    light: str
    angle: str
    conditions: tuple[str, ...]

    @property
    def kind(self) -> str:
        return "scan" if self.light == "scanner" else "photo"


def parse_folder(name: str) -> Conditions:
    """`phone1-redmi12__tube__angled__folded` -> Conditions. Raises ValueError with a plain reason."""
    parts = name.split("__")
    if len(parts) < 3:
        raise ValueError(f"folder {name!r}: expected <device>__<light>__<angle>[__<condition>...]")
    device, light, angle, *rest = parts
    if not DEVICE.match(device):
        raise ValueError(f"folder {name!r}: device {device!r} must be lower-case letters, digits and dashes")
    if light not in LIGHTS:
        raise ValueError(f"folder {name!r}: light {light!r} is not one of {', '.join(LIGHTS)}")
    if angle not in ANGLES:
        raise ValueError(f"folder {name!r}: angle {angle!r} is not one of {', '.join(ANGLES)}")
    bad = [c for c in rest if c not in CONDITIONS]
    if bad:
        raise ValueError(f"folder {name!r}: unknown condition {bad[0]!r}; use {', '.join(CONDITIONS)}")
    return Conditions(device, light, angle, tuple(sorted(set(rest))))
