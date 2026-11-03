"""Capture tools (Phase 10): print pack tags every page, ingest matches each photo to its source,
removes metadata without touching the pixels, refuses training documents, and check catches
changed files. Runs on a tiny dataset made here (dataset_v3 is not in git)."""

from __future__ import annotations

import csv
import io
import json
import struct
from pathlib import Path

import cv2
import numpy as np
import pypdfium2 as pdfium
import pytest
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from ml.data.augment.pipeline import apply, sample_recipe, seed_for
from ml.data.capture import check, ingest, printpack
from ml.data.capture.tags import Tag, parse, parse_folder, qr_image, read_tags


def _pdf(path: Path, pages: int, text: str) -> None:
    pdf = pdfium.PdfDocument.new()
    for i in range(pages):
        page = pdf.new_page(595, 842)
        img = np.full((1169, 827, 3), 255, np.uint8)
        cv2.putText(img, f"{text} page {i + 1}", (80, 160), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
        obj = pdfium.PdfImage.new(pdf)
        obj.set_bitmap(pdfium.PdfBitmap.from_pil(Image.fromarray(img)))
        obj.set_matrix(pdfium.PdfMatrix().scale(595, 842))
        page.insert_obj(obj)
        page.gen_content()
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf.save(str(path))


def _version(vid: str, split: str, group: str, pages: int, verdict: str) -> dict:
    return {"version_id": vid, "original_id": vid.rsplit("-", 1)[0], "doc_type": "FIR", "split": split, "group": group,
            "tamper_class": "T_DATE" if group == "field" else "NONE", "verdict_capture": verdict,
            "files": {"digital": f"tampered/{vid}.pdf", "photo_sim": [f"p{i}.jpg" for i in range(pages)]}}


@pytest.fixture
def data(tmp_path: Path) -> Path:
    d = tmp_path / "ds"
    vs = [_version("FIR-0001-aaaa", "val", "field", 2, "Tampered"), _version("FIR-0002-bbbb", "test", "none", 1, "Equivalent"),
          _version("FIR-0003-cccc", "train", "field", 1, "Tampered")]
    for v in vs:
        _pdf(d / v["files"]["digital"], len(v["files"]["photo_sim"]), v["version_id"])
    (d / "labels.json").write_text(json.dumps({"versions": vs}), encoding="utf-8")
    return d


def render(pdf_path: Path, page: int = 1) -> np.ndarray:
    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        return np.asarray(pdf[page - 1].render(scale=200 / 72).to_pil().convert("RGB")).copy()
    finally:
        pdf.close()


def phone_jpeg(img: np.ndarray, *, gps: bool = True, orientation: int = 6) -> bytes:
    """Save a page photo as a phone does: stored sideways with EXIF orientation, camera and GPS."""
    stored = Image.fromarray(img).transpose(Image.Transpose.ROTATE_90) if orientation == 6 else Image.fromarray(img)
    exif = Image.Exif()
    exif[0x010F], exif[0x0110], exif[0x0112] = "Google", "Pixel 7", orientation
    exif[0x0131] = "HDR+ 1.0 serial ABC123"  # software tag, dropped
    if gps:
        exif[0x8825] = {1: "N", 2: (12.0, 58.0, 30.0), 3: "E", 4: (77.0, 35.0, 10.0)}
    buf = io.BytesIO()
    stored.save(buf, "JPEG", quality=90, exif=exif.tobytes())
    return buf.getvalue()


def make_pack(data: Path, out: Path) -> list[dict]:
    assert printpack.main(["--data", str(data), "--out", str(out), "--n", "10", "--exclude", str(out / "none.csv")]) == 0
    return list(csv.DictReader(open(out / "checklist.csv", encoding="utf-8")))


# ---- tags -----------------------------------------------------------------------------------

def test_tags_round_trip_and_reject_other_codes() -> None:
    t = Tag("FIR-0001-aaaa", 2, "fir_number")
    assert parse(t.payload()) == t and parse("PRM-CAP1|FIR-0001-aaaa|x") is None and parse("hello") is None
    img = np.full((400, 400), 255, np.uint8)
    q = qr_image(t, 6)
    img[50:50 + q.shape[0], 50:50 + q.shape[1]] = q
    assert read_tags(img) == [t]


def test_folder_names_use_the_fixed_words() -> None:
    c = parse_folder("pixel7__tube__angled__folded__shadow")
    assert (c.device, c.light, c.angle, c.conditions, c.kind) == ("pixel7", "tube", "angled", ("folded", "shadow"), "photo")
    assert parse_folder("epson-v39__scanner__flat").kind == "scan"
    for bad, why in (("pixel7__candle__flat", "light"), ("pixel7__tube__sideways", "angle"), ("Pixel 7__tube__flat", "device"),
                     ("pixel7__tube__flat__wet", "condition"), ("pixel7", "expected")):
        with pytest.raises(ValueError, match=why):
            parse_folder(bad)


# ---- print pack -------------------------------------------------------------------------------

def test_print_pack_uses_eval_splits_only_and_tags_every_page(data: Path, tmp_path: Path) -> None:
    rows = make_pack(data, tmp_path / "pack")
    assert {r["version_id"] for r in rows} <= {"FIR-0001-aaaa", "FIR-0002-bbbb"}  # never the train version
    for r in rows:
        pdf = next((tmp_path / "pack" / "pack").glob(f"{r['print_id']}_*.pdf"))
        for p in range(1, int(r["pages"]) + 1):
            [tag] = read_tags(render(pdf, p))
            assert (tag.version_id, tag.page) == (r["version_id"], p)
        assert all(r[f"capture_{k}"] for k in (1, 2, 3))


# ---- ingest -----------------------------------------------------------------------------------

def tagged(data: Path, tmp_path: Path, version: str = "FIR-0001-aaaa", page: int = 1, pen: str | None = None) -> np.ndarray:
    out = tmp_path / f"tagged_{version}_{page}.pdf"
    v = json.loads((data / "labels.json").read_text())["versions"]
    v = next(x for x in v if x["version_id"] == version)
    printpack.tag_pdf(data / v["files"]["digital"], out, [Tag(version, p, pen) for p in range(1, len(v["files"]["photo_sim"]) + 1)])
    return render(out, page)


def run_ingest(data: Path, inbox: Path, out: Path) -> dict:
    return ingest.ingest(inbox, out, data)


def test_a_phone_photo_is_matched_tagged_and_cleaned_without_touching_pixels(data: Path, tmp_path: Path) -> None:
    photo = apply(tagged(data, tmp_path, page=2), sample_recipe(seed_for("cap"), kind="photo"))
    raw = phone_jpeg(photo)
    inbox = tmp_path / "inbox" / "pixel7__tube__angled__folded"
    inbox.mkdir(parents=True)
    (inbox / "IMG_0001.jpg").write_bytes(raw)
    res = run_ingest(data, tmp_path / "inbox", tmp_path / "set")
    assert (res["added"], res["unmatched"]) == (1, 0)
    [row] = list(csv.DictReader(open(tmp_path / "set" / "manifest.csv", encoding="utf-8")))
    assert (row["version_id"], row["page"], row["match"], row["split"]) == ("FIR-0001-aaaa", "2", "qr", "val")
    assert (row["light"], row["angle"], row["conditions"], row["kind"], row["device"]) == ("tube", "angled", "folded", "photo", "pixel7")
    assert (row["make"], row["model"], row["gps_removed"], row["orientation"], row["expected_verdict"]) == ("google", "Pixel 7", "yes", "6", "Tampered")
    stored = (tmp_path / "set" / row["file"]).read_bytes()
    with Image.open(io.BytesIO(stored)) as im:
        exif = im.getexif()
        assert dict(exif) == {0x0112: 6}  # only the orientation is left: no camera, software or GPS
        assert not exif.get_ifd(0x8825)
    sos = raw.index(b"\xff\xda")
    assert stored[stored.index(b"\xff\xda"):] == raw[sos:]  # the image data is byte for byte the same
    flags = cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION
    assert np.array_equal(cv2.imdecode(np.frombuffer(stored, np.uint8), flags), cv2.imdecode(np.frombuffer(raw, np.uint8), flags))


def test_running_again_adds_nothing_and_pen_edit_sheets_are_labelled(data: Path, tmp_path: Path) -> None:
    inbox = tmp_path / "inbox" / "redmi-12__daylight__flat"
    inbox.mkdir(parents=True)
    (inbox / "a.jpg").write_bytes(phone_jpeg(tagged(data, tmp_path, "FIR-0002-bbbb", 1, pen="fir_number"), gps=False, orientation=1))
    assert run_ingest(data, tmp_path / "inbox", tmp_path / "set")["added"] == 1
    again = run_ingest(data, tmp_path / "inbox", tmp_path / "set")
    assert (again["added"], again["total"]) == (0, 1)
    [row] = list(csv.DictReader(open(tmp_path / "set" / "manifest.csv", encoding="utf-8")))
    assert (row["group"], row["pen_edit_field"], row["conditions"], row["expected_verdict"], row["gps_removed"]) == (
        "pen_edit", "fir_number", "pen_edit", "Tampered", "no")


def test_untagged_photos_wait_for_a_manual_label_and_training_documents_are_refused(data: Path, tmp_path: Path) -> None:
    inbox = tmp_path / "inbox"
    folder = inbox / "pixel7__low__flat"
    folder.mkdir(parents=True)
    blank = np.full((900, 640, 3), 240, np.uint8)
    (folder / "blank.jpg").write_bytes(phone_jpeg(blank, gps=False, orientation=1))
    (folder / "train.jpg").write_bytes(phone_jpeg(tagged(data, tmp_path, "FIR-0003-cccc"), gps=False, orientation=1))
    (folder / "photo.heic").write_bytes(b"\x00\x00\x00\x18ftypheic" + b"\x00" * 40)
    (inbox / "bad name").mkdir()
    (inbox / "bad name" / "x.jpg").write_bytes(b"\xff\xd8")
    res = run_ingest(data, inbox, tmp_path / "set")
    assert (res["added"], res["unmatched"]) == (0, 4)
    reasons = {r["file"]: r["reason"] for r in csv.DictReader(open(tmp_path / "set" / "unmatched.csv", encoding="utf-8"))}
    assert "labels.csv" in reasons["pixel7__low__flat/blank.jpg"]
    assert "val and test only" in reasons["pixel7__low__flat/train.jpg"]
    assert "Most Compatible" in reasons["pixel7__low__flat/photo.heic"]
    assert "expected" in reasons["bad name/x.jpg"]
    (inbox / "labels.csv").write_text("file,version_id,page\npixel7__low__flat/blank.jpg,FIR-0002-bbbb,1\n", encoding="utf-8")
    assert run_ingest(data, inbox, tmp_path / "set")["added"] == 1
    [row] = list(csv.DictReader(open(tmp_path / "set" / "manifest.csv", encoding="utf-8")))
    assert (row["match"], row["version_id"]) == ("manual", "FIR-0002-bbbb")


def test_png_text_chunks_are_removed_and_pixels_kept(data: Path, tmp_path: Path) -> None:
    info = PngInfo()
    info.add_text("Author", "Officer name")
    buf = io.BytesIO()
    Image.fromarray(tagged(data, tmp_path, "FIR-0002-bbbb")).save(buf, "PNG", pnginfo=info)
    clean = ingest.strip_png(buf.getvalue())
    assert b"Officer name" in buf.getvalue() and b"Officer name" not in clean
    assert np.array_equal(np.asarray(Image.open(io.BytesIO(clean))), np.asarray(Image.open(buf)))


def test_jpeg_comments_and_xmp_are_removed() -> None:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "white").save(buf, "JPEG")
    raw = buf.getvalue()
    com = b"\xff\xfe" + struct.pack(">H", 2 + 11) + b"secret note"
    xmp = b"http://ns.adobe.com/xap/1.0/\x00<x>owner</x>"
    app1 = b"\xff\xe1" + struct.pack(">H", 2 + len(xmp)) + xmp
    dirty = raw[:2] + com + app1 + raw[2:]
    clean = ingest.strip_jpeg(dirty, 1)
    assert b"secret" not in clean and b"owner" not in clean and clean == raw  # nothing else changed


# ---- check ------------------------------------------------------------------------------------

def test_check_counts_and_catches_a_changed_file(data: Path, tmp_path: Path) -> None:
    folder = tmp_path / "inbox" / "pixel7__daylight__flat"
    folder.mkdir(parents=True)
    (folder / "p1.jpg").write_bytes(phone_jpeg(tagged(data, tmp_path, page=1), gps=False, orientation=1))
    run_ingest(data, tmp_path / "inbox", tmp_path / "set")
    out = check.check(tmp_path / "set", data, target=400)
    assert out["problems"] == [] and (out["captures"], out["target_met"], out["incomplete_copies"]) == (1, False, 1)
    [row] = list(csv.DictReader(open(tmp_path / "set" / "manifest.csv", encoding="utf-8")))
    (tmp_path / "set" / row["file"]).write_bytes(b"changed")
    assert any("SHA-256" in p for p in check.check(tmp_path / "set", data)["problems"])
