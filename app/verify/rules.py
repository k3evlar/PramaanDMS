"""Verdict rules v1 (Phase 8, LEGAL_HASH_SPEC.md section 9, D41).

Works on two field-map records (fields.extract output) made with the same key: the stored
original's and the candidate's. No file, image or database is needed, so the same function runs
in the worker, in the tests and in the evaluation scripts.

Order:
1. Every difference `fingerprint.compare` finds, plus a different page count.
2. A difference is a clear change only when every field or entity it involves was read with
   OCR confidence at or above `min_conf` and parsed by the normalizer (a value that does not
   parse is fingerprinted as `raw:<text>`, so a misread digit or letter also lands here).
   Also not clear (D114, each measured on val): a whole field found on one side only (its
   label was not read), a narrative found on one side only, an entity difference that changes
   the entity types or only adds or removes plain numbers (OCR splitting or joining words), and
   an entity added or removed on a low-quality page.
3. Differences that are not clear go to "could not verify". Fields whose fingerprints match are
   verified even when their confidence is low: an HMAC match cannot happen by misreading (D113).
4. Any clear change: Tampered, Major when any clear change is Major. Otherwise anything in
   "could not verify": Inconclusive. Otherwise Equivalent.

Identical (same SHA-256) and Not supported (redacted copy) are decided before these rules run.
v1 compares fields, narrative entities and the page count only; narrative wording (Phase 12)
and stamps and signatures (Phase 14) are not compared yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..legalhash.fingerprint import MULTISET_FIELDS, SET_FIELDS, Change, compare, compared_entities

VERIFY_RULES_VERSION = "1"
# Tuned on the val split (D114); every verdict record stores the value it used.
MIN_CONF = 0.80


@dataclass(frozen=True)
class Outcome:
    verdict: str  # Equivalent, Tampered or Inconclusive
    severity: str  # Major, Minor or None
    changes: list[dict[str, Any]]
    could_not_verify: list[dict[str, Any]]


def _where(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Location and reading quality of each entry; never its value."""
    return [{"page": e["page"], "boxes": e["boxes"], "conf": e["conf"], "parsed": e["parsed"],
             "flags": e.get("flags", [])} for e in entries]


def _doubtful(e: dict[str, Any], min_conf: float) -> bool:
    return e["conf"] is None or e["conf"] < min_conf or not e["parsed"]


def _involved(ch: Change, old: dict[str, Any], new: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The original's and the candidate's entries behind one change."""
    if ch.key == "narrative":
        a, b = compared_entities(old["entities"], new["entities"], frozenset(old.get("name_index", ())),
                                 frozenset(new.get("name_index", ())))
        return [a[i] for i in ch.old_index], [b[i] for i in ch.new_index]
    a = [e for e in old["fields"] if e["field"] == ch.key]
    b = [e for e in new["fields"] if e["field"] == ch.key]
    if ch.key in SET_FIELDS | MULTISET_FIELDS and ch.kind == "field_changed":
        fa, fb = {e["fp"] for e in a}, {e["fp"] for e in b}
        return [e for e in a if e["fp"] not in fb], [e for e in b if e["fp"] not in fa]  # the differing items
    return a, b


def _split_reading(ch: Change, a: list[dict[str, Any]], b: list[dict[str, Any]]) -> bool:
    """An entity difference that looks like OCR splitting or joining words (D114): the entity
    types differ on the two sides (a vehicle number read as two plain numbers, a date with
    spaces read as four), or only plain numbers appear or disappear. An edit of one value keeps
    its type, so it is still a clear change."""
    if ch.key != "narrative":
        return False
    types_a, types_b = sorted(e["type"] for e in a), sorted(e["type"] for e in b)
    if ch.kind == "entity_changed":
        return types_a != types_b
    return all(t == "number" for t in types_a + types_b)


def _clear(ch: Change, a: list[dict[str, Any]], b: list[dict[str, Any]], min_conf: float,
           low_pages_old: set[int], low_pages_new: set[int]) -> bool:
    if ch.kind == "order_changed":
        return True  # every item matched; only the printed order differs
    if any(_doubtful(e, min_conf) for e in a + b) or _split_reading(ch, a, b):
        return False
    if ch.kind in ("field_removed", "field_added"):
        # The field's label was not found on one side. Our templates print every label, so on
        # the dataset this is always a reading failure (a cropped or skewed photo); a removed
        # page is caught by the page count (D114).
        return False
    if ch.kind == "entity_removed":
        return not any(e["page"] in low_pages_new for e in a)
    if ch.kind == "entity_added":
        return not any(e["page"] in low_pages_old for e in b)
    return True


def decide(original: dict[str, Any], candidate: dict[str, Any], *, original_pages: int, candidate_pages: int,
           min_conf: float = MIN_CONF, original_low_pages: frozenset[int] = frozenset(),
           candidate_low_pages: frozenset[int] = frozenset()) -> Outcome:
    changes: list[dict[str, Any]] = []
    unsure: list[dict[str, Any]] = []
    if original_pages != candidate_pages:
        changes.append({"kind": "page_count", "key": "pages", "major": True,
                        "detail": f"{original_pages} pages in the original, {candidate_pages} in the copy",
                        "original": [], "candidate": []})
    no_narrative = bool(original["entities"]) != bool(candidate["entities"])  # narrative not found on one side
    for ch in compare(original, candidate):
        a, b = _involved(ch, original, candidate)
        if no_narrative and ch.key == "narrative":
            unsure.append({"kind": ch.kind, "key": ch.key, "major": ch.major, "detail": "narrative not found",
                           "original": _where(a), "candidate": _where(b)})
            continue
        item = {"kind": ch.kind, "key": ch.key, "major": ch.major, "detail": ch.detail,
                "original": _where(a), "candidate": _where(b)}
        if _clear(ch, a, b, min_conf, set(original_low_pages), set(candidate_low_pages)):
            changes.append(item)
        else:
            unsure.append(item)
    if changes:
        return Outcome("Tampered", "Major" if any(c["major"] for c in changes) else "Minor", changes, unsure)
    if unsure:
        return Outcome("Inconclusive", "None", [], unsure)
    return Outcome("Equivalent", "None", [], [])
