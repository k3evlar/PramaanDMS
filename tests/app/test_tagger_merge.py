"""Field tagger merge (Phase 13): rules first, the tagger fills gaps, and a disagreement lowers
confidence instead of picking a value silently. A stand-in tagger returns fixed tags."""

from __future__ import annotations

from typing import Any

import pytest

from app.legalhash.fields import Page, Word, extract, rows_of
from app.legalhash.tagger import CONFLICT_CONF, TAGS, pick, runs, windows
from app.legalhash.wordpiece import WordPiece

KEY = b"k" * 32
LINES = [
    "FIRST INFORMATION REPORT",
    "1. District: Navgarh",
    "2. Police Station: Lake View",
    "3. FIR No.: 0130/2023",
    "Victim(s): Ritu Yadav",
    "Seen near: ZZ01AB1234",  # no rule label: the vehicle number here is a value the rules miss
]


def page() -> Page:
    words = []
    for r, line in enumerate(LINES):
        x = 50.0
        for t in line.split():
            words.append(Word(t, x, 100.0 + 40 * r, x + 12 * len(t), 120.0 + 40 * r, 0.99))
            x += 12 * len(t) + 10
    return Page(1, words)


class FakeTagger:
    meta = {"onnx": {"fp32": {"sha256": "f" * 64}}}

    def __init__(self, marks: dict[str, tuple[str, float]]) -> None:
        self.marks = marks  # word text -> (tag, probability)

    def tag(self, words: list[str]) -> tuple[list[str], list[float]]:
        tags = [self.marks.get(w, ("O", 0.99))[0] for w in words]
        return tags, [self.marks.get(w, ("O", 0.99))[1] for w in words]


def fields_of(rec: dict[str, Any], f: str) -> list[dict[str, Any]]:
    return [e for e in rec["fields"] if e["field"] == f]


def test_without_a_tagger_the_record_is_the_rules_record() -> None:
    rec = extract([page()], KEY, "FIR")
    assert "tagger" not in rec
    assert [e["value"] for e in fields_of(rec, "district")] == ["navgarh"]
    assert fields_of(rec, "vehicle_numbers") == []


def test_tagger_fills_a_field_the_rules_missed() -> None:
    rec = extract([page()], KEY, "FIR", FakeTagger({"ZZ01AB1234": ("B-vehicle_numbers", 0.97)}))
    v = fields_of(rec, "vehicle_numbers")
    assert len(v) == 1 and "tagger" in v[0]["flags"] and v[0]["conf"] <= 0.97
    assert rec["tagger"]["added"] == 1 and rec["tagger"]["conflicts"] == 0


def test_agreement_changes_nothing() -> None:
    base = extract([page()], KEY, "FIR")
    rec = extract([page()], KEY, "FIR", FakeTagger({"Navgarh": ("B-district", 0.99), "Lake": ("B-police_station", 0.99),
                                                    "View": ("I-police_station", 0.99)}))
    assert rec["fields"] == base["fields"]
    assert rec["tagger"] == {"version": "1", "model_sha256": "f" * 64, "added": 0, "conflicts": 0, "min_prob": 0.3,
                             "conf_mode": "min"}


def test_a_conflict_lowers_confidence_and_keeps_the_rule_value() -> None:
    # The tagger reads "Lake" alone as the police station: it disagrees with the rules' "Lake View".
    rec = extract([page()], KEY, "FIR", FakeTagger({"Lake": ("B-police_station", 0.99)}))
    ps = fields_of(rec, "police_station")
    assert len(ps) == 1 and ps[0]["value"] == "lake view"  # never replaced silently
    assert "tagger_conflict" in ps[0]["flags"] and ps[0]["conf"] == CONFLICT_CONF
    assert rec["tagger"]["conflicts"] == 1 and "tagger_conflict" in rec["flags"]


def test_a_conflict_makes_verify_say_could_not_verify() -> None:
    from app.verify.rules import decide

    orig = extract([page()], KEY, "FIR")
    cand = extract([page()], KEY, "FIR", FakeTagger({"Lake": ("B-police_station", 0.99)}))
    out = decide(orig, cand, original_pages=1, candidate_pages=1)
    assert out.verdict != "Tampered"


def test_unsure_tagger_runs_are_ignored() -> None:
    base = extract([page()], KEY, "FIR")
    rec = extract([page()], KEY, "FIR", FakeTagger({"ZZ01AB1234": ("B-vehicle_numbers", 0.2),
                                                    "Lake": ("B-police_station", 0.25)}))
    assert rec["fields"] == base["fields"]


def test_a_value_inside_another_field_is_not_added() -> None:
    # "Navgarh" already belongs to district; tagging it as a victim name must not add it.
    rec = extract([page()], KEY, "FIR", FakeTagger({"Navgarh": ("B-victim_names", 0.99)}))
    assert [e["value"] for e in fields_of(rec, "victim_names")] == ["ritu yadav"]


def test_runs_follow_bio_tags() -> None:
    tags = ["O", "B-district", "I-district", "B-district", "I-police_station", "O", "I-fir_number"]
    got = runs(tags, [1.0, 0.9, 0.8, 0.95, 0.7, 1.0, 0.6])
    assert [(r.field, r.start, r.end, r.prob) for r in got] == [
        ("district", 1, 3, 0.8), ("district", 3, 4, 0.95), ("police_station", 4, 5, 0.7), ("fir_number", 6, 7, 0.6)]


def test_windows_cover_every_word_and_pick_the_central_window(tmp_path: Any) -> None:
    vocab = tmp_path / "vocab.txt"
    vocab.write_text("\n".join(["[PAD]", "[UNK]", "[CLS]", "[SEP]", "a", "b"]) + "\n", encoding="utf-8")
    wp = WordPiece(vocab)
    words = ["a", "b"] * 150
    ws = windows(wp, words, None, max_len=64, stride=40)
    assert {wi for w in ws for wi in w["word_of"] if wi >= 0} == set(range(len(words)))
    import numpy as np

    probs = [(w, np.tile(np.eye(len(TAGS))[1], (len(w["ids"]), 1))) for w in ws]
    tags, p = pick(probs, len(words))
    assert tags == [TAGS[1]] * len(words) and p == [1.0] * len(words)


@pytest.mark.parametrize("line", LINES)
def test_page_rows_are_found(line: str) -> None:
    assert line in [r.text for r in rows_of(page())]
