"""Narrative hash (Phase 12): tokenizer, training data helpers, model integrity, and the trained
model on the hand-made set (the last group needs the trained model files, like the Docker tests
need Docker, and skips without them)."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from app.legalhash.narrative import hamming, negation_counts
from app.legalhash.narrative_model import ModelIntegrityError, NarrativeModel, sha256_file
from app.legalhash.wordpiece import WordPiece
from ml.train.narrative_hash.data import _changed, match_windows, ocr_noise, ratio, synthetic_edit

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "tests" / "fixtures"


@pytest.fixture
def wp(tmp_path: Path) -> WordPiece:
    vocab = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "the", "police", "seize", "##d", "a", "car", ",", ".", "<",
             ">", "NAME", "un", "##aff", "##able", "Ü", "##ber"]
    p = tmp_path / "vocab.txt"
    p.write_text("\n".join(vocab) + "\n", encoding="utf-8")
    return WordPiece(p)


def test_wordpiece_splits_words_and_punctuation(wp: WordPiece) -> None:
    assert wp.basic("The police  seized a car, <NAME>.") == ["The", "police", "seized", "a", "car", ",", "<", "NAME", ">", "."]
    v = wp.vocab
    assert wp.ids("police seized") == [v["police"], v["seize"], v["##d"]]
    assert wp.ids("unaffable") == [v["un"], v["##aff"], v["##able"]]
    assert wp.ids("The") == [v["[UNK]"]]  # cased: "The" is not "the"
    assert wp.ids("Über") == [v["Ü"], v["##ber"]]  # accents kept


def test_wordpiece_encode_adds_cls_sep_and_truncates(wp: WordPiece) -> None:
    v = wp.vocab
    assert wp.encode("a car", 128) == [v["[CLS]"], v["a"], v["car"], v["[SEP]"]]
    assert wp.encode("a car a car a car", 4) == [v["[CLS]"], v["a"], v["car"], v["[SEP]"]]
    assert wp.encode("", 8) == [v["[CLS]"], v["[SEP]"]]


def test_wordpiece_drops_control_characters_and_long_words(wp: WordPiece) -> None:
    assert wp.basic("a\x00car​\tthe") == ["acar", "the"]  # zero-width and NUL removed, tab is a space
    assert wp.ids("a" * 101) == [wp.unk]


def test_wordpiece_matches_hugging_face_on_real_text() -> None:
    transformers = pytest.importorskip("transformers")
    folder = next((ROOT / "data" / "models").glob("muril-base-cased@*"), None)
    if folder is None:
        pytest.skip("MuRIL not fetched (python -m ml.eval.baselines.embed --fetch)")
    hf = transformers.AutoTokenizer.from_pretrained(str(folder), local_files_only=True)  # nosec B615
    mine = WordPiece(folder / "vocab.txt")
    texts = [e[k] for e in json.loads((FIX / "narrative_handmade_edits.json").read_text(encoding="utf-8"))["edits"]
             for k in ("original", "edited")]
    texts += [r[k] for r in json.loads((FIX / "narrative_noisy_reads.json").read_text(encoding="utf-8"))["reads"]
              for k in ("clean", "ocr")]
    for t in texts:
        assert mine.encode(t, 128) == hf(t, truncation=True, max_length=128)["input_ids"], t


def test_ocr_noise_changes_text_but_never_a_negation() -> None:
    rng = random.Random(1)
    text = "The guard did not open the gate. I never saw him again, and nothing was taken."
    outs = [ocr_noise(text, rng) for _ in range(200)]
    assert any(o != text for o in outs)
    assert all(negation_counts(o) == negation_counts(text) for o in outs)


def test_synthetic_edit_changes_the_text() -> None:
    rng = random.Random(2)
    text = "I was near the gate before the incident. He had seen the accused. All witnesses were present."
    for _ in range(50):
        got = synthetic_edit(text, rng, ["A different sentence was written here."])
        assert got is not None and got[1] != text and got[0] in ("negation", "modal", "swap", "sentence")


def test_changed_windows_are_found_by_alignment() -> None:
    from app.legalhash.narrative import Sentence, windows

    def w(*s: str) -> list:
        return windows([Sentence(i, x, x) for i, x in enumerate(s)])

    ref = w("A one.", "B two.", "C three.", "D four.", "E five.")
    edited = w("A one.", "B two.", "C was not three.", "D four.", "E five.")
    got = _changed(ref, edited, None)
    assert [i for i, _ in got] == [0, 1, 2]  # every window that holds the edited sentence
    assert all("not" in t for _, t in got)
    assert _changed(ref, ref, None) == []
    noisy = w("A onc.", "B two.", "C three.", "D four.", "E fivc.")
    assert [i for i, _ in match_windows(ref, noisy)] == [0, 1, 2]
    assert ratio("abc", "abc") == 1.0


def test_hamming() -> None:
    assert hamming("0000", "0000") == 0.0
    assert hamming("0101", "0000") == 0.5
    with pytest.raises(ValueError):
        hamming("01", "011")


def test_a_swapped_model_file_is_refused(tmp_path: Path) -> None:
    (tmp_path / "narrative_hash.onnx").write_bytes(b"original model bytes")
    (tmp_path / "vocab.txt").write_text("[PAD]\n[UNK]\n[CLS]\n[SEP]\n", encoding="utf-8")
    meta = {"bits": 256, "max_len": 128, "vocab": {"file": "vocab.txt", "sha256": sha256_file(tmp_path / "vocab.txt")},
            "onnx": {"fp32": {"file": "narrative_hash.onnx", "sha256": sha256_file(tmp_path / "narrative_hash.onnx")}}}
    (tmp_path / "export.json").write_text(json.dumps(meta), encoding="utf-8")
    (tmp_path / "narrative_hash.onnx").write_bytes(b"swapped model bytes")
    with pytest.raises(ModelIntegrityError):
        NarrativeModel.load(tmp_path)
    expected = {"narrative_hash.onnx": "0" * 64, "vocab.txt": meta["vocab"]["sha256"]}
    with pytest.raises(ModelIntegrityError):
        NarrativeModel.load(tmp_path, expected=expected)


MODEL = ROOT / "data" / "models" / "narrative_hash" / "muril_v1"


@pytest.fixture(scope="module")
def trained() -> NarrativeModel:
    pytest.importorskip("onnxruntime")
    if not (MODEL / "export.json").exists():
        pytest.skip("trained narrative hash not present (data/models is not in git; see docs/MODEL_CARD.md)")
    return NarrativeModel.load(MODEL)


def test_trained_model_gives_the_same_bits_for_the_same_input(trained: NarrativeModel) -> None:
    texts = ["The accused was seen near the gate at <TIME>.", "I have not given any money to the accused."]
    first, second = trained.bits(texts), trained.bits(list(texts))
    assert first == second and all(len(b) == 256 for b in first)
    assert trained.bits(texts[:1]) == first[:1]  # batch size does not change the bits


def test_trained_model_on_the_hand_made_set_matches_the_recorded_result(trained: NarrativeModel) -> None:
    from ml.train.narrative_hash.handmade import score

    recorded = json.loads((ROOT / "analysis" / "narrative_hash" / "results" / "handmade.json").read_text(encoding="utf-8"))
    got = score(trained, recorded["threshold"])
    for k in ("edits_caught", "edits_caught_with_both_checks", "noisy_flagged", "noisy_flagged_by_checks"):
        assert got[k] == recorded[k], k
    assert got["edits_caught_with_both_checks"] >= 45 and got["noisy_flagged"] + got["noisy_flagged_by_checks"] <= 5
