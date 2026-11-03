"""Augmentation pipeline (Phase 10): reproducible from the recipe, boxes follow the page."""

from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from ml.data.augment.ops import OPS
from ml.data.augment.pipeline import added_marks, apply, encode, map_boxes, sample_recipe, seed_for


def page(w: int = 620, h: int = 877) -> np.ndarray:
    """A small white page with text lines and one solid block at a known place."""
    img = np.full((h, w, 3), 255, np.uint8)
    for i in range(12):
        cv2.putText(img, f"{i + 1}. Field number {i}: value {1000 + i}", (40, 80 + 45 * i), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, (0, 0, 0), 1, cv2.LINE_AA)
    img[600:640, 200:400] = 0
    return img


BLOCK = [200, 600, 400, 640]


def recipe_with(*ops: dict) -> dict:
    return {"version": "1", "seed": 0, "kind": "photo", "ops": list(ops)}


def test_same_recipe_gives_the_same_bytes_and_survives_json() -> None:
    p = page()
    for i in range(12):
        r = sample_recipe(seed_for("t", i))
        a = encode(apply(p, r))
        b = encode(apply(p, json.loads(json.dumps(r))))  # the recorded recipe rebuilds the file
        assert a == b, r


def test_different_seeds_give_different_images_and_both_kinds_occur() -> None:
    p = page()
    rs = [sample_recipe(seed_for("k", i)) for i in range(40)]
    assert {r["kind"] for r in rs} == {"photo", "scan"}
    assert len({encode(apply(p, r)) for r in rs[:6]}) == 6
    assert {o["op"] for r in rs for o in r["ops"]} == set(OPS)  # every operation is used


def test_scan_recipes_are_flat_grey_and_keep_the_page_size() -> None:
    p = page()
    r = sample_recipe(seed_for("scan"), kind="scan")
    img = apply(p, r)
    assert img.shape == p.shape and np.array_equal(img[..., 0], img[..., 2])
    assert not {"lighting", "shadow", "crumple"} & {o["op"] for o in r["ops"]}


@pytest.mark.parametrize("kind", ["photo", "scan"])
def test_boxes_follow_the_page_through_the_geometry(kind: str) -> None:
    p = page()
    for i in range(8):
        r = sample_recipe(seed_for("box", kind, i), kind=kind)
        geo = recipe_with(*[o for o in r["ops"] if o["op"] in ("perspective", "crumple")])
        img = apply(p, geo)
        x0, y0, x1, y1 = map_boxes(geo, [BLOCK], (p.shape[1], p.shape[0]))[0]
        inner = img[int(y0) + 6:int(y1) - 6, int(x0) + 6:int(x1) - 6]
        assert inner.size and inner.mean() < 60, (i, [o["op"] for o in geo["ops"]])  # still on the black block
        ring = img[int(y1) + 8:int(y1) + 14, int(x0):int(x1)]
        assert ring.mean() > 150  # and not much bigger than it


def test_a_stamp_is_recorded_as_an_added_mark_and_reads_synthetic() -> None:
    p = np.full((877, 620, 3), 255, np.uint8)
    st = {"op": "stamp", "params": {"seed": 1, "shape": "round", "size": 0.2, "x": 0.5, "y": 0.5, "angle": 0.0,
                                    "opacity": 0.9, "dropout": 0.0, "ink": [40, 60, 160]}}
    r = recipe_with(st)
    img = apply(p, r)
    [mark] = added_marks(r, (620, 877))
    x0, y0, x1, y1 = mark["box"]
    assert mark["kind"] == "stamp" and (x1 - x0) == pytest.approx(124, abs=1)
    inside = img[int(y0):int(y1), int(x0):int(x1)]
    assert (inside[..., 2].astype(int) - inside[..., 0] > 40).any()  # blue ink inside the box
    assert img[:int(y0) - 5].min() == 255  # nothing outside it


def test_photometric_steps_do_not_move_boxes() -> None:
    r = recipe_with({"op": "blur", "params": {"kind": "gauss", "sigma": 1.0}}, {"op": "jpeg", "params": {"quality": 40}})
    assert map_boxes(r, [BLOCK], (620, 877)) == [[float(v) for v in BLOCK]]


def test_the_final_file_is_a_jpeg_of_the_output_size() -> None:
    p = page()
    r = sample_recipe(seed_for("size"), kind="photo")
    img = apply(p, r)
    out = cv2.imdecode(np.frombuffer(encode(img), np.uint8), cv2.IMREAD_COLOR)
    assert out.shape == img.shape and encode(img)[:2] == b"\xff\xd8"
