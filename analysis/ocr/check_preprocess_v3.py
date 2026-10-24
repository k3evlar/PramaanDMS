"""Check Phase 6 image cleanup on real FIR-Tamper v3 captures (train and val only).

For photo_sim pages, labels.json stores the page-to-photo matrix used to make the photo, so
the true page corners on the photo are known. The detected corners are compared with them.
Read only. Usage: python analysis/ocr/check_preprocess_v3.py [--n 30]
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.legalhash.preprocess import LOW_QUALITY, find_page_quad, load_image, preprocess  # noqa: E402

DATA = ROOT / "dataset_v3"
CAPTURE_DPI = 200  # ml/data/generator/capture.py renders pages at 200 dpi before simulating captures


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--seed", type=int, default=6)
    a = ap.parse_args()
    rows = [r for r in csv.DictReader(open(DATA / "labels_eclass.csv", encoding="utf-8"))
            if r["split"] in ("train", "val")]
    versions = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    rng = random.Random(a.seed)
    photos = rng.sample([r for r in rows if r["capture_type"] == "photo_sim"], a.n)
    scans = rng.sample([r for r in rows if r["capture_type"] == "scan_sim"], a.n)

    errs, low, found = [], 0, 0
    for r in photos:
        v = versions[r["version_id"]]
        f = r["files"].split(";")[0]  # page 1
        rgb, orient = load_image((DATA / f).read_bytes())
        hm = np.array(v["photo_matrices"][0])
        doc = pdfium.PdfDocument(str(DATA / v["files"]["digital"]))
        pw, ph = doc[0].get_size()
        doc.close()
        w, h = pw * CAPTURE_DPI / 72, ph * CAPTURE_DPI / 72
        truth = np.array([[0, 0, 1], [w, 0, 1], [w, h, 1], [0, h, 1]]) @ hm.T
        truth = truth[:, :2] / truth[:, 2:]
        gray = rgb.mean(axis=2).astype(np.uint8)
        q = find_page_quad(gray, 0.2)
        res = preprocess(rgb, exif_orientation=orient)
        low += res.quality == LOW_QUALITY
        if q is not None:
            found += 1
            errs.append(float(np.linalg.norm(q - truth, axis=1).mean()))
    skew_scan, low_scan = [], 0
    for r in scans:
        doc = pdfium.PdfDocument(str(DATA / r["files"]))
        img = np.asarray(doc[0].render(scale=CAPTURE_DPI / 72).to_pil().convert("RGB"))
        doc.close()
        res = preprocess(img)
        low_scan += res.quality == LOW_QUALITY
        st = {s.name: s for s in res.steps}
        skew_scan.append((st["page"].applied, st["deskew"].params.get("angle_deg")))
    print(f"photos: {len(photos)}, page corners found: {found}, low_quality_input: {low}")
    if errs:
        e = np.array(errs)
        print(f"  mean corner error (px on a ~{rgb.shape[1]}x{rgb.shape[0]} photo): mean {e.mean():.1f}, "
              f"median {np.median(e):.1f}, max {e.max():.1f}")
    print(f"scans: {len(scans)}, page step applied: {sum(p for p, _ in skew_scan)}, low_quality_input: {low_scan}")
    angles = [abs(x) for _, x in skew_scan if x is not None]
    print(f"  deskew angle found (abs): median {np.median(angles):.2f}, max {max(angles):.2f} "
          "(the scan simulation rotates up to 1.2 degrees)")


if __name__ == "__main__":
    main()
