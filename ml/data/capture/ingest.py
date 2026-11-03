"""Ingest real captures into the capture set (Phase 10).

Inbox layout: `<inbox>/<device>__<light>__<angle>[__<condition>...]/<photos>` (words in tags.py).
For each photo or scan (JPEG, PNG or TIFF):

1. Find its capture tag (QR) to learn the source version and page; if the tag cannot be read,
   use a row of `<inbox>/labels.csv` (file, version_id, page[, pen_field]); otherwise the file goes
   to `unmatched.csv` and is not ingested.
2. Refuse a source outside the val and test splits (captures are never for training, D119).
3. Remove metadata without touching the pixels: JPEG and PNG segments are rewritten (GPS, camera
   serial numbers, XMP, comments and text chunks dropped; only the EXIF orientation is kept);
   TIFF is saved again losslessly without tags. Camera make and model and the date are recorded.
4. Store it as `files/<capture_id>.<ext>` and add one manifest row. Running again skips files
   already ingested (same SHA-256 of the received file).

    python -m ml.data.capture.ingest --inbox data/capture_inbox --out data/capture_v1 [--data dataset_v3]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import struct
import sys
from datetime import date
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from .tags import EVAL_SPLITS, Tag, parse_folder, read_tags

INGEST_VERSION = "1"
FIELDS = ["capture_id", "copy_id", "file", "sha256", "source_sha256", "version_id", "original_id", "doc_type", "split",
          "group", "tamper_class", "page", "pages_in_version", "expected_verdict", "pen_edit_field", "kind", "device",
          "make", "model", "light", "angle", "conditions", "match", "orientation", "width", "height", "captured_on",
          "gps_removed", "ingested_from", "ingest_version"]
EXT = {b"\xff\xd8": ".jpg", b"\x89P": ".png", b"II": ".tif", b"MM": ".tif"}
EXIF_ORIENTATION, EXIF_IFD, GPS_IFD, DATE_TAKEN = 0x0112, 0x8769, 0x8825, 0x9003
# JPEG segments kept: JFIF (APP0), ICC profile (APP2) and Adobe colour info (APP14), which decoders need.
KEEP_APP = {0xE0, 0xE2, 0xEE}


class IngestError(ValueError):
    pass


def _orientation_exif(value: int) -> bytes:
    """A minimal APP1 Exif segment holding only the Orientation tag."""
    tiff = b"MM\x00\x2a\x00\x00\x00\x08" + struct.pack(">H", 1) + struct.pack(">HHIHH", EXIF_ORIENTATION, 3, 1, value, 0) \
        + b"\x00\x00\x00\x00"
    body = b"Exif\x00\x00" + tiff
    return b"\xff\xe1" + struct.pack(">H", len(body) + 2) + body


def strip_jpeg(data: bytes, orientation: int) -> bytes:
    """The same JPEG without metadata segments; image data (from the scan header on) unchanged."""
    if data[:2] != b"\xff\xd8":
        raise IngestError("not a JPEG")
    out = [b"\xff\xd8"]
    if orientation != 1:
        out.append(_orientation_exif(orientation))
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            raise IngestError("damaged JPEG (bad segment marker)")
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            out.append(data[i:i + 2])
            i += 2
            continue
        if marker == 0xDA:  # start of scan: the rest is image data up to the end
            out.append(data[i:])
            break
        (length,) = struct.unpack(">H", data[i + 2:i + 4])
        seg = data[i:i + 2 + length]
        metadata = 0xE0 <= marker <= 0xEF or marker == 0xFE  # APPn and comments
        needed = marker in KEEP_APP and (marker != 0xE0 or seg[4:9] == b"JFIF\x00")  # a non-JFIF APP0 holds a thumbnail
        if not metadata or needed:
            out.append(seg)
        i += 2 + length
    return b"".join(out)


def strip_png(data: bytes) -> bytes:
    """The same PNG without text, EXIF and time chunks."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise IngestError("not a PNG")
    out, i = [data[:8]], 8
    while i < len(data):
        (n,) = struct.unpack(">I", data[i:i + 4])
        kind = data[i + 4:i + 8]
        if kind not in (b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"):
            out.append(data[i:i + 12 + n])
        i += 12 + n
    return b"".join(out)


def strip_tiff(data: bytes) -> bytes:
    """A TIFF saved again with LZW (lossless) and no descriptive tags."""
    with Image.open(io.BytesIO(data)) as im:
        im.seek(0)
        clean = im.copy()
    buf = io.BytesIO()
    clean.save(buf, "TIFF", compression="tiff_lzw")
    return buf.getvalue()


def read_meta(data: bytes) -> dict[str, Any]:
    """Orientation, camera make and model, the date taken, and whether a GPS block was present."""
    with Image.open(io.BytesIO(data)) as im:
        exif = im.getexif()
        sub = exif.get_ifd(EXIF_IFD) if exif else {}
        o = exif.get(EXIF_ORIENTATION, 1)
        taken = str(sub.get(DATE_TAKEN) or exif.get(0x0132) or "")
        return {"orientation": o if isinstance(o, int) and 1 <= o <= 8 else 1,
                "make": str(exif.get(0x010F, "")).strip("\x00 ").lower()[:40],
                "model": str(exif.get(0x0110, "")).strip("\x00 ")[:60],
                "captured_on": taken[:10].replace(":", "-") if taken else "",
                "gps": bool(exif.get(GPS_IFD) or exif.get_ifd(GPS_IFD)), "size": im.size}


def _decode(data: bytes) -> np.ndarray:
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)  # applies the EXIF orientation
    if img is None:
        raise IngestError("the image could not be decoded")
    return img[..., ::-1]


