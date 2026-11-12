"""Legal Hash verdict (Phase 15): F, N and V combined as in LEGAL_HASH_SPEC.md section 9."""

from __future__ import annotations

from app.legalhash.narrative import Sentence
from app.legalhash.verdict import combine, narrative_changes, visual_unsure
from app.legalhash.visual import PageResult


def ch(key: str, major: bool) -> dict:
    return {"kind": "x", "key": key, "major": major, "detail": "", "original": [], "candidate": []}


def test_no_change_and_nothing_unreadable_is_equivalent() -> None:
    assert combine([], []).verdict == "Equivalent"


def test_any_clear_change_is_tampered_and_major_wins() -> None:
    c = combine([ch("district", False)], [], n_changes=[ch("narrative", True)])
    assert (c.verdict, c.severity) == ("Tampered", "Major")
    c = combine([], [], n_changes=[ch("narrative", False)])
    assert (c.verdict, c.severity) == ("Tampered", "Minor")


def test_unreadable_without_change_is_inconclusive() -> None:
    c = combine([], [ch("fir_number", True)], v_unsure=[ch("seals", False)])
    assert c.verdict == "Inconclusive" and len(c.could_not_verify) == 2


def test_a_change_wins_over_unreadable_parts_which_are_still_listed() -> None:
    c = combine([ch("district", True)], [ch("fir_number", True)])
    assert c.verdict == "Tampered" and c.could_not_verify


def test_visual_change_on_a_photo_can_be_a_warning() -> None:
    v = [ch("stamp", True)]
    assert combine([], [], v_changes=v, photo=True, v_photo_mode="tampered").verdict == "Tampered"
    w = combine([], [], v_changes=v, photo=True, v_photo_mode="warning")
    assert w.verdict == "Equivalent" and w.warnings == v
    assert combine([], [], v_changes=v, photo=False, v_photo_mode="warning").verdict == "Tampered"


def S(i: int, text: str) -> Sentence:
    return Sentence(i, text, text, page=2, boxes=((2, 10.0, 20.0 * i, 300.0, 20.0 * i + 15),), conf=0.95)


def fake_bits(texts: list[str]) -> list[str]:
    """256-bit codes: equal texts give equal codes; a text with "not" differs in 40 bits."""
    out = []
    for t in texts:
        base = "01" * 128
        if "never" in t:
            base = "1" * 60 + base[60:]
        out.append(base)
    return out


LEX = frozenset({"brick", "knife", "house", "street", "lights", "working", "returned", "night", "left", "seen"})


def test_narrative_unchanged_gives_no_change() -> None:
    a = [S(0, "I left the house."), S(1, "The street lights were working."), S(2, "I returned at night.")]
    changes, unsure, info = narrative_changes(a, list(a), fake_bits, 0.05, LEX)
    assert changes == [] and unsure == [] and info["read"]


def test_negation_and_word_swap_and_wording_are_reported_with_boxes() -> None:
    a = [S(0, "I left the house."), S(1, "The street lights were working."), S(2, "He hit me with a brick.")]
    b = [S(0, "I left the house."), S(1, "The street lights were not working."), S(2, "He hit me with a knife.")]
    changes, _, _ = narrative_changes(a, b, fake_bits, 0.05, LEX)
    kinds = {c["kind"]: c for c in changes}
    assert kinds["negation_flipped"]["major"] is True
    assert kinds["narrative_word_swapped"]["major"] is False
    assert kinds["negation_flipped"]["original"][0]["boxes"] == [[2, 10.0, 20.0, 300.0, 35.0]]
    c = [S(0, "I left the house."), S(1, "I have never seen him."), S(2, "He hit me with a brick.")]
    changes, _, _ = narrative_changes(a, c, fake_bits, 0.05, LEX)
    assert any(x["kind"] == "narrative_wording_changed" and x["distance"] > 0.05 for x in changes)


def test_a_missing_narrative_is_could_not_verify() -> None:
    a = [S(0, "I left the house.")]
    changes, unsure, info = narrative_changes(a, None, fake_bits, 0.05, LEX)
    assert changes == [] and unsure[0]["kind"] == "narrative_unreadable" and "copy" in unsure[0]["detail"]
    assert not info["read"]


def test_only_unaligned_pages_with_seals_are_unreadable() -> None:
    res = [PageResult(1, False, regions=0), PageResult(2, False, regions=3), PageResult(3, True, regions=2)]
    u = visual_unsure(res)
    assert len(u) == 1 and "page 2" in u[0]["detail"]


def test_word_boxes_join_into_one_box_per_line() -> None:
    from app.legalhash.verdict import line_boxes

    words = [(2, 100.0, 500.0, 160.0, 520.0), (2, 170.0, 502.0, 260.0, 521.0), (2, 100.0, 540.0, 200.0, 560.0),
             (3, 100.0, 500.0, 150.0, 520.0)]
    assert line_boxes(words) == [[2, 100.0, 500.0, 260.0, 521.0], [2, 100.0, 540.0, 200.0, 560.0],
                                 [3, 100.0, 500.0, 150.0, 520.0]]
    assert line_boxes([]) == []
