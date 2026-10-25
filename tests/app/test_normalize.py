"""Phase 7: every normalization rule, with every example from docs/CRITICAL_FIELDS.md section 3."""

from __future__ import annotations

import pytest

from app.legalhash.normalize import common, homoglyphs, normalize


def v(kind: str, raw: str) -> str:
    return normalize(kind, raw).value


# ---- examples written in docs/CRITICAL_FIELDS.md section 3 ---------------------------

@pytest.mark.parametrize("kind, raw, expected", [
    ("date", "05-03-2026", "2026-03-05"),
    ("time", "2:30 PM", "14:30"),
    ("time", "14.30 hrs", "14:30"),
    ("number", "Rs 5,00,000/-", "500000"),
    ("name", "Shri RAMESH  KUMAR", "ramesh kumar"),
    ("place", "P.S.  Station A", "p.s. station a"),
    ("section", "u/s 303(2) BNS", "BNS:303(2)"),
    ("section", "Section 303 (2) of BNS", "BNS:303(2)"),
    ("vehicle", "ZZ-01-AB-1234", "ZZ01AB1234"),
    ("fir_number", "0142/2026", "142/2026"),
    ("phone", "+91 10879 32910", "1087932910"),
    ("officer_rank", "Sub-Inspector", "SUB_INSPECTOR"),
    ("officer_rank", "SI", "SUB_INSPECTOR"),
    # LEGAL_HASH_SPEC.md section 5 and CRITICAL_FIELDS.md section 2
    ("number", "5,00,000", "500000"),
    ("number", "500000", "500000"),
    ("number", "5 lakh", "500000"),
    ("date", "12/03/2026", "2026-03-12"),
    ("date", "12-03-2026", "2026-03-12"),
    ("date", "12 March 2026", "2026-03-12"),
    ("date", "12th Mar 2026", "2026-03-12"),
    ("time", "2:30 PM", "14:30"),
    ("name", "Shri Suresh Yadav", "suresh yadav"),
    ("vehicle", "ZZ 01 AB 1234", "ZZ01AB1234"),
])
def test_documented_examples(kind: str, raw: str, expected: str) -> None:
    n = normalize(kind, raw)
    assert n.value == expected and n.parsed and n.raw == raw


def test_id_with_a_space_inside_does_not_match_the_real_value() -> None:
    n = normalize("fir_number", "14 2/2026")  # D40: the space is content
    assert not n.parsed and n.value != v("fir_number", "142/2026")


# ---- every format the dataset prints is equivalent ------------------------------------

@pytest.mark.parametrize("raws", [
    ["15/08/2025", "15-08-2025", "15.08.2025", "15 August 2025", "15th Aug 2025"],
    ["1/9/2025", "01/09/2025", "1st Sep 2025", "1 Sept 2025"],
])
def test_date_formats_are_equivalent(raws: list[str]) -> None:
    assert len({v("date", r) for r in raws}) == 1


@pytest.mark.parametrize("raws", [["16:45", "4:45 PM", "16.45 hrs"], ["00:15", "12:15 AM", "00.15 hrs"],
                                  ["12:30", "12:30 PM", "12.30 hrs"]])
def test_time_formats_are_equivalent(raws: list[str]) -> None:
    assert len({v("time", r) for r in raws}) == 1


@pytest.mark.parametrize("raw", ["Rs 2,51,722/-", "Rs. 251722", "Rs. 2,51,722.00", "251,722", "₹ 2,51,722"])
def test_amount_formats_are_equivalent(raw: str) -> None:
    assert v("amount", raw) == "251722"


def test_lakh_words() -> None:
    assert v("amount", "Rs 6 lakh") == "600000" and v("amount", "1.5 lakh") == "150000"
    assert v("amount", "2 crore") == "20000000"


@pytest.mark.parametrize("raw", ["ZZ 21 LM 1672", "ZZ-21-LM-1672", "ZZ21LM1672", "zz21lm1672"])
def test_vehicle_formats_are_equivalent(raw: str) -> None:
    assert v("vehicle", raw) == "ZZ21LM1672"


@pytest.mark.parametrize("raw", ["1012531090", "+91 10125 31090", "+9110125 31090", "01012531090"])
def test_phone_formats_are_equivalent(raw: str) -> None:
    assert v("phone", raw) == "1012531090"


