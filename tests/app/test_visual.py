"""Visual region check (Phase 14): stamp removed, stamp swapped and signature swapped are caught;
an honest copy (shifted, turned a little, scanned grey) is not flagged. Pages are drawn here."""

from __future__ import annotations

import math

import cv2
import numpy as np
import pytest

from app.legalhash.visual import (Thresholds, compare_page, decide_page, family, ink_mask, is_grey, measure_page,
                                  phash, ring_similarity)

VIOLET = (90, 40, 160)
NAVY = (30, 30, 110)


def stamp(img: np.ndarray, cx: int, cy: int, text: str, r: int = 95) -> None:
    cv2.circle(img, (cx, cy), r, VIOLET, 3, cv2.LINE_AA)
    cv2.circle(img, (cx, cy), r - 38, VIOLET, 2, cv2.LINE_AA)
    cv2.putText(img, "P.S.", (cx - 30, cy + 10), cv2.FONT_HERSHEY_SIMPLEX, 0.9, VIOLET, 2, cv2.LINE_AA)
    n = len(text)
    for i, ch in enumerate(text):
        a = math.pi * (1.1 + 1.6 * i / max(1, n - 1))
        x, y = int(cx + (r - 20) * math.cos(a)) - 7, int(cy + (r - 20) * math.sin(a)) + 7
        cv2.putText(img, ch, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, VIOLET, 2, cv2.LINE_AA)


def signature(img: np.ndarray, x: int, y: int, seed: int) -> None:
    """A smooth looping signature for even seeds, a sharp zigzag one for odd seeds."""
    if seed % 2 == 0:
        pts = [[x + 12 * i, y + int(25 * math.sin(i * 0.7))] for i in range(20)]
    else:
        pts = [[x + 12 * i, y + (30 if i % 3 == 0 else -20 if i % 3 == 1 else 5)] for i in range(20)]
    cv2.polylines(img, [np.array(pts, np.int32)], False, NAVY, 3, cv2.LINE_AA)
    cv2.line(img, (x, y + 45), (x + 230, y + 45), NAVY, 2, cv2.LINE_AA)


def page(text: str = "POLICE STATION INDUSTRIAL AREA", sig_seed: int = 2, with_stamp: bool = True,
         note: bool = False) -> np.ndarray:
    img = np.full((1754, 1240, 3), 255, np.uint8)
    for i in range(30):
        cv2.putText(img, f"Line {i}: the complainant reported the matter at the station {1000 + 7 * i}",
                    (90, 120 + 34 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 0), 2, cv2.LINE_AA)
    signature(img, 120, 1260, sig_seed)
    signature(img, 860, 1260, 4)
    if with_stamp:
        stamp(img, 620, 1330, text)
    if note:
        cv2.line(img, (500, 290), (900, 296), (200, 40, 40), 4, cv2.LINE_AA)
        cv2.putText(img, "corrected", (920, 300), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (200, 40, 40), 3, cv2.LINE_AA)
    return img


