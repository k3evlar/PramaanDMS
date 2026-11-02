"""Phase 8 redaction check on dataset pages. Runs INSIDE the worker image (same preprocessing).

Pages: every page of the verify sample (sample_<split>.json) and every page of every redacted
version (R_REDACTED) of the split. Each page is cleaned exactly as for OCR (orientation included),
then app/verify/redaction.find_boxes runs on it. Writes redaction_<split>.json:
per version and capture, the number of boxes found on each page.

  docker run --rm --read-only --tmpfs /tmp -e PYTHONPATH=/srv -v <repo>/app:/srv/app:ro \
      -v <dataset_v3>:/data:ro -v <analysis/verify>:/work -v <analysis/ocr>:/bench:ro \
      pramaan-worker:dev python /work/check_redaction.py --split val
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, "/bench")
from run_benchmark import load_page  # noqa: E402

from app.legalhash.ocr import TesseractEngine  # noqa: E402
from app.legalhash.preprocess import PreprocessConfig, preprocess  # noqa: E402
from app.verify.redaction import find_boxes  # noqa: E402

DATA = Path("/data")
HERE = Path(__file__).parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True)
    a = ap.parse_args()
    items = json.loads((HERE / f"sample_{a.split}.json").read_text(encoding="utf-8"))["items"]
    seen = {(it["sample_id"], it["page"]) for it in items}
    for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]:
        if v["split"] != a.split or v["tamper_class"] != "R_REDACTED":
            continue
        for cap in ("digital", "scan_sim", "photo_sim"):
            f = v["files"][cap]
            n = len(f) if isinstance(f, list) else None
            if n is None:
                import pypdfium2 as pdfium
                doc = pdfium.PdfDocument(str(DATA / f))
                n = len(doc)
                doc.close()
            for page in range(1, n + 1):
                sid = f"{v['version_id']}-{cap}"
                if (sid, page) not in seen:
                    items.append({"sample_id": sid, "version_id": v["version_id"], "capture": cap, "page": page,
                                  "tamper_class": "R_REDACTED", "file": f[page - 1] if isinstance(f, list) else f})
    cfg, osd = PreprocessConfig(), TesseractEngine()
    out: dict[str, dict] = {}
    for i, it in enumerate(items):
        rgb, orient, _, _ = load_page(DATA, it)
        clean = preprocess(rgb, exif_orientation=orient, config=cfg,
                           orientation_classifier=lambda g: osd.orientation(g, cfg.min_orientation_confidence))
        boxes = find_boxes(clean.image)
        rec = out.setdefault(it["sample_id"], {"version_id": it["version_id"], "capture": it["capture"],
                                               "tamper_class": it["tamper_class"], "pages": {}})
        rec["pages"][str(it["page"])] = len(boxes)
        if i % 100 == 0:
            print(i, len(items), flush=True)
    (HERE / f"redaction_{a.split}.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    pos = [r for r in out.values() if r["tamper_class"] == "R_REDACTED"]
    neg = [r for r in out.values() if r["tamper_class"] != "R_REDACTED"]
    hit = lambda r: any(n > 0 for n in r["pages"].values())  # noqa: E731
    print(json.dumps({"redacted_found": sum(map(hit, pos)), "redacted": len(pos),
                      "false_alarms": sum(map(hit, neg)), "not_redacted": len(neg)}))


if __name__ == "__main__":
    main()