def _overrides(inbox: Path) -> dict[str, Tag]:
    f = inbox / "labels.csv"
    if not f.exists():
        return {}
    out = {}
    for r in csv.DictReader(open(f, encoding="utf-8")):
        out[r["file"].replace("\\", "/")] = Tag(r["version_id"], int(r["page"]), (r.get("pen_field") or None))
    return out


def ingest(inbox: Path, out: Path, data_dir: Path) -> dict[str, Any]:
    by_id = {v["version_id"]: v for v in json.loads((data_dir / "labels.json").read_text(encoding="utf-8"))["versions"]}
    manual = _overrides(inbox)
    manifest = out / "manifest.csv"
    rows = list(csv.DictReader(open(manifest, encoding="utf-8"))) if manifest.exists() else []
    seen = {r["source_sha256"] for r in rows}
    unmatched: list[dict[str, str]] = []
    added = 0
    for folder in sorted(p for p in inbox.iterdir() if p.is_dir()):
        try:
            cond = parse_folder(folder.name)
        except ValueError as e:
            unmatched += [{"file": str(f.relative_to(inbox).as_posix()), "reason": str(e)} for f in sorted(folder.iterdir()) if f.is_file()]
            continue
        for f in sorted(p for p in folder.iterdir() if p.is_file()):
            rel = f.relative_to(inbox).as_posix()
            data = f.read_bytes()
            src_sha = hashlib.sha256(data).hexdigest()
            if src_sha in seen:
                continue
            try:
                ext = EXT.get(data[:2])
                if ext is None:
                    raise IngestError("only JPEG, PNG and TIFF are taken (on an iPhone set Camera > Formats > Most Compatible)")
                meta = read_meta(data)
                tags = read_tags(_decode(data))
                match = "qr"
                if len(tags) > 1:
                    raise IngestError(f"{len(tags)} different capture tags in one image")
                if not tags:
                    if rel not in manual:
                        raise IngestError("no capture tag found; add the file to labels.csv")
                    tags, match = [manual[rel]], "manual"
                tag = tags[0]
                v = by_id.get(tag.version_id)
                if v is None:
                    raise IngestError(f"tag names version {tag.version_id}, which is not in the dataset")
                if v["split"] not in EVAL_SPLITS:
                    raise IngestError(f"{tag.version_id} is in the {v['split']} split; captures are for val and test only")
                pages = len(v["files"]["photo_sim"]) if isinstance(v["files"]["photo_sim"], list) else 1
                if not 1 <= tag.page <= pages:
                    raise IngestError(f"page {tag.page} does not exist in {tag.version_id}")
                if ext == ".jpg":
                    clean = strip_jpeg(data, meta["orientation"])
                elif ext == ".png":
                    clean = strip_png(data)
                else:
                    clean = strip_tiff(data)
            except IngestError as e:
                unmatched.append({"file": rel, "reason": str(e)})
                continue
            sha = hashlib.sha256(clean).hexdigest()
            cap_id = f"CAP-{src_sha[:12]}"
            (out / "files").mkdir(parents=True, exist_ok=True)
            (out / "files" / f"{cap_id}{ext}").write_bytes(clean)
            conds = list(cond.conditions) + (["pen_edit"] if tag.pen_field and "pen_edit" not in cond.conditions else [])
            rows.append({"capture_id": cap_id, "copy_id": "COPY-" + hashlib.sha256(f"{folder.name}|{tag.version_id}".encode()).hexdigest()[:12],
                         "file": f"files/{cap_id}{ext}", "sha256": sha, "source_sha256": src_sha, "version_id": tag.version_id,
                         "original_id": v["original_id"], "doc_type": v["doc_type"], "split": v["split"],
                         "group": "pen_edit" if tag.pen_field else v["group"], "tamper_class": v["tamper_class"],
                         "page": tag.page, "pages_in_version": pages,
                         "expected_verdict": "Tampered" if tag.pen_field else v["verdict_capture"],
                         "pen_edit_field": tag.pen_field or "", "kind": cond.kind, "device": cond.device,
                         "make": meta["make"], "model": meta["model"], "light": cond.light, "angle": cond.angle,
                         "conditions": ";".join(sorted(set(conds))), "match": match, "orientation": meta["orientation"],
                         "width": meta["size"][0], "height": meta["size"][1], "captured_on": meta["captured_on"],
                         "gps_removed": "yes" if meta["gps"] else "no", "ingested_from": rel, "ingest_version": INGEST_VERSION})
            seen.add(src_sha)
            added += 1
    rows.sort(key=lambda r: (r["version_id"], int(r["page"]), r["capture_id"]))
    out.mkdir(parents=True, exist_ok=True)
    with open(manifest, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    with open(out / "unmatched.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "reason"], lineterminator="\n")
        w.writeheader()
        w.writerows(unmatched)
    return {"added": added, "total": len(rows), "unmatched": len(unmatched), "on": date.today().isoformat()}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--inbox", type=Path, default=Path("data/capture_inbox"))
    ap.add_argument("--out", type=Path, default=Path("data/capture_v1"))
    ap.add_argument("--data", type=Path, default=Path("dataset_v3"))
    a = ap.parse_args(argv)
    if not a.inbox.is_dir():
        print(f"no inbox at {a.inbox}", file=sys.stderr)
        return 2
    print(json.dumps(ingest(a.inbox, a.out, a.data)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
