"""Verdict rules v1 (Phase 8): each verdict on crafted field maps, and D41 (a clear edit wins)."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from app.verify.rules import decide


def field(name: str, fp: str, *, index: int = 0, conf: float = 0.99, parsed: bool = True, page: int = 1,
          flags: list[str] | None = None) -> dict[str, Any]:
    return {"field": name, "index": index, "fp": fp, "page": page, "boxes": [[page, 10, 20, 110, 40]],
            "conf": conf, "parsed": parsed, "flags": flags or []}


def entity(etype: str, fp: str, sentence: int, *, conf: float = 0.99) -> dict[str, Any]:
    return {"type": etype, "sentence": sentence, "fp": fp, "page": 2, "boxes": [[2, 50, 60, 90, 80]], "conf": conf,
            "parsed": True, "flags": []}


def fmap(fields: list[dict[str, Any]], entities: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"key_id": "hk1:test", "fields": fields, "entities": entities or [], "name_index": []}


ORIGINAL = fmap([field("fir_number", "f1"), field("date_of_report", "d1"), field("complainant_address", "a1"),
                 field("accused_names", "n1", index=0), field("accused_names", "n2", index=1)],
                [entity("date", "e1", 0), entity("amount", "e2", 1)])


def run(candidate: dict[str, Any], pages: int = 2, **kw: Any):  # type: ignore[no-untyped-def]
    return decide(ORIGINAL, candidate, original_pages=2, candidate_pages=pages, **kw)


def edit(fn) -> dict[str, Any]:  # type: ignore[no-untyped-def]
    c = copy.deepcopy(ORIGINAL)
    fn(c)
    return c


def test_same_fingerprints_give_equivalent() -> None:
    out = run(copy.deepcopy(ORIGINAL))
    assert (out.verdict, out.severity, out.changes, out.could_not_verify) == ("Equivalent", "None", [], [])


def test_a_clear_critical_change_is_tampered_major_with_field_and_location() -> None:
    out = run(edit(lambda c: c["fields"][0].update(fp="f2")))
    assert (out.verdict, out.severity) == ("Tampered", "Major")
    [ch] = out.changes
    assert ch["kind"] == "field_changed" and ch["key"] == "fir_number"
    assert ch["original"][0]["boxes"] == [[1, 10, 20, 110, 40]] and ch["candidate"][0]["page"] == 1


def test_a_non_critical_change_is_minor() -> None:
    out = run(edit(lambda c: c["fields"][2].update(fp="a2")))
    assert (out.verdict, out.severity) == ("Tampered", "Minor")


def test_list_order_only_is_minor() -> None:
    def swap(c: dict[str, Any]) -> None:
        c["fields"][3]["index"], c["fields"][4]["index"] = 1, 0
    out = run(edit(swap))
    assert (out.verdict, out.severity) == ("Tampered", "Minor") and out.changes[0]["kind"] == "order_changed"


def test_a_low_confidence_difference_is_inconclusive_not_tampered() -> None:
    out = run(edit(lambda c: c["fields"][1].update(fp="d2", conf=0.4)))
    assert (out.verdict, out.severity, out.changes) == ("Inconclusive", "None", [])
    assert [u["key"] for u in out.could_not_verify] == ["date_of_report"]


def test_a_value_that_does_not_parse_is_not_a_clear_change() -> None:
    out = run(edit(lambda c: c["fields"][0].update(fp="raw", parsed=False)))
    assert out.verdict == "Inconclusive"


def test_a_clear_edit_wins_over_an_unreadable_field_d41() -> None:
    def both(c: dict[str, Any]) -> None:
        c["fields"][0]["fp"] = "f2"  # clear edit
        c["fields"][1].update(fp="d2", conf=0.3)  # blurred field
    out = run(edit(both))
    assert (out.verdict, out.severity) == ("Tampered", "Major")
    assert [c["key"] for c in out.changes] == ["fir_number"]
    assert [u["key"] for u in out.could_not_verify] == ["date_of_report"]


def test_low_confidence_that_still_matches_is_verified() -> None:
    out = run(edit(lambda c: c["fields"][1].update(conf=0.2)))
    assert out.verdict == "Equivalent"


def test_a_different_page_count_is_tampered_major() -> None:
    out = run(copy.deepcopy(ORIGINAL), pages=3)
    assert (out.verdict, out.severity) == ("Tampered", "Major") and out.changes[0]["kind"] == "page_count"


def test_a_field_found_on_one_side_only_is_not_a_clear_change() -> None:
    out = run(edit(lambda c: c["fields"].pop(1)))  # label not read on the copy
    assert out.verdict == "Inconclusive" and out.could_not_verify[0]["kind"] == "field_removed"
    out = run(edit(lambda c: c["fields"].append(field("officer_id", "o1"))))
    assert out.verdict == "Inconclusive" and out.could_not_verify[0]["kind"] == "field_added"


def test_a_missing_narrative_is_not_a_clear_change() -> None:
    out = run(edit(lambda c: c.update(entities=[])))
    assert out.verdict == "Inconclusive" and out.could_not_verify[0]["detail"] == "narrative not found"


def test_an_entity_read_as_split_numbers_is_not_a_clear_change() -> None:
    def split(c: dict[str, Any]) -> None:
        c["entities"][1:2] = [entity("number", "x1", 1), entity("number", "x2", 1)]  # amount read as two numbers
    assert run(edit(split)).verdict == "Inconclusive"
    assert run(edit(lambda c: c["entities"].append(entity("number", "x3", 2)))).verdict == "Inconclusive"


def test_an_entity_removed_on_a_low_quality_page_is_not_clear() -> None:
    gone = edit(lambda c: c["entities"].pop(1))
    assert run(gone).verdict == "Tampered"
    assert run(gone, candidate_low_pages=frozenset({2})).verdict == "Inconclusive"


def test_a_narrative_entity_change_is_major_with_its_location() -> None:
    out = run(edit(lambda c: c["entities"][1].update(fp="e3")))
    assert (out.verdict, out.severity) == ("Tampered", "Major")
    [ch] = out.changes
    assert ch["key"] == "narrative" and ch["original"][0]["page"] == 2 and ch["candidate"][0]["boxes"]


def test_only_the_differing_list_item_decides_clearness() -> None:
    def one(c: dict[str, Any]) -> None:
        c["fields"][3]["conf"] = 0.3  # unchanged item, low confidence
        c["fields"][4]["fp"] = "n3"  # changed item, read well
    out = run(edit(one))
    assert out.verdict == "Tampered" and out.changes[0]["candidate"][0]["conf"] == 0.99


def test_the_record_holds_no_values() -> None:
    c = edit(lambda c: c["fields"][0].update(fp="f2", value="142/2026", raw="142/2026"))
    out = run(c)
    assert "142/2026" not in repr(out)


def test_maps_made_with_different_keys_cannot_be_compared() -> None:
    with pytest.raises(ValueError):
        run(edit(lambda c: c.update(key_id="hk1:other")))