@pytest.mark.parametrize("raw", ["u/s 331(4), 305, 3(5) BNS", "Sections 331(4), 305 and 3(5) of BNS",
                                 "331(4) BNS, 305 BNS, 3(5) BNS", "BNS Sec. 331(4), 305, 3(5)",
                                 "BNS Sec. 3(5), 331(4), 305", "u/s 305, 331 (4), 3 (5) BNS"])
def test_section_formats_and_order_are_equivalent(raw: str) -> None:
    assert v("law_sections", raw) == "BNS:3(5),BNS:305,BNS:331(4)"  # string order, as in labels.json


def test_sections_with_several_acts_and_a_year() -> None:
    assert v("section", "u/s 303(2) BNS and 25 IPC") == "BNS:303(2),IPC:25"
    assert v("section", "Section 303(2) of the Bharatiya Nyaya Sanhita, 2023") == "BNS:303(2)"
    assert v("section", "u/s 173 BNSS") == "BNSS:173"


def test_fir_number_padding_is_format() -> None:
    assert v("fir_number", "0200/2025") == v("fir_number", "200/2025") == "200/2025"


@pytest.mark.parametrize("a, b", [("Smt Usha Mishra", "USHA MISHRA"), ("Dr. A. Rao", "a. rao"),
                                  ("Shri  Suresh   Yadav", "suresh yadav")])
def test_names_ignore_case_spacing_and_honorifics(a: str, b: str) -> None:
    assert v("name", a) == v("name", b)


def test_honorific_alone_is_kept() -> None:
    assert v("name", "Shri") == "shri"


@pytest.mark.parametrize("raw, code", [("Inspector", "INSPECTOR"), ("Assistant Sub-Inspector", "ASSISTANT_SUB_INSPECTOR"),
                                       ("ASI", "ASSISTANT_SUB_INSPECTOR"), ("sub inspector", "SUB_INSPECTOR")])
def test_rank_codes(raw: str, code: str) -> None:
    assert v("officer_rank", raw) == code


def test_unknown_rank_is_kept_and_flagged() -> None:
    n = normalize("officer_rank", "Superintendent")
    assert n.value == "superintendent" and "unknown_rank" in n.flags and not n.parsed


def test_age() -> None:
    assert v("accused_ages", "43 years") == v("accused_ages", "43") == "43"


# ---- one-digit and one-character edits are always different ---------------------------

@pytest.mark.parametrize("kind, a, b", [
    ("date", "12/03/2026", "13/03/2026"), ("date", "12 March 2026", "12 March 2025"),
    ("time", "14:30", "14:31"), ("time", "2:30 PM", "2:30 AM"),
    ("amount", "Rs 2,51,722/-", "Rs 2,51,742/-"), ("amount", "Rs 5 lakh", "Rs 6 lakh"),
    ("fir_number", "498/2026", "4 98/2026"), ("fir_number", "142/2026", "143/2026"),
    ("vehicle", "ZZ 21 LM 1672", "ZZ 21 LM 1673"), ("phone", "1055706189", "1055706187"),
    ("exhibit_ids", "EX/573/2025", "EX/073/2025"), ("officer_id", "ZZP964930", "ZZP964931"),
    ("accused_ages", "43 years", "44 years"), ("law_sections", "u/s 303(2) BNS", "u/s 303(3) BNS"),
    ("law_sections", "u/s 303(2) BNS", "u/s 303(2), 305 BNS"),
    ("name", "Rajesh Pandey", "Yogesh Pandey"),
])
def test_single_edits_change_the_value(kind: str, a: str, b: str) -> None:
    assert v(kind, a) != v(kind, b)


@pytest.mark.parametrize("kind, raw", [("amount", "Rs 2,14,ooo/-"), ("amount", "Rs 2,1,4000"), ("amount", "Rs 2 14 000"),
                                       ("date", "1 2/03/2026"), ("date", "31/02/2026"), ("time", "25:10"),
                                       ("time", "1 1.20 hrs"), ("vehicle", "ZZ 21-LM 1672"), ("phone", "10125 3109")])
def test_values_that_do_not_parse_fall_back_to_raw(kind: str, raw: str) -> None:
    n = normalize(kind, raw)
    assert not n.parsed and n.value.startswith("raw:")


