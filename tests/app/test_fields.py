"""Phase 7: field extraction, fingerprints and comparison on synthetic pages.

Pages are built in code (the dataset files are not in the repository): a label column at x=60
and a value column at x=250, one row every 14 units, like the FIR-Tamper templates.
"""

from __future__ import annotations

import hashlib

import pytest

from app.legalhash.fields import Page, Word, extract, pages_from_ocr
from app.legalhash.fingerprint import compare, fingerprint, key_id
from app.legalhash.normalize import match_form

KEY = b"k" * 32
CW = 6.0  # width of one character


def words(text: str, x: float, y: float, h: float = 10.0) -> list[Word]:
    out = []
    for part in text.split(" "):
        if part:
            out.append(Word(part, x, y, x + CW * len(part), y + h))
        x += CW * (len(part) + 1)
    return out


def page(rows: list[tuple[str, str] | tuple[str, str, float]], number: int = 1) -> Page:
    """rows: (label, value) or (label, value, extra_gap_in_rows)."""
    ws: list[Word] = []
    y = 40.0
    for r in rows:
        label, value = r[0], r[1]
        y += 14.0 * (1 + (r[2] if len(r) > 2 else 0))
        if label:
            ws += words(label, 60, y)
        if value:
            ws += words(value, 250 if label or not value[:1].isupper() or True else 60, y)
    return Page(number, ws)


def narr_page(sentences: list[str], heading: str = "14. First information contents:", after: str = "15. Action taken:",
              number: int = 2) -> Page:
    ws = words(heading, 60, 54)
    text = " ".join(sentences)
    y, line = 68.0, ""
    for w in text.split(" "):
        if len(line) + len(w) + 1 > 70:
            ws += words(line, 60, y)
            y, line = y + 14, w
        else:
            line = f"{line} {w}".strip()
    ws += words(line, 60, y)
    ws += words(after, 60, y + 28)
    ws += words("Registered the case and took up investigation.", 250, y + 28)
    return Page(number, ws)


def fir(**over: str) -> list[Page]:
    v = {"district": "Chandoli", "ps": "Lake View", "fir": "0847/2025", "sec": "Sections 318(4) and 319(2) of BNS",
         "occ": "30th Apr 2025 at 20.50 hrs", "rep": "1st May 2025 at 17.15 hrs",
         "place": "Sector 11, near the railway crossing", "name": "Bharat Rawat", "rel": "S/o Rakesh Sharma",
         "addr": "House No. 351, Patel Chowk, Chandoli", "phone": "+91 10300 13024, 1005506995",
         "acc1": "1. Rohit Bose, S/o Amit Sharma, Age: 60 years", "acc2": "2. Shri Vikas Rao, S/o Mohan Rao, Age: 33 years",
         "victim": "Prakash Mishra", "veh": "ZZ 11 LM 3945", "value": "Rs 2,14,000/-",
         "item1": "1. SIM card (white), quantity: one", "item2": "2. Phone cover (brown), quantity: two",
         "oname": "Pankaj Sharma", "rank": "Assistant Sub-Inspector", "oid": "ZZP958757"}
    v.update(over)
    p1 = page([("", "FIRST INFORMATION REPORT"), ("1. District:", v["district"]), ("2. Police Station:", v["ps"]),
               ("3. FIR No.:", v["fir"]), ("4. Acts and Sections:", v["sec"]),
               ("5. Date & time of occurrence:", v["occ"]), ("6. Information received at PS:", v["rep"]),
               ("7. Place of occurrence:", v["place"]), ("8. Complainant / Informant", "", 0.5),
               ("Name:", v["name"]), ("Father's/Husband's name:", v["rel"]), ("Address:", v["addr"]),
               ("Phone:", v["phone"]), ("9. Known suspects / accused:", v["acc1"], 0.5), ("", v["acc2"]),
               ("10. Victim(s):", v["victim"]), ("11. Vehicle No(s).:", v["veh"]),
               ("12. Total value of property:", v["value"]), ("13. Property involved:", v["item1"]), ("", v["item2"])])
    # The title is centred, not in the label column.
    p1.words = [Word(w.text, w.x0 + 120, w.y0, w.x1 + 120, w.y1) if w.y0 == 54.0 else w for w in p1.words]
    sentences = [s for s in over.get("narr", "").split("|") if s] or [
        "My name is Bharat Rawat.", "On 30th Apr 2025 at about 20.50 hrs, I was near the railway crossing.",
        "Cash worth Rs 2,14,000/- was missing from my bag.", "Rohit Bose was seen running away.",
        "I request that strict action be taken."]
    p2 = narr_page(sentences)
    p2.words += words("16. Officer in charge", 60, 300) + words("Name:", 60, 314) + words(v["oname"], 250, 314)
    p2.words += words("Rank:", 60, 328) + words(v["rank"], 250, 328) + words("ID No.:", 60, 342) + words(v["oid"], 250, 342)
    return [p1, p2]


