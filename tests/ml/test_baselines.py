"""Baselines (Phase 11): fingerprints and distances with known answers, the set loader on a tiny
made-up dataset, and the score and evaluate steps end to end."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

from ml.eval.baselines import methods as m
from ml.eval.baselines import run
from ml.eval.baselines.data import load_set, ocr_seconds, ocr_text
from ml.eval.baselines.embed import masked_mean, windows


def write(p: Path, data: bytes) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return p


def page_image(text: str, size: tuple[int, int] = (620, 877)) -> Image.Image:
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    for i in range(14):
        d.text((40, 60 + 50 * i), f"{text} line {i}: value {1000 + 7 * i}", fill="black")
    d.rectangle([380, 700, 560, 800], fill="black")
    return im


def jpg(im: Image.Image, **kw: object) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=95, **kw)
    return buf.getvalue()


def test_sha256_is_exact(tmp_path: Path) -> None:
    a = write(tmp_path / "a.bin", b"same bytes")
    b = write(tmp_path / "b.bin", b"same bytes")
    c = write(tmp_path / "c.bin", b"same bytez")
    assert m.sha_distance(m.sha_fp([a]), m.sha_fp([b])) == 0.0
    assert m.sha_distance(m.sha_fp([a]), m.sha_fp([c])) == 1.0
    assert m.sha_distance(m.sha_fp([a, c]), m.sha_fp([c, a])) == 1.0  # page order counts
    assert run.predict("sha256", 0.0, None) == "Identical"
    assert run.predict("sha256", 1.0, None) == "Tampered"


def test_ppdeep_same_bytes_zero_unrelated_bytes_far(tmp_path: Path) -> None:
    rng = np.random.default_rng(7)
    data = rng.integers(0, 256, 20000, dtype=np.uint8).tobytes()
    a = write(tmp_path / "a.bin", data)
    edited = bytearray(data)
    edited[10000:10010] = b"0123456789"
    b = write(tmp_path / "b.bin", bytes(edited))
    c = write(tmp_path / "c.bin", rng.integers(0, 256, 20000, dtype=np.uint8).tobytes())
    fa, fb, fc = m.ppdeep_fp([a]), m.ppdeep_fp([b]), m.ppdeep_fp([c])
    assert m.ppdeep_distance(fa, fa) == 0.0
    assert fa != fb
    # A 10-byte edit in 20 kB still scores as a full match: fuzzy hashes are blind to small edits.
    assert m.ppdeep_distance(fa, fb) == 0.0
    assert m.ppdeep_distance(fa, fc) == 100.0
    # Files are joined in page order, so two files hash like their concatenation.
    half = write(tmp_path / "h1.bin", data[:10000]), write(tmp_path / "h2.bin", data[10000:])
    assert m.ppdeep_fp(list(half)) == fa


def test_tlsh_without_a_fingerprint_is_inconclusive() -> None:
    assert m.tlsh_distance(None, "T1ABC") is None
    assert run.predict("tlsh", None, 50.0) == "Inconclusive"


def test_phash_ignores_jpeg_but_sees_a_page_change(tmp_path: Path) -> None:
    im = page_image("Original")
    png = io.BytesIO()
    im.save(png, "PNG")
    a = write(tmp_path / "a.png", png.getvalue())
    b = write(tmp_path / "b.jpg", jpg(im))
    other = page_image("Original")
    ImageDraw.Draw(other).rectangle([40, 40, 560, 400], fill="black")  # a large block added
    c = write(tmp_path / "c.jpg", jpg(other))
    fa, fb, fc = m.phash_fp([a]), m.phash_fp([b]), m.phash_fp([c])
    assert len(fa) == 1 and len(fa[0]) == 16  # 64 bits as hex
    assert m.phash_distance(fa, fb) <= 2
    assert m.phash_distance(fa, fc) >= 8  # measured 10 of 64 bits for this block
    assert m.phash_distance(fa, fa + fb) == 64.0  # a page added


def test_phash_reads_exif_rotation(tmp_path: Path) -> None:
    im = page_image("Rotated")
    upright = write(tmp_path / "up.jpg", jpg(im))
    exif = Image.Exif()
    exif[0x0112] = 6  # stored turned; a viewer turns it 90 degrees clockwise
    turned = write(tmp_path / "turned.jpg", jpg(im.transpose(Image.Transpose.ROTATE_90), exif=exif))
    assert m.phash_distance(m.phash_fp([upright]), m.phash_fp([turned])) <= 2


def test_phash_renders_pdf_pages(tmp_path: Path) -> None:
    pdf = io.BytesIO()
    page_image("P1").save(pdf, "PDF", save_all=True, append_images=[page_image("P2")], resolution=72)
    p = write(tmp_path / "doc.pdf", pdf.getvalue())
    assert len(m.phash_fp([p])) == 2


def test_ocr_diff_known_values() -> None:
    a = m.ocr_diff_fp("The accused  was SEEN near the gate at 10:30 on Monday")
    assert m.ocr_diff_distance(a, m.ocr_diff_fp("the accused was seen\nnear the gate at 10:30 on monday")) == 0.0
    # One word of 11 changed: ratio 2 * 10 / 22, distance 1 / 11.
    b = m.ocr_diff_fp("The accused was NOT near the gate at 10:30 on Monday")
    assert m.ocr_diff_distance(a, b) == pytest.approx(1 - 20 / 22)
    assert m.ocr_diff_distance([], []) == 0.0
    assert m.ocr_diff_distance(a, []) == 1.0


def test_cosine_distance() -> None:
    assert m.cosine_distance(np.array([1.0, 0.0]), np.array([2.0, 0.0])) == pytest.approx(0.0)
    assert m.cosine_distance(np.array([1.0, 0.0]), np.array([0.0, 3.0])) == pytest.approx(1.0)
    assert m.cosine_distance(np.array([0.0, 0.0]), np.array([1.0, 0.0])) == 1.0


def test_embedding_windows_and_masked_mean() -> None:
    assert windows(list(range(5)), 2) == [[0, 1], [2, 3], [4]]
    assert windows([], 510) == [[]]
    with pytest.raises(ValueError):
        windows([1], 0)
    hidden = np.array([[[1.0, 1.0], [3.0, 5.0], [100.0, 100.0]], [[5.0, 9.0], [0.0, 0.0], [7.0, 7.0]]])
    mask = np.array([[0, 1, 0], [1, 0, 0]])  # one real token in each window
    assert masked_mean(hidden, mask).tolist() == [4.0, 7.0]
    assert masked_mean(hidden, np.zeros((2, 3))).tolist() == [0.0, 0.0]


def test_ocr_text_reading_order_and_seconds() -> None:
    pages = [{"words": [{"text": "B", "block": 0, "line": 1}, {"text": "A1", "block": 0, "line": 0},
                        {"text": "A2", "block": 0, "line": 0}], "ms": {"preprocess": 500.0, "ocr": 1500.0}},
             {"words": [{"text": "C", "block": 0, "line": 0}], "ms": {"preprocess": 250.0, "ocr": 750.0}}]
    assert ocr_text(pages) == "A1 A2\nB\n\nC"
    assert ocr_seconds(pages) == 3.0


# A tiny made-up dataset: one base with an untouched version, one Equivalent and one Tampered
# version, each in three captures (all labels written by hand).

def make_dataset(root: Path) -> Path:
    data = root / "ds"
    versions = []
    rows = []
    spec = [("B-0001-aaaa", "NONE", "none", ("Identical", "Equivalent", "Equivalent"), "None", "E0"),
            ("B-0001-bbbb", "F_FONT", "format", ("Equivalent",) * 3, "None", "E0"),
            ("B-0001-cccc", "T_DATE", "field", ("Tampered",) * 3, "Major", "E2"),
            ("B-0001-dddd", "N_MODAL", "narrative", ("Tampered",) * 3, "Minor", "E12")]
    for vid, tc, group, exp, sev, ec in spec:
        files = {"digital": f"tampered/B-0001/{vid}.pdf", "scan_sim": f"captures/scan_sim/B-0001/{vid}.pdf",
                 "photo_sim": [f"captures/photo_sim/B-0001/{vid}_p1.jpg"]}
        versions.append({"version_id": vid, "original_id": "B-0001", "doc_type": "FIR", "split": "val",
                         "tamper_class": tc, "group": group, "files": files})
        for cap, e in zip(("digital", "scan_sim", "photo_sim"), exp, strict=True):
            rows.append({"sample_id": f"{vid}-{cap}", "expected_verdict": e, "severity": sev, "e_class": ec})
    (data).mkdir(parents=True)
    (data / "labels.json").write_text(json.dumps({"seed": 1, "versions": versions}), encoding="utf-8")
    with open(data / "labels_eclass.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["sample_id", "expected_verdict", "severity", "e_class"])
        w.writeheader()
        w.writerows(rows)
    (data / "manifest.json").write_text(json.dumps({"dataset_hash": "d" * 64, "split_hashes": {"val": "v" * 64},
                                                    "files": {}}), encoding="utf-8")
    excl = root / "ml" / "data" / "eval_exclude_v3.csv"
    excl.parent.mkdir(parents=True)
    excl.write_text("version_id,kept_version_id\nB-0001-dddd,B-0001-cccc\n", encoding="utf-8")
    # Files for the byte baselines: original bytes, an equal copy, and changed bytes.
    rng = np.random.default_rng(3)
    original, changed = (rng.integers(0, 256, 30000, dtype=np.uint8).tobytes() for _ in range(2))
    for v in versions:
        body = {"NONE": original, "F_FONT": original + b"font"}.get(v["tamper_class"], changed)
        write(data / v["files"]["digital"], body)
        write(data / v["files"]["scan_sim"], body + b"scan")
        write(data / v["files"]["photo_sim"][0], body + b"photo")
    return data


def test_load_set_skips_repeated_versions_and_finds_the_original(tmp_path: Path) -> None:
    data = make_dataset(tmp_path)
    copies, originals = load_set("val", data, tmp_path)
    assert [c.copy_id for c in copies][:3] == ["B-0001-aaaa-digital", "B-0001-aaaa-scan_sim", "B-0001-aaaa-photo_sim"]
    assert len(copies) == 9  # dddd is a listed repeat (D112)
    assert originals["B-0001"].copy_id == "B-0001-aaaa-digital"
    tampered = [c for c in copies if c.expected == "Tampered"]
    assert {c.severity for c in tampered} == {"Major"} and tampered[0].conditions == (tampered[0].capture,)
    with pytest.raises(ValueError):
        load_set("train", data, tmp_path)


def test_score_and_evaluate_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data = make_dataset(tmp_path)
    monkeypatch.setattr(run, "load_set", lambda name, d: load_set(name, d, tmp_path))
    scores, results = tmp_path / "scores", tmp_path / "results"
    assert run.score("val", ["sha256", "ppdeep"], data, 1, scores, False) == 0
    meta, rows = run.read_scores(scores / "val" / "ppdeep.jsonl")
    assert meta["baseline"] == "ppdeep" and meta["copies"] == 9 and meta["dataset_hash"] == "d" * 64
    assert rows["B-0001-aaaa-digital"]["distance"] == 0.0
    assert run.evaluate("val", "val", ["sha256", "ppdeep"], data, scores, results, False) == 0
    rep = json.loads((results / "baselines_val.json").read_text(encoding="utf-8"))
    sha = rep["baselines"]["sha256"]["operating_points"]["exact"]["metrics"]
    # Only the original's own digital file has the same bytes; every other copy differs.
    assert sha["all"]["confusion"]["Identical"] == {"Identical": 1}
    assert sha["all"]["false_alarm_on_equivalent"]["value"] == 1.0
    assert sha["all"]["tampered_recall"]["value"] == 1.0
    ss = rep["baselines"]["ppdeep"]
    assert ss["auc_tune"] == 1.0  # the changed bytes are always further than the equal ones
    bal = ss["operating_points"]["balanced"]["metrics"]["all"]
    assert bal["tampered_recall"]["value"] == 1.0 and bal["false_alarm_on_equivalent"]["value"] == 0.0
    assert ss["operating_points"]["balanced"]["tampered_by_group"]["field"]["all"] == {"k": 3, "n": 3}
    per = ss["operating_points"]["per_capture"]
    assert set(per["threshold"]) == {"digital", "scan_sim", "photo_sim"}
    assert per["metrics"]["all"]["tampered_recall"]["value"] == 1.0
    assert set(ss["auc_tune_by_capture"]) == {"digital", "scan_sim", "photo_sim"}


def test_test_sets_are_refused_before_phase_27(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run.score("test", ["sha256"], tmp_path, 1, tmp_path, False) == 2
    assert run.evaluate("val_sample", "test_sample", ["sha256"], tmp_path, tmp_path, tmp_path, False) == 2
    assert run.evaluate("test", "val", ["sha256"], tmp_path, tmp_path, tmp_path, True) == 2
    assert "Phase 27" in capsys.readouterr().err


def test_unknown_baseline_is_refused() -> None:
    with pytest.raises(SystemExit):
        run.main(["score", "--set", "val", "--baselines", "md5"])


def test_report_fills_markers_in_place(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from ml.eval.baselines import report

    data = make_dataset(tmp_path)
    monkeypatch.setattr(run, "load_set", lambda name, d: load_set(name, d, tmp_path))
    scores, results = tmp_path / "scores", tmp_path / "results"
    run.score("val", ["sha256", "ppdeep"], data, 1, scores, False)
    run.evaluate("val", "val", ["sha256", "ppdeep"], data, scores, results, False)
    doc = tmp_path / "RESULTS.md"
    doc.write_text("intro\n<!-- baselines:val_balanced:start -->\n<!-- baselines:val_balanced:end -->\nend\n", encoding="utf-8")
    monkeypatch.setattr(report, "RESULTS", results)
    monkeypatch.setattr(report, "DOC", doc)
    monkeypatch.setattr(report, "VERIFY", tmp_path / "none.json")
    assert report.main() == 0
    once = doc.read_text(encoding="utf-8")
    assert "| ppdeep | all |" in once and "| ssdeep | all | not run yet |" in once and "1.000 (3 of 3)" in once and "| tlsh | all | not run yet |" in once
    assert once.startswith("intro\n") and once.endswith("end\n")
    report.main()
    assert doc.read_text(encoding="utf-8") == once  # a re-run replaces the table, it does not add one