def test_two_digit_year_is_flagged() -> None:
    n = normalize("date", "12/03/26")
    assert n.value == "2026-03-12" and "two_digit_year" in n.flags


# ---- common steps ---------------------------------------------------------------------

def test_nfc() -> None:
    assert common("José")[0] == "José"


def test_zero_width_is_removed_with_a_warning() -> None:
    n = normalize("amount", "Rs 2,51,​722/-")
    assert n.value == "251722" and "zero_width_removed" in n.flags
    assert v("name", "Ra‍jesh") == "rajesh"


def test_homoglyph_is_flagged_not_fixed() -> None:
    cyr = "Rаjesh Pandey"  # Cyrillic small a
    n = normalize("name", cyr)
    assert "homoglyph" in n.flags and n.value != v("name", "Rajesh Pandey")
    assert homoglyphs("ZZ 21 LM 1672") == [] and homoglyphs("ЗZ21") == ["З"]


def test_non_ascii_digits_are_flagged() -> None:
    n = normalize("amount", "Rs ٥,000")  # Arabic-Indic digit five
    assert "homoglyph" in n.flags and not n.parsed and n.value != v("amount", "Rs 5,000")
    assert v("date", "١٢/03/2026") != v("date", "12/03/2026")


def test_latin_accents_are_not_homoglyphs() -> None:
    assert homoglyphs("José") == []


def test_unknown_kind_is_an_error() -> None:
    with pytest.raises(ValueError):
        normalize("shoe_size", "9")


def test_missing_space_around_the_month_name_is_still_the_date() -> None:
    assert v("date", "16 January2026") == v("date", "16January 2026") == "2026-01-16"
    assert not normalize("date", "1 6 January 2026").parsed  # a space inside the digits is content (D40)


@pytest.mark.parametrize("kind, a, b", [("place", "Court of the JMFC, Kesarpur.", "Court of the JMFC, Kesarpur"),
                                        ("name", "Rohit Bose,", "Rohit Bose")])
def test_trailing_punctuation_is_not_part_of_a_name_or_place(kind: str, a: str, b: str) -> None:
    assert v(kind, a) == v(kind, b)


def test_spaces_in_names_and_places_are_format_for_fingerprints() -> None:
    from app.legalhash.normalize import match_form
    assert match_form("officer_name", v("officer_name", "PRAM OD ANSARI")) == match_form("officer_name", v("officer_name", "Pramod Ansari"))
    assert match_form("place", v("place", "Hospital Road")) == match_form("place", v("place", "Hospital  Ro ad"))
    assert v("officer_name", "Pramod Ansari") == "pramod ansari"  # the stored value keeps its spaces
    assert match_form("fir_number", "142/2026") == "142/2026"  # other types are unchanged


def test_rank_with_stray_punctuation_and_time_with_middle_dot() -> None:
    assert v("officer_rank", ". Assistant Sub-Inspector") == "ASSISTANT_SUB_INSPECTOR"
    assert v("time", "2:30·PM") == "14:30"


@pytest.mark.parametrize("kind, raw, clean", [("name", "' Anil Agarwal", "Anil Agarwal"), ("time", "16:45°", "16:45"),
                                             ("amount", "Rs 23,000/-.", "Rs 23,000/-"), ("fir_number", "0142/2026.", "142/2026")])
def test_stray_punctuation_at_the_edges_is_dropped(kind: str, raw: str, clean: str) -> None:
    assert v(kind, raw) == v(kind, clean)


def test_names_places_and_items_match_on_letters_and_digits() -> None:
    from app.legalhash.normalize import match_form
    assert match_form("custody_holders", v("custody_holders", "Ashok' Reddy")) == match_form("custody_holders", v("custody_holders", "Ashok Reddy"))
    a = v("property_items", "Gate lock (black); quantity: two")
    assert match_form("property_items", a) == match_form("property_items", v("property_items", "Gate lock (black), quantity: two"))
    assert match_form("property_items", a) != match_form("property_items", v("property_items", "Gate lock (brown), quantity: two"))
    assert match_form("custody_dates", "raw:18:08.2024") == "raw:18:08.2024"  # dates stay strict (D40)