def fields_of(rec: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for f in rec["fields"]:
        out.setdefault(f["field"], []).append(f["value"])
    return out


def changes(a: list[Page], b: list[Page]) -> list[tuple[str, str, bool]]:
    return [(c.kind, c.key, c.major) for c in compare(extract(a, KEY), extract(b, KEY))]


# ---- extraction -----------------------------------------------------------------------

def test_fir_fields_are_found_and_normalized() -> None:
    rec = extract(fir(), KEY)
    f = fields_of(rec)
    assert rec["doc_type"] == "FIR" and rec["doc_type_source"] == "title"
    assert f["fir_number"] == ["847/2025"] and f["law_sections"] == ["BNS:318(4),BNS:319(2)"]
    assert f["date_of_incident"] == ["2025-04-30"] and f["time_of_incident"] == ["20:50"]
    assert f["date_of_report"] == ["2025-05-01"] and f["time_of_report"] == ["17:15"]
    assert f["complainant_name"] == ["bharat rawat"] and f["complainant_relative_name"] == ["rakesh sharma"]
    assert f["phone_numbers"] == ["1030013024", "1005506995"] and f["vehicle_numbers"] == ["ZZ11LM3945"]
    assert f["accused_names"] == ["rohit bose", "vikas rao"] and f["accused_relative_names"] == ["amit sharma", "mohan rao"]
    assert f["accused_ages"] == ["60", "33"] and f["property_value"] == ["214000"]
    assert f["property_items"] == ["sim card (white), quantity: one", "phone cover (brown), quantity: two"]
    assert f["officer_name"] == ["pankaj sharma"] and f["officer_rank"] == ["ASSISTANT_SUB_INSPECTOR"]
    assert f["officer_id"] == ["ZZP958757"] and "phone" not in str(f.get("phone_numbers"))


def test_item_row_starting_with_a_label_word_is_not_a_label() -> None:
    f = fields_of(extract(fir(), KEY))
    assert len(f["phone_numbers"]) == 2  # "2. Phone cover" stayed a property item


def test_every_field_keeps_page_box_raw_text_and_fingerprint() -> None:
    rec = extract(fir(), KEY)
    f = next(e for e in rec["fields"] if e["field"] == "fir_number")
    assert f["page"] == 1 and f["raw"] == "0847/2025" and f["boxes"][0][0] == 1 and len(f["boxes"][0]) == 5
    assert f["fp"] == fingerprint(KEY, "fir_number", "847/2025") and f["conf"] == 1.0


def test_narrative_entities() -> None:
    rec = extract(fir(), KEY)
    ents = [(e["type"], e["value"], e["sentence"]) for e in rec["entities"]]
    assert ("name", "bharat rawat", 0) in ents and ("date", "2025-04-30", 1) in ents and ("time", "20:50", 1) in ents
    assert ("amount", "214000", 2) in ents and ("name", "rohit bose", 3) in ents
    assert all(e["fp"] == fingerprint(KEY, f"narr:{e['type']}", match_form(e["type"], e["value"])) for e in rec["entities"])


def test_seal_text_below_the_id_row_is_not_added_to_the_id() -> None:
    pages = fir()
    pages[1].words += words("H I L L ROAD", 255, 367)  # ring letters about 1.8 rows below "ID No."
    assert fields_of(extract(pages, KEY))["officer_id"] == ["ZZP958757"]


def test_wrapped_value_is_joined() -> None:
    pages = fir(place="Sector 11, near the")
    pages[0].words += words("railway crossing", 250, pages[0].words[-1].y0 + 0)  # placeholder, replaced below
    rows = [("", "FIRST INFORMATION REPORT"), ("7. Place of occurrence:", "Sector 11, near the"), ("", "railway crossing"),
            ("10. Victim(s):", "Prakash Mishra")]
    rec = extract([page(rows)], KEY, "FIR")
    assert fields_of(rec)["place_of_incident"] == ["sector 11, near the railway crossing"]


def test_glued_label_from_ocr() -> None:
    p = Page(1, words("FIRST INFORMATION REPORT", 180, 54) + words("3. FIR No.:0200/2025", 60, 68))
    assert fields_of(extract([p], KEY))["fir_number"] == ["200/2025"]


def test_unknown_document_gives_a_warning_not_a_guess() -> None:
    rec = extract([Page(1, words("Some other paper", 60, 60))], KEY)
    assert rec["doc_type"] is None and rec["fields"] == [] and rec["warnings"] == ["document type not recognised"]


def test_given_type_is_used_when_the_title_is_unreadable() -> None:
    rec = extract([page([("3. FIR No.:", "142/2026")])], KEY, "FIR")
    assert rec["doc_type_source"] == "given" and fields_of(rec)["fir_number"] == ["142/2026"]


# ---- equivalence traps: format only, zero changes --------------------------------------

@pytest.mark.parametrize("over", [
    {"fir": "847/2025"},
    {"occ": "30/04/2025 at 20:50", "rep": "01-05-2025 at 5:15 PM"},
    {"sec": "BNS Sec. 319(2), 318(4)"}, {"sec": "u/s 318(4), 319(2) BNS"},
    {"name": "BHARAT RAWAT", "acc1": "1. ROHIT BOSE, S/o AMIT SHARMA, Age: 60 years"},
    {"victim": "Shri Prakash Mishra"},
    {"veh": "ZZ-11-LM-3945"}, {"veh": "ZZ11LM3945"},
    {"phone": "1030013024, +91 10055 06995"},
    {"value": "Rs. 2,14,000.00"}, {"value": "Rs. 214000"},
    {"rank": "ASI"},
])
def test_format_changes_give_no_change(over: dict[str, str]) -> None:
    assert changes(fir(), fir(**over)) == []


def test_zero_width_inside_a_label_gives_no_change_and_a_warning() -> None:
    pages = fir(acc1="1. Rohit Bose, S/o Amit Sharma, A​ge: 60 years")
    rec = extract(pages, KEY)
    assert compare(extract(fir(), KEY), rec) == [] and "zero_width_removed" in rec["flags"]


def test_zero_width_inside_a_value_is_flagged_on_the_field() -> None:
    rec = extract(fir(value="Rs 2,14,​000/-"), KEY)
    f = next(e for e in rec["fields"] if e["field"] == "property_value")
    assert f["value"] == "214000" and "zero_width_removed" in f["flags"]


# ---- real edits are caught --------------------------------------------------------------

@pytest.mark.parametrize("over, key", [
    ({"occ": "30th Apr 2025 at 20.51 hrs"}, "time_of_incident"),
    ({"rep": "2nd May 2025 at 17.15 hrs"}, "date_of_report"),
    ({"value": "Rs 2,14,001/-"}, "property_value"),
    ({"fir": "0848/2025"}, "fir_number"), ({"fir": "08 47/2025"}, "fir_number"),
    ({"veh": "ZZ 11 LM 3946"}, "vehicle_numbers"), ({"oid": "ZZP958758"}, "officer_id"),
    ({"acc1": "1. Rohit Bose, S/o Amit Sharma, Age: 61 years"}, "accused_ages"),
    ({"sec": "Sections 318(4), 319(2) and 3(5) of BNS"}, "law_sections"),
    ({"rank": "Inspector"}, "officer_rank"), ({"ps": "Lake Vlew"}, "police_station"),
])
def test_one_edit_is_caught_on_its_field(over: dict[str, str], key: str) -> None:
    assert changes(fir(), fir(**over)) == [("field_changed", key, True)]


def test_name_change_is_reported_once_not_for_its_pairs() -> None:
    ch = changes(fir(), fir(acc1="1. Rohan Bose, S/o Amit Sharma, Age: 60 years"))
    assert ch == [("field_changed", "accused_names", True)]


def test_name_order_change_is_minor() -> None:
    swapped = fir(acc1="1. Shri Vikas Rao, S/o Mohan Rao, Age: 33 years", acc2="2. Rohit Bose, S/o Amit Sharma, Age: 60 years")
    assert changes(fir(), swapped) == [("order_changed", "accused_names", False)]


def test_address_change_is_minor() -> None:
    assert changes(fir(), fir(addr="House No. 352, Patel Chowk, Chandoli")) == [("field_changed", "complainant_address", False)]


def test_homoglyph_in_a_value_is_flagged_and_changes_the_field() -> None:
    rec = extract(fir(name="Bhаrat Rawat"), KEY)
    f = next(e for e in rec["fields"] if e["field"] == "complainant_name")
    assert "homoglyph" in f["flags"] and "homoglyph" in rec["flags"]
    assert ("field_changed", "complainant_name", True) in [(c.kind, c.key, c.major) for c in compare(extract(fir(), KEY), rec)]


def test_narrative_entity_edit_is_caught() -> None:
    narr = "My name is Bharat Rawat.|On 30th Apr 2025 at about 20.50 hrs, I was near the railway crossing.|" \
           "Cash worth Rs 2,14,500/- was missing from my bag.|Rohit Bose was seen running away.|I request that strict action be taken."
    assert changes(fir(), fir(narr=narr)) == [("entity_changed", "narrative", True)]


def test_sentence_without_entities_added_changes_no_entity() -> None:
    narr = "My name is Bharat Rawat.|It was a cold evening.|On 30th Apr 2025 at about 20.50 hrs, I was near the railway crossing.|" \
           "Cash worth Rs 2,14,000/- was missing from my bag.|Rohit Bose was seen running away.|I request that strict action be taken."
    assert changes(fir(), fir(narr=narr)) == []  # wording is N's job (Phase 12), D104


def test_sentence_with_an_entity_added_is_caught() -> None:
    narr = "My name is Bharat Rawat.|On 30th Apr 2025 at about 20.50 hrs, I was near the railway crossing.|" \
           "Cash worth Rs 2,14,000/- was missing from my bag.|Rohit Bose was seen running away.|" \
           "Rohit Bose came back on 1st May 2025.|I request that strict action be taken."
    assert ("entity_added", "narrative", True) in changes(fir(), fir(narr=narr))


# ---- fingerprints ------------------------------------------------------------------------

def test_fingerprint_is_an_hmac_not_a_plain_hash() -> None:
    fp = fingerprint(KEY, "date_of_report", "2026-03-12")
    assert fp != hashlib.sha256(b"date_of_report:2026-03-12").hexdigest()
    assert fp != fingerprint(b"j" * 32, "date_of_report", "2026-03-12")
    assert fp != fingerprint(KEY, "date_of_incident", "2026-03-12")  # the field name is inside the HMAC


def test_records_from_different_keys_cannot_be_compared() -> None:
    a, b = extract(fir(), KEY), extract(fir(), b"j" * 32)
    assert a["key_id"] != b["key_id"] and a["key_id"] == key_id(KEY)
    with pytest.raises(ValueError):
        compare(a, b)


def test_record_carries_its_versions() -> None:
    rec = extract(fir(), KEY)
    assert rec["extractor_version"] == "1" and rec["rules_version"] == "1" and rec["fingerprint_version"] == "1"


# ---- OCR input ---------------------------------------------------------------------------

def test_pages_from_ocr_find_rows_on_the_cleaned_page_and_keep_original_boxes() -> None:
    # The cleaned page is the original scaled by 2 (to_original maps cleaned -> original by 0.5).
    words_ = [("FIRST", 300, 54), ("INFORMATION", 340, 54), ("REPORT", 420, 54), ("3.", 60, 82), ("FIR", 75, 82),
              ("No.:", 95, 82), ("0142/2026", 250, 82)]
    ocr_words = []
    for t, x, y in words_:
        ox, oy, w, h = x / 2, y / 2, len(t) * 3.0, 5.0
        ocr_words.append({"text": t, "x": ox, "y": oy, "w": w, "h": h, "conf": 0.9,
                          "quad": [[ox, oy], [ox + w, oy], [ox + w, oy + h], [ox, oy + h]]})
    result = {"pages": [{"page": 1, "words": ocr_words,
                         "preprocess": {"to_original": [[0.5, 0, 0], [0, 0.5, 0], [0, 0, 1]]}}]}
    rec = extract(pages_from_ocr(result), KEY)
    f = next(e for e in rec["fields"] if e["field"] == "fir_number")
    assert f["value"] == "142/2026" and f["conf"] == 0.9 and f["boxes"][0][1:] == [125.0, 41.0, 152.0, 46.0]


def test_wrapped_line_starting_with_a_date_or_age_is_not_a_new_item() -> None:
    rows = [("", "FINAL REPORT (CHARGE SHEET)"), ("12. Accused charge-sheeted:", "1. Manoj Negi, S/o Ravi Negi, Age:"),
            ("", "31 years"), ("20. Chain of custody of seized property:", ""),
            ("", "1. Seized at the spot by Ajay Singh on 03.06.2023"),
            ("", "2. Deposited in the store (malkhana) with Mohan Shah on"), ("", "03.06.2023"),
            ("", "3. Sent to the laboratory through Naresh Khan on 10.06.2023")]
    p = page(rows)
    # custody rows are printed near the label column, like the template
    p.words = [Word(w.text, w.x0 - 166, w.y0, w.x1 - 166, w.y1) if w.y0 >= 110 else w for w in p.words]
    f = fields_of(extract([p], KEY))
    assert f["accused_names"] == ["manoj negi"] and f["accused_ages"] == ["31"]
    assert f["custody_holders"] == ["ajay singh", "mohan shah", "naresh khan"]
    assert f["custody_dates"] == ["2023-06-03", "2023-06-03", "2023-06-10"]


def test_item_number_without_its_full_stop_still_starts_an_item() -> None:
    rows = [("", "FINAL REPORT (CHARGE SHEET)"), ("18. List of witnesses:", "1. Ashok Sandhu"), ("", "2 Smt Radha Khan")]
    assert fields_of(extract([page(rows)], KEY))["witness_names"] == ["ashok sandhu", "radha khan"]


def test_relation_marker_read_without_its_o() -> None:
    f = fields_of(extract(fir(acc1="1. Rohit Bose, S/ Amit Sharma, Age: 60 years", rel="s/oRakesh Sharma"), KEY))
    assert f["accused_names"][0] == "rohit bose" and f["accused_relative_names"][0] == "amit sharma"
    assert f["complainant_relative_name"] == ["rakesh sharma"]


def test_a_name_split_by_ocr_is_not_a_change() -> None:
    assert changes(fir(), fir(oname="Pank aj Sharma")) == []