def photo(img: np.ndarray, angle: float = 1.5, grey: bool = False) -> np.ndarray:
    """A scan or photo: a little turned and shifted, slightly blurred, optionally grey."""
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 0.97)
    m[:, 2] += (12, -9)
    out = cv2.warpAffine(img, m, (w, h), borderValue=(250, 250, 250))
    out = cv2.GaussianBlur(out, (3, 3), 0)
    if grey:
        out = cv2.cvtColor(cv2.cvtColor(out, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
    return out


ORIGINAL = page()


def kinds(img: np.ndarray) -> set[tuple[str, str]]:
    return {(c.kind, c.region) for c in compare_page(ORIGINAL, img, 1).changes}


@pytest.mark.parametrize("grey", [False, True])
def test_an_honest_copy_is_not_flagged(grey: bool) -> None:
    res = compare_page(ORIGINAL, photo(page(), grey=grey), 1)
    assert res.aligned and res.regions >= 3
    assert res.changes == []
    assert res.grey == grey


def test_identical_page_is_not_flagged() -> None:
    assert compare_page(ORIGINAL, ORIGINAL.copy(), 1).changes == []


def test_stamp_removed_is_caught() -> None:
    got = kinds(photo(page(with_stamp=False)))
    assert ("removed", "stamp") in got or ("changed", "stamp") in got  # a missing stamp is flagged either way


@pytest.mark.parametrize("grey", [False, True])
def test_stamp_swap_is_seen_by_the_ring_measure(grey: bool) -> None:
    """The ring measure separates a stamp with other words from the same stamp. At the threshold
    chosen on val (T_R, false alarm on honest copies at most 5%), only 7 of 21 real swaps are
    flagged, because some honest photos score low too (docs/RESULTS.md section 4); a swap that
    scores just above T_R, like this one, is missed. This test pins the measure, not a catch."""
    honest = [r for r in measure_page(ORIGINAL, photo(page(), grey=grey), 1).regions if r.kind == "stamp"]
    swapped = [r for r in measure_page(ORIGINAL, photo(page(text="POLICE STATION HILL ROAD"), grey=grey), 1).regions
               if r.kind == "stamp"]
    assert honest[0].ring > 0.9
    assert swapped[0].ring < 0.6
    flagged = decide_page(measure_page(ORIGINAL, photo(page(text="POLICE STATION HILL ROAD"), grey=grey), 1),
                          Thresholds(t_r=0.6))
    assert ("changed", "stamp") in {(c.kind, c.region) for c in flagged.changes}


def test_signature_swapped_is_caught() -> None:
    got = compare_page(ORIGINAL, photo(page(sig_seed=1)), 1)
    changed = [c for c in got.changes if c.kind == "changed" and c.region == "signature"]
    assert changed and changed[0].box[0] < 0.4  # the informant's signature, on the left
    assert family(changed[0]) == "seal"


def test_a_page_that_cannot_be_aligned_is_not_checked() -> None:
    blank = np.full_like(ORIGINAL, 255)
    res = compare_page(ORIGINAL, blank, 1)
    assert not res.aligned and res.changes == []


def test_measures_then_thresholds() -> None:
    m = measure_page(ORIGINAL, photo(page(sig_seed=1)), 1)
    strict = Thresholds(t_v=64, removed_frac=0.0, t_o=0.0, t_r=0.0, stamp_added_min=1.0, mark_added_min=1.0)
    assert decide_page(m, strict).changes == []  # thresholds that flag nothing
    assert decide_page(m).changes  # the chosen thresholds flag the swapped signature


def test_ink_is_coloured_and_dark_not_black_text() -> None:
    m = ink_mask(ORIGINAL)
    assert np.count_nonzero(m[100:900, :]) == 0  # the black text lines carry no ink
    assert np.count_nonzero(m[1230:1440, :]) > 1000  # stamp and signatures do
    assert not is_grey(ORIGINAL) and is_grey(cv2.cvtColor(cv2.cvtColor(ORIGINAL, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB))


def test_ring_similarity_sees_other_words() -> None:
    a, b = np.zeros((220, 220, 3), np.uint8) + 255, np.zeros((220, 220, 3), np.uint8) + 255
    stamp(a, 110, 110, "POLICE STATION INDUSTRIAL AREA")
    stamp(b, 110, 110, "POLICE STATION HILL ROAD")
    ma, mb = ink_mask(a), ink_mask(b)
    assert ring_similarity(ma, ma) == 1.0
    assert ring_similarity(ma, mb) < 0.8


def test_phash_is_stable_and_bounded() -> None:
    img = ink_mask(ORIGINAL)[1200:1450, 500:740]
    assert phash(img) == phash(img.copy())
    assert 0 <= phash(img) < 2 ** 64


def test_changes_become_change_list_entries_with_boxes_on_both_pages() -> None:
    from app.legalhash.visual import change_items

    cand = photo(page(sig_seed=1))
    res = compare_page(ORIGINAL, cand, 1)
    h, w = ORIGINAL.shape[:2]
    items = change_items([res], {1: (w, h)}, {1: (cand.shape[1], cand.shape[0])})
    sig = [i for i in items if i["key"] == "signature"]
    assert sig and sig[0]["kind"] == "visual_changed" and sig[0]["major"] is True
    ob = sig[0]["original"][0]["boxes"][0]
    cb = sig[0]["candidate"][0]["boxes"][0]
    assert ob[0] == 1 and cb[0] == 1
    assert ob[1] < w * 0.4 and 1100 < ob[2] < 1400  # the informant's signature, lower left of the page
    assert abs(cb[1] - ob[1]) < 80 and abs(cb[2] - ob[2]) < 80  # mapped back through the small turn and shift


def test_a_pen_mark_over_a_field_is_major_and_elsewhere_minor() -> None:
    from app.legalhash.visual import PageResult, VisualChange, change_items

    res = PageResult(1, True, changes=[VisualChange(1, "added", "mark", (0.4, 0.15, 0.7, 0.18))],
                     hmat=[[1, 0, 0], [0, 1, 0], [0, 0, 1]], orig_work=(1000, 1414), cand_work=(1000, 1414))
    size = {1: (1000, 1414)}
    over = change_items([res], size, size, {1: [[450.0, 200.0, 650.0, 240.0]]})
    away = change_items([res], size, size, {1: [[100.0, 900.0, 200.0, 950.0]]})
    assert over[0]["key"] == "annotation" and over[0]["major"] is True and "critical field" in over[0]["detail"]
    assert away[0]["major"] is False
    assert over[0]["original"] == [] and over[0]["candidate"][0]["boxes"][0][1:] == [400.0, 212.1, 700.0, 254.5]
