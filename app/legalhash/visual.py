"""Visual region check V (Phase 14, LEGAL_HASH_SPEC.md section 8): stamps, signatures and marks.

OCR cannot see a swapped stamp or a forged signature, so this compares the copy with the stored
original, page by page, where the original has coloured ink:

1. Regions: coloured ink on the original page (stamps, signatures; printed text is black),
   joined into connected regions. A roughly round, large region is a stamp; a wide, low one a
   signature; anything else a mark. Ink is a pixel clearly more coloured and darker than the
   paper around it (Lab colour, against a blurred background), so a colour cast in a photo is
   not ink.
2. Alignment: the copy's page is mapped onto the original page with ORB feature matching and a
   RANSAC homography (scans and photos are shifted, turned and in perspective). No alignment
   means the page cannot be checked visually ("could not verify").
3. Comparison masks: coloured ink on both pages when the copy has colour; dark pixels (darker
   than the local paper) on both pages when the copy is grey (a grey scan has no colour).
4. Per original region: almost no mask left in its place -> removed; a perceptual hash (pHash,
   64 bits, of the blurred mask) more than `t_v` bits away -> changed. Mask on the copy that the
   original does not have, outside the original's regions -> added (a new stamp or a pen note).

A change is reported with its page and box (share of page width and height) for the change
list. Thresholds are chosen on val (ml/eval/visual).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import cv2
import numpy as np

VISUAL_VERSION = "1"
WORK_WIDTH = 1000  # every page is compared at this width (pixels)
BG_KERNEL = 41  # median filter size for the local paper colour
CHROMA_MIN = 22.0  # Lab colour distance from the paper for ink
INK_DARKER = 12  # ink is at least this much darker (Lab L, 0 to 255) than the paper
DARK_DELTA = 70  # grey copies: a pixel this much darker than the paper is marked
GREY_CHROMA = 6.0  # a page whose 99.5th percentile colour distance is below this is grey
CLOSE_FRAC = 0.012  # closing kernel, share of page width (joins a stamp's letters into one region)
MIN_INK_FRAC = 0.00015  # smallest original region, share of page area
T_V = 28  # pHash bits (of 64) above which a region changed (chosen on val)
REMOVED_FRAC = 0.1  # mask left in a region's place below this share of the original's -> removed
ADDED_MIN_FRAC = 0.0024  # new pen mark at least this share of the page area (chosen on val)
ADDED_DILATE_FRAC = 0.006  # original mask grown by this share of page width before looking for new marks


@dataclass(frozen=True)
class Region:
    kind: str  # stamp, signature, mark
    box: tuple[int, int, int, int]  # x0, y0, x1, y1 in work pixels
    ink: int


@dataclass(frozen=True)
class VisualChange:
    page: int
    kind: str  # removed, changed, added
    region: str  # stamp, signature, mark
    box: tuple[float, float, float, float]  # share of page width and height, 0 to 1
    distance: int | None = None


@dataclass
class PageResult:
    page: int
    aligned: bool
    grey: bool = False
    changes: list[VisualChange] = field(default_factory=list)
    regions: int = 0
    marks_checked: bool = True
    hmat: list[list[float]] | None = None
    orig_work: tuple[int, int] = (0, 0)
    cand_work: tuple[int, int] = (0, 0)


def to_work(rgb: np.ndarray) -> np.ndarray:
    if rgb.ndim == 2:
        rgb = cv2.cvtColor(rgb, cv2.COLOR_GRAY2RGB)
    h, w = rgb.shape[:2]
    s = WORK_WIDTH / w
    return cv2.resize(rgb, (WORK_WIDTH, max(1, round(h * s))), interpolation=cv2.INTER_AREA)


def _lab(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    bg = cv2.medianBlur(lab, BG_KERNEL)
    return lab.astype(np.int16), bg.astype(np.int16)


def chroma(rgb: np.ndarray) -> np.ndarray:
    lab, bg = _lab(rgb)
    return np.sqrt(((lab[..., 1:] - bg[..., 1:]) ** 2).sum(-1).astype(np.float32))


def is_grey(rgb: np.ndarray) -> bool:
    return float(np.percentile(chroma(rgb), 99.5)) < GREY_CHROMA


def ink_mask(rgb: np.ndarray) -> np.ndarray:
    """Coloured ink as a 0/255 mask (stamps, signatures and pen marks; not black text or paper)."""
    lab, bg = _lab(rgb)
    c = np.sqrt(((lab[..., 1:] - bg[..., 1:]) ** 2).sum(-1).astype(np.float32))
    return ((c >= CHROMA_MIN) & (lab[..., 0] <= bg[..., 0] - INK_DARKER)).astype(np.uint8) * 255


def dark_mask(rgb: np.ndarray) -> np.ndarray:
    """Pixels clearly darker than the local paper (text and ink alike), 0/255."""
    g = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.int16)
    bg = cv2.medianBlur(g.astype(np.uint8), BG_KERNEL).astype(np.int16)
    return (g <= bg - DARK_DELTA).astype(np.uint8) * 255


def regions(mask: np.ndarray, min_frac: float = MIN_INK_FRAC) -> list[Region]:
    h, w = mask.shape
    k = max(3, int(w * CLOSE_FRAC))
    # Taller than wide, so a signature joins the line drawn under it.
    closed = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, 3 * k)))
    n, _, stats, _ = cv2.connectedComponentsWithStats(closed, 8)
    out = []
    for i in range(1, n):
        x, y, bw, bh, _ = stats[i]
        ink = int(np.count_nonzero(mask[y:y + bh, x:x + bw]))
        if ink < min_frac * w * h:
            continue
        aspect = bw / max(1, bh)
        if 0.75 <= aspect <= 1.33 and bw >= 0.08 * w:
            kind = "stamp"
        elif aspect >= 1.8:
            kind = "signature"
        else:
            kind = "mark"
        out.append(Region(kind, (int(x), int(y), int(x + bw), int(y + bh)), ink))
    return out


def phash(img: np.ndarray) -> int:
    """64-bit perceptual hash: 32 x 32 grey image, DCT, top-left 8 x 8, above the median."""
    small = cv2.resize(img.astype(np.float32), (32, 32), interpolation=cv2.INTER_AREA)
    d = cv2.dct(small)[:8, :8].flatten()
    med = np.median(d)
    return int("".join("1" if x > med else "0" for x in d), 2)


def bits(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def align(orig: np.ndarray, cand: np.ndarray) -> np.ndarray | None:
    """Homography mapping candidate work pixels onto original work pixels, or None."""
    g1 = cv2.cvtColor(orig, cv2.COLOR_RGB2GRAY)
    g2 = cv2.cvtColor(cand, cv2.COLOR_RGB2GRAY)
    orb = cv2.ORB_create(4000)
    k1, d1 = orb.detectAndCompute(g1, None)
    k2, d2 = orb.detectAndCompute(g2, None)
    if d1 is None or d2 is None or len(k1) < 20 or len(k2) < 20:
        return None
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(d2, d1, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < 20:
        return None
    src = np.float32([k2[m.queryIdx].pt for m in good]).reshape(-1, 1, 2)
    dst = np.float32([k1[m.trainIdx].pt for m in good]).reshape(-1, 1, 2)
    hmat, inl = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
    if hmat is None or inl is None or int(inl.sum()) < 15:
        return None
    return hmat


def _grow(box: tuple[int, int, int, int], m: int, w: int, h: int) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    return max(0, x0 - m), max(0, y0 - m), min(w, x1 + m), min(h, y1 + m)


@dataclass(frozen=True)
class RegionMeasure:
    kind: str
    box: tuple[float, float, float, float]  # where the region was found on the copy (share of page)
    left: float  # mask found there, as a share of the original region's mask
    distance: int  # pHash bits between the blurred masks
    match: float  # template match score where it was found (-1 to 1)
    overlap: float = 1.0  # share of each mask's ink matched by the other (after a small shift), the lower side
    ring: float = 1.0  # stamps only: similarity of the ink profile around the ring (1 = same text)


@dataclass(frozen=True)
class AddedMeasure:
    kind: str
    box: tuple[float, float, float, float]
    ink: float  # share of the page area


@dataclass
class PageMeasure:
    page: int
    aligned: bool
    grey: bool = False
    regions: list[RegionMeasure] = field(default_factory=list)
    added: list[AddedMeasure] = field(default_factory=list)
    layout: float = 1.0  # overlap of the two pages' dark pixels after alignment (1 = same layout)
    marks_checked: bool = True  # False: grey copy with another layout, new marks cannot be checked
    hmat: list[list[float]] | None = None  # copy work pixels -> original work pixels
    orig_work: tuple[int, int] = (0, 0)  # width, height of the original page at work size
    cand_work: tuple[int, int] = (0, 0)  # width, height of the copy at work size
    orig_regions: int = 0  # seals and signatures on the original page (known even when not aligned)


SEARCH_Y = 0.25  # a region is looked for up to this share of the page height away (reflowed pages)
SEARCH_X = 0.10
LAYOUT_MIN = 0.6  # grey copies: below this layout overlap, new marks are not checked


OVERLAP_SHIFT = 4  # pixels searched each way to line the two masks up
OVERLAP_DILATE = 3  # ink within this many pixels counts as matched
T_O = 0.6  # overlap below this -> changed (chosen on val)


def overlap(a: np.ndarray, b: np.ndarray) -> float:
    """How well two masks of the same size cover each other: the share of each one's ink that has
    ink of the other within OVERLAP_DILATE pixels, at the best small shift; the lower of the two.
    A stamp with other letters in its ring scores clearly lower than a copy of the same stamp,
    which the coarse 32 x 32 pHash cannot see."""
    na, nb = np.count_nonzero(a), np.count_nonzero(b)
    if na == 0 or nb == 0:
        return 0.0 if na or nb else 1.0
    kern = np.ones((2 * OVERLAP_DILATE + 1, 2 * OVERLAP_DILATE + 1), np.uint8)
    da, db = cv2.dilate(a, kern), cv2.dilate(b, kern)
    best = 0.0
    r = OVERLAP_SHIFT
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            m = np.float32([[1, 0, dx], [0, 1, dy]])
            bs = cv2.warpAffine(b, m, (b.shape[1], b.shape[0]))
            dbs = cv2.warpAffine(db, m, (b.shape[1], b.shape[0]))
            ca = np.count_nonzero(a & dbs) / na
            cb = np.count_nonzero(bs & da) / max(1, np.count_nonzero(bs))
            best = max(best, min(ca, cb))
    return round(float(best), 4)


RING_BINS = 360
RING_BAND = (0.62, 0.98)  # share of the stamp radius that holds the ring text
RING_SHIFT = 15  # degrees searched each way (a stamp can be turned a little)
T_R = 0.4  # stamps: ring similarity below this -> changed (chosen on val)


def _centre(mask: np.ndarray) -> tuple[float, float]:
    m = cv2.moments(mask, binaryImage=True)
    if m["m00"] == 0:
        return mask.shape[1] / 2.0, mask.shape[0] / 2.0
    return m["m10"] / m["m00"], m["m01"] / m["m00"]


def ring_profile(mask: np.ndarray, radius: float) -> np.ndarray:
    """Ink along the angle in the ring band of a round stamp (RING_BINS values). The centre is the
    centre of the ink (a ring stamp is symmetric), so a few pixels of offset do not matter."""
    polar = cv2.warpPolar(mask.astype(np.float32), (128, RING_BINS), _centre(mask), radius, cv2.WARP_POLAR_LINEAR)
    band = polar[:, int(RING_BAND[0] * 128):int(RING_BAND[1] * 128)]
    prof = band.sum(axis=1)
    return np.convolve(np.concatenate([prof[-2:], prof, prof[:2]]), np.ones(5) / 5, mode="valid")


def ring_similarity(a: np.ndarray, b: np.ndarray, radius: float | None = None) -> float:
    """Highest correlation of the two ring profiles over small turns (-1 to 1). Different words
    on the ring put letters and gaps at different angles. `radius` defaults to half the smaller
    side of `a` (the original stamp's box)."""
    r = radius if radius is not None else min(a.shape) / 2.0
    pa, pb = ring_profile(a, r), ring_profile(b, r)
    if pa.std() == 0 or pb.std() == 0:
        return 0.0
    pa, pb = (pa - pa.mean()) / pa.std(), (pb - pb.mean()) / pb.std()
    return round(float(max(np.mean(pa * np.roll(pb, k)) for k in range(-RING_SHIFT, RING_SHIFT + 1))), 4)


def _blur(m: np.ndarray, k: int) -> np.ndarray:
    return cv2.GaussianBlur(m.astype(np.float32), (k, k), 0)


def measure_page(orig_rgb: np.ndarray, cand_rgb: np.ndarray, page: int) -> PageMeasure:
    """Raw measures of one page pair; `decide_page` turns them into changes with thresholds.

    Each original region is looked for on the aligned copy by template matching on dark pixels
    (the region and the text around it), within a window around its place, because a
    format-only copy can move a stamp or signature (reflowed text). The masks are compared where
    it was found."""
    o = to_work(orig_rgb)
    c = to_work(cand_rgb)
    h, w = o.shape[:2]
    ink_o = ink_mask(o)
    regs = regions(ink_o)
    hmat = align(o, c)
    if hmat is None:
        return PageMeasure(page, False, orig_regions=len(regs))
    warped = cv2.warpPerspective(c, hmat, (w, h), flags=cv2.INTER_LINEAR, borderValue=(255, 255, 255))
    grey = is_grey(c)
    do, dc = dark_mask(o), dark_mask(warped)
    ink_c = None if grey else ink_mask(warped)
    k = max(3, int(w * ADDED_DILATE_FRAC)) | 1
    grown_o, grown_c = cv2.dilate(do, np.ones((k, k), np.uint8)), cv2.dilate(dc, np.ones((k, k), np.uint8))
    union = np.count_nonzero(grown_o | grown_c)
    layout = round(np.count_nonzero(grown_o & grown_c) / max(1, union), 4)
    out = PageMeasure(page, True, grey, layout=layout, hmat=hmat.tolist(), orig_work=(w, h),
                      cand_work=(c.shape[1], c.shape[0]), orig_regions=len(regs))
    margin = max(4, w // 100)
    ctx = max(margin, w // 30)  # text around the region helps to find it
    bk = max(3, w // 200) | 1
    bd_o, bd_c = _blur(do, bk), _blur(dc, bk)
    found_boxes: list[tuple[int, int, int, int]] = []
    for r in regs:
        x0, y0, x1, y1 = _grow(r.box, margin, w, h)
        tx0, ty0, tx1, ty1 = _grow(r.box, ctx, w, h)
        tmpl = bd_o[ty0:ty1, tx0:tx1]
        sx0, sy0 = max(0, tx0 - int(SEARCH_X * w)), max(0, ty0 - int(SEARCH_Y * h))
        sx1, sy1 = min(w, tx1 + int(SEARCH_X * w)), min(h, ty1 + int(SEARCH_Y * h))
        win = bd_c[sy0:sy1, sx0:sx1]
        dx = dy = 0
        score = -1.0
        if tmpl.std() > 0 and win.shape[0] >= tmpl.shape[0] and win.shape[1] >= tmpl.shape[1]:
            res = cv2.matchTemplate(win, tmpl, cv2.TM_CCOEFF_NORMED)
            _, score, _, loc = cv2.minMaxLoc(res)
            dx, dy = sx0 + loc[0] - tx0, sy0 + loc[1] - ty0
        fx0, fy0 = max(0, x0 + dx), max(0, y0 + dy)
        fx1, fy1 = min(w, x1 + dx), min(h, y1 + dy)
        found_boxes.append((fx0, fy0, fx1, fy1))
        if grey:
            ma, mb = do[y0:y1, x0:x1], dc[fy0:fy1, fx0:fx1]
        else:
            assert ink_c is not None
            ma, mb = ink_o[y0:y1, x0:x1], ink_c[fy0:fy1, fx0:fx1]
        if mb.shape != ma.shape:
            mb = cv2.resize(mb, (ma.shape[1], ma.shape[0]), interpolation=cv2.INTER_NEAREST)
        blur = max(3, (x1 - x0) // 40) | 1
        d = bits(phash(cv2.GaussianBlur(ma, (blur, blur), 0)), phash(cv2.GaussianBlur(mb, (blur, blur), 0)))
        out.regions.append(RegionMeasure(r.kind, (fx0 / w, fy0 / h, fx1 / w, fy1 / h),
                                         round(np.count_nonzero(mb) / max(1, np.count_nonzero(ma)), 4), d,
                                         round(float(score), 4), overlap(ma, mb),
                                         ring_similarity(ma, mb, min(r.box[2] - r.box[0], r.box[3] - r.box[1]) / 2.0)
                                         if r.kind == "stamp" else 1.0))
    found = np.zeros_like(do)
    for fx0, fy0, fx1, fy1 in found_boxes:
        found[fy0:fy1, fx0:fx1] = 255
    inside = cv2.warpPerspective(np.full(c.shape[:2], 255, np.uint8), hmat, (w, h), flags=cv2.INTER_NEAREST)
    inside = cv2.erode(inside, np.ones((k, k), np.uint8))
    if grey:
        if layout < LAYOUT_MIN:
            out.marks_checked = False
            return out
        extra = cv2.bitwise_and(cv2.bitwise_and(dc, cv2.bitwise_not(cv2.bitwise_or(grown_o, found))), inside)
    else:
        assert ink_c is not None
        extra = cv2.bitwise_and(cv2.bitwise_and(ink_c, cv2.bitwise_not(found)), inside)
    for r in regions(extra, 0.0):
        x0, y0, x1, y1 = r.box
        out.added.append(AddedMeasure(r.kind, (x0 / w, y0 / h, x1 / w, y1 / h), round(r.ink / (w * h), 6)))
    return out


@dataclass(frozen=True)
class Thresholds:
    """Decision thresholds, chosen on val (ml/eval/visual). Seals and signatures (family A) and new
    pen marks (family B) have their own, because pen marks are much harder to tell from noise."""
    t_v: int = T_V
    removed_frac: float = REMOVED_FRAC
    t_o: float = T_O
    t_r: float = T_R
    stamp_added_min: float = 0.003
    mark_added_min: float = ADDED_MIN_FRAC


def decide_page(m: PageMeasure, t: Thresholds | None = None) -> PageResult:
    t = t or Thresholds()
    res = PageResult(m.page, m.aligned, m.grey, regions=m.orig_regions or len(m.regions),
                     marks_checked=m.marks_checked, hmat=m.hmat,
                     orig_work=m.orig_work, cand_work=m.cand_work)
    for r in m.regions:
        if r.left < t.removed_frac:
            res.changes.append(VisualChange(m.page, "removed", r.kind, r.box))
        elif r.distance > t.t_v or r.overlap < t.t_o or (r.kind == "stamp" and r.ring < t.t_r):
            res.changes.append(VisualChange(m.page, "changed", r.kind, r.box, r.distance))
    for ad in m.added:
        # By size, not shape: a court stamp can be square. A stamp-sized new ink area is a seal
        # change; a smaller one a pen mark.
        if ad.ink >= t.stamp_added_min:
            res.changes.append(VisualChange(m.page, "added", "stamp", ad.box))
        elif ad.ink >= t.mark_added_min:
            res.changes.append(VisualChange(m.page, "added", "mark", ad.box))
    return res


def family(c: VisualChange) -> str:
    """seal (stamps and signatures: removed, changed, a stamp added) or mark (a new pen mark)."""
    return "mark" if c.kind == "added" and c.region == "mark" else "seal"


def compare_page(orig_rgb: np.ndarray, cand_rgb: np.ndarray, page: int) -> PageResult:
    return decide_page(measure_page(orig_rgb, cand_rgb, page))


# Change list entries (the format of app/verify/rules.py), with boxes in each page's own pixels.

KIND_NAMES = {"removed": "visual_removed", "changed": "visual_changed", "added": "visual_added"}


def _box_px(box: tuple[float, float, float, float], size: tuple[int, int]) -> list[float]:
    w, h = size
    return [round(box[0] * w, 1), round(box[1] * h, 1), round(box[2] * w, 1), round(box[3] * h, 1)]


def _on_copy(res: PageResult, box: tuple[float, float, float, float], size: tuple[int, int]) -> list[float] | None:
    """A box given as a share of the original page, mapped onto the copy's own pixels."""
    if res.hmat is None or not res.cand_work[0]:
        return None
    ow, oh = res.orig_work
    pts = np.float32([[box[0] * ow, box[1] * oh], [box[2] * ow, box[1] * oh], [box[2] * ow, box[3] * oh],
                      [box[0] * ow, box[3] * oh]]).reshape(-1, 1, 2)
    back = cv2.perspectiveTransform(pts, np.linalg.inv(np.array(res.hmat, dtype=np.float64))).reshape(-1, 2)
    sx, sy = size[0] / res.cand_work[0], size[1] / res.cand_work[1]
    return [round(float(back[:, 0].min() * sx), 1), round(float(back[:, 1].min() * sy), 1),
            round(float(back[:, 0].max() * sx), 1), round(float(back[:, 1].max() * sy), 1)]


def _overlaps(a: list[float], b: list[float]) -> bool:
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def change_items(results: list[PageResult], original_px: dict[int, tuple[int, int]],
                 copy_px: dict[int, tuple[int, int]],
                 field_boxes: dict[int, list[list[float]]] | None = None) -> list[dict[str, Any]]:
    """Visual changes as change list entries: kind visual_removed, visual_changed or
    visual_added; key stamp, signature or annotation; the region's box on the original page and
    on the copy (each in its own pixels, `original_px` and `copy_px` are the page sizes). Seals
    and signatures are Major (E15). A new pen mark is Minor, or Major when it lies over a
    critical field's box (`field_boxes`, original pixels per page; D46)."""
    out = []
    for res in results:
        for c in res.changes:
            obox = _box_px(c.box, original_px[c.page])
            cbox = _on_copy(res, c.box, copy_px[c.page])
            fam = family(c)
            over_field = fam == "mark" and any(_overlaps(obox, fb) for fb in (field_boxes or {}).get(c.page, []))
            key = "annotation" if fam == "mark" else ("stamp" if c.region == "stamp" else
                                                       "signature" if c.region == "signature" else "seal")
            detail = {"removed": f"{key} missing on the copy", "changed": f"{key} differs on the copy",
                      "added": f"new {key} on the copy" + (" over a critical field" if over_field else "")}[c.kind]
            out.append({"kind": KIND_NAMES[c.kind], "key": key, "major": fam == "seal" or over_field,
                        "detail": detail, "distance": c.distance,
                        "original": [] if c.kind == "added" else [{"page": c.page, "boxes": [[c.page, *obox]],
                                                                    "conf": None, "parsed": True, "flags": []}],
                        "candidate": [] if cbox is None or c.kind == "removed" else
                        [{"page": c.page, "boxes": [[c.page, *cbox]], "conf": None, "parsed": True, "flags": []}]})
    return out
