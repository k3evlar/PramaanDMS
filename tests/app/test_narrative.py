"""Narrative view (Phase 12): masking, sentence windows, alignment and the negation check."""

from __future__ import annotations

import pytest

from app.legalhash.narrative import (Sentence, align, mask, mask_sentences, negation_counts, negation_flips,
                                     windows)


def sents(*texts: str) -> list[Sentence]:
    return [Sentence(i, t, t) for i, t in enumerate(texts)]


def test_mask_replaces_entities_with_placeholders() -> None:
    names = {"rakesh saxena"}
    s = mask_sentences(["At around 4:45 PM on 1 January 2025, Rakesh Saxena paid Rs 73,000/- for 2 phones."], names)
    assert s[0].masked == "At around <TIME> on <DATE>, <NAME> paid <AMOUNT> for <NUMBER> phones."
    assert s[0].raw.startswith("At around 4:45 PM")


def test_entity_changes_vanish_but_wording_changes_stay() -> None:
    names = {"rakesh saxena", "deepak das"}
    a = mask_sentences(["Rakesh Saxena saw the car at 10:30 on 12/03/2025."], names)[0].masked
    b = mask_sentences(["Deepak Das saw the car at 11:45 on 13/03/2025."], names)[0].masked
    c = mask_sentences(["Rakesh Saxena did not see the car at 10:30 on 12/03/2025."], names)[0].masked
    assert a == b  # F compares entities exactly; N must not see them
    assert a != c


def test_mask_keeps_text_without_entities() -> None:
    assert mask("No entities here.", []) == "No entities here."
    assert mask("a  b\n c", []) == "a b c"


def test_windows_of_three_with_stride_one() -> None:
    w = windows(sents("A.", "B.", "C.", "D.", "E."))
    assert [c.sentences for c in w] == [(0, 1, 2), (1, 2, 3), (2, 3, 4)]
    assert w[1].text == "B. C. D."
    assert [c.sentences for c in windows(sents("A.", "B."))] == [(0, 1)]  # shorter than a window
    assert windows([]) == []
    with pytest.raises(ValueError):
        windows(sents("A."), size=0)


def test_window_confidence_is_the_lowest_of_its_sentences() -> None:
    s = [Sentence(0, "A.", "A.", conf=0.9), Sentence(1, "B.", "B.", conf=0.4), Sentence(2, "C.", "C.", conf=None)]
    assert windows(s)[0].conf == 0.4


def test_align_finds_added_and_removed_items() -> None:
    def cost(x: str, y: str) -> float:
        return 0.0 if x == y else 1.0

    pairs = align(list("abcd"), list("abxcd"), cost)
    assert [(p.a, p.b) for p in pairs] == [(0, 0), (1, 1), (None, 2), (2, 3), (3, 4)]
    pairs = align(list("abcd"), list("acd"), cost)
    assert [(p.a, p.b) for p in pairs] == [(0, 0), (1, None), (2, 1), (3, 2)]
    assert align([], [], cost) == []
    # A changed item costs less than a gap on each side (0.5 + 0.5), so it stays a pair.
    assert [(p.a, p.b, p.cost) for p in align(list("ab"), list("xb"), cost)] == [(0, 0, 1.0), (1, 1, 0.0)]


@pytest.mark.parametrize("text,count", [
    ("The lights were working.", 0),
    ("The lights were not working.", 1),
    ("He didn't see it and never came back.", 2),
    ("He didnt see it.", 1),  # OCR dropped the apostrophe
    ("He didn’t see it.", 1),  # curly apostrophe
    ("NOT GUILTY", 1),
    ("Nothing was taken, none of us saw him, nor did the guard.", 3),
    ("I want it. Isn on the note. Knot.", 0),  # look-alikes are not cues
    ("He cannot say.", 1),
])
def test_negation_counts(text: str, count: int) -> None:
    assert negation_counts(text) == count


def test_negation_flip_found_in_the_aligned_sentence() -> None:
    a = sents("I left the house.", "The street lights were working.", "I returned at night.")
    b = sents("I left the house.", "The street lights were not working.", "I returned at night.")
    flips = negation_flips(a, b)
    assert len(flips) == 1 and (flips[0].original_sentence, flips[0].original_count, flips[0].candidate_count) == (1, 0, 1)


def test_no_flip_for_ocr_noise_or_an_added_sentence() -> None:
    a = sents("I left the house.", "The street lights were working.", "I returned at night.")
    b = sents("I lef the hous.", "The streat lights were werking.", "No one was there.", "I returned at night.")
    assert negation_flips(a, b) == []  # the added sentence has a cue but matches nothing


LEX = frozenset({"brick", "knife", "house", "shop", "grey", "red", "motorcycle", "returning", "home", "seized",
                 "accused", "complainant", "street", "lights", "working"})


def test_word_swap_found_when_a_real_word_replaces_another() -> None:
    from app.legalhash.narrative import word_swaps

    a = sents("He hit me with a brick.", "A grey motorcycle was seized from the accused.")
    b = sents("He hit me with a knife.", "A red motorcycle was seized from the complainant.")
    got = word_swaps(a, b, LEX)
    assert [(s.removed, s.added) for s in got] == [(("brick",), ("knife",)), (("grey", "accused"), ("red", "complainant"))]


def test_no_word_swap_for_ocr_misreads_or_function_words() -> None:
    from app.legalhash.narrative import word_swaps

    a = sents("I was returning home.", "The street lights were working.", "He went to the house.")
    b = sents("I was retuming horne.", "The streat lights were werking.", "He went into a house.")
    assert word_swaps(a, b, LEX) == []  # misreads are non-words or close matches; "to"/"into" are function words
    assert word_swaps(a, a, LEX) == []


def test_word_swap_needs_a_word_on_both_sides() -> None:
    from app.legalhash.narrative import word_swaps

    a = sents("He went to the house.")
    assert word_swaps(a, sents("He went to the big house."), LEX) == []  # an added word alone is not a swap


def test_load_lexicon_keeps_whole_ascii_words(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from app.legalhash.narrative import load_lexicon

    p = tmp_path / "vocab.txt"
    p.write_text("[PAD]\n##ing\nthe\nKnife\nab\nचाकू\nbrick2\n", encoding="utf-8")
    assert load_lexicon(p) == frozenset({"the", "knife"})
