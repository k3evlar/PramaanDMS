"""Field tagger (Phase 13): word labelling, training windows, and the trained model (the last
test needs the model files and skips without them)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.legalhash.tagger import TAGS, windows
from app.legalhash.wordpiece import WordPiece
from ml.train.field_tagger.labels import key_text, label

ROOT = Path(__file__).resolve().parents[2]


def test_label_places_values_on_ocr_words() -> None:
    words = ["1.", "District:", "Navgarh", "2.", "Police", "Station:", "Lake", "View", "3.", "FIR", "No.:", "0130/2023"]
    values = [("district", "Navgarh", 0.1), ("police_station", "Lake View", 0.15), ("fir_number", "0130/2023", 0.2)]
    lab = label(words, values)
    assert lab.matched == 3 and lab.unmatched == []
    assert lab.tags == ["O", "O", "B-district", "O", "O", "O", "B-police_station", "I-police_station", "O", "O", "O",
                        "B-fir_number"]


def test_label_tolerates_ocr_misreads_but_not_other_text() -> None:
    lab = label(["District:", "Navgarb"], [("district", "Navgarh", 0.0)])
    assert lab.tags == ["O", "B-district"]  # one letter misread is still the value
    lab = label(["District:", "Rampur"], [("district", "Navgarh", 0.0)])
    assert lab.matched == 0 and lab.unmatched == [("district", "Navgarh")]  # never guessed


def test_label_uses_height_when_the_same_text_is_printed_twice() -> None:
    words = ["Report:", "12/03/2025", "Incident:", "12/03/2025"]
    heights = [0.1, 0.1, 0.5, 0.5]
    lab = label(words, [("date_of_incident", "12/03/2025", 0.5), ("date_of_report", "12/03/2025", 0.1)], heights)
    assert lab.tags == ["O", "B-date_of_report", "O", "B-date_of_incident"]


def test_key_text() -> None:
    assert key_text("Lake View, 0130/2023") == "lakeview01302023"


def test_training_windows_match_the_worker_windows(tmp_path: Path) -> None:
    pytest.importorskip("torch")  # the training code needs PyTorch (.venv-eval); CI checks the worker side only
    from ml.train.field_tagger.train import windows as train_windows

    vocab = tmp_path / "vocab.txt"
    vocab.write_text("\n".join(["[PAD]", "[UNK]", "[CLS]", "[SEP]", "na", "##v", "##garh", "lake"]) + "\n", encoding="utf-8")
    wp = WordPiece(vocab)
    words = ["navgarh", "lake", "x"] * 120
    tags = ["B-district", "O", "O"] * 120
    a = train_windows(wp, words, tags, 64, 40)
    b = windows(wp, words, tags, 64, 40)
    assert a == b
    assert all(lab == -100 or 0 <= lab < len(TAGS) for w in a for lab in w["labels"])


@pytest.fixture(scope="module")
def trained():  # type: ignore[no-untyped-def]
    pytest.importorskip("onnxruntime")
    folder = ROOT / "data" / "models" / "field_tagger" / "muril_v1"
    if not (folder / "export.json").exists():
        pytest.skip("trained field tagger not present (data/models is not in git)")
    from app.legalhash.tagger import FieldTagger

    return FieldTagger.load(folder)


def test_trained_tagger_is_repeatable_and_finds_fields(trained) -> None:  # type: ignore[no-untyped-def]
    words = ["1.", "District:", "Navgarh", "2.", "Police", "Station:", "Lake", "View", "3.", "FIR", "No.:", "0130/2023"]
    tags1, p1 = trained.tag(words)
    tags2, p2 = trained.tag(list(words))
    assert tags1 == tags2 and p1 == p2
    pages = ROOT / "data" / "field_tagger" / "val_pages.jsonl"
    if not pages.exists():
        pytest.skip("labelled val pages not built (python -m ml.train.field_tagger.data --val)")
    rows = [json.loads(x) for x in pages.read_text(encoding="utf-8").splitlines()][:40]
    right = total = 0
    for r in rows:
        pred, _ = trained.tag(r["words"])
        for g, p in zip(r["tags"], pred, strict=True):
            if g != "O":
                total += 1
                right += g[2:] == p[2:]
    assert right / total > 0.6  # val F1 of the chosen checkpoint is 0.768
