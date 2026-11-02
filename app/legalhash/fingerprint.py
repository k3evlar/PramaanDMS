"""Field and narrative-entity fingerprints, and their comparison (Phase 7, LEGAL_HASH_SPEC.md section 6).

F = HMAC-SHA-256(k_field, name || ":" || normalized_value). An HMAC with a secret key, not a
plain hash, so short values such as dates cannot be guessed from the record (threat T39).

List items are fingerprinted one by one under the field's name (not `name[i]`), so lists can be
compared as sets or multisets. Narrative entities use `narr:<type>` as the name; their sentence
position is kept next to the fingerprint, not inside it, so a sentence added or removed
elsewhere does not change every later entity (D104).

`compare` works on fingerprints alone, so a copy can be checked without the original file.
List rules follow docs/CRITICAL_FIELDS.md section 4.
"""

from __future__ import annotations

import hashlib
import hmac
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

FINGERPRINT_VERSION = "1"

# How each field is compared (docs/CRITICAL_FIELDS.md sections 1 and 4).
SET_FIELDS = frozenset({"law_sections"})  # order is format
MULTISET_FIELDS = frozenset({"accused_names", "victim_names", "witness_names", "vehicle_numbers", "phone_numbers",
                             "property_items"})  # order change is Minor
PAIRED = {"accused_relative_names": "accused_names", "accused_ages": "accused_names",
          "exhibit_ids": "property_items"}  # kept paired with their item; follow its order
# Every other list (custody holders and dates) is compared in order: a custody entry changed,
# added, removed or moved is Major.
NOT_CRITICAL = frozenset({"complainant_address"})


def key_id(key: bytes) -> str:
    """Short public id of a field key, so a record says which key made it (rotation, Phase 18)."""
    return "hk1:" + hashlib.sha256(b"pramaan-field-key-id:" + key).hexdigest()[:12]


def fingerprint(key: bytes, name: str, value: str) -> str:
    return hmac.new(key, f"{name}:{value}".encode(), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class Change:
    kind: str  # field_changed, field_added, field_removed, order_changed, entity_changed, entity_added, entity_removed
    key: str
    major: bool
    detail: str = ""
    old_index: tuple[int, ...] = ()
    new_index: tuple[int, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "key": self.key, "major": self.major, "detail": self.detail,
                "old_index": list(self.old_index), "new_index": list(self.new_index)}


def _by_field(entries: list[dict[str, Any]]) -> dict[str, list[str]]:
    """{field: [fingerprint per item, in printed order]} from field-map entries."""
    out: dict[str, list[tuple[int, str]]] = {}
    for e in entries:
        out.setdefault(e["field"], []).append((e.get("index", 0), e["fp"]))
    return {k: [fp for _, fp in sorted(v)] for k, v in out.items()}


def compare_fields(old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[Change]:
    a, b = _by_field(old), _by_field(new)
    changes: list[Change] = []
    for key in sorted(set(a) | set(b)):
        major = key not in NOT_CRITICAL
        if key not in b:
            changes.append(Change("field_removed", key, major))
            continue
        if key not in a:
            changes.append(Change("field_added", key, major))
            continue
        x, y = a[key], b[key]
        if key in SET_FIELDS:
            if set(x) != set(y):
                changes.append(Change("field_changed", key, major, "set differs"))
        elif key in MULTISET_FIELDS:
            if Counter(x) != Counter(y):
                changes.append(Change("field_changed", key, major, "items differ"))
            elif x != y:
                changes.append(Change("order_changed", key, False))  # D44: order is Minor
        elif key in PAIRED:
            # Compared item by item for leads found in both copies; a changed lead is already
            # its own change, so its pair is not reported twice.
            lead = PAIRED[key]
            ma: dict[str, Counter[str]] = {}
            mb: dict[str, Counter[str]] = {}
            for m, leads, vals in ((ma, a.get(lead, []), x), (mb, b.get(lead, []), y)):
                for ld, val in zip(leads, vals):
                    m.setdefault(ld, Counter())[val] += 1
            unpaired = len(x) != len(a.get(lead, [])) or len(y) != len(b.get(lead, []))
            if unpaired or any(ma[ld] != mb[ld] for ld in set(ma) & set(mb)):
                changes.append(Change("field_changed", key, major, f"value paired with {lead} differs"))
        elif x != y:
            changes.append(Change("field_changed", key, major))
    return changes


def compared_entities(old: list[dict[str, Any]], new: list[dict[str, Any]], old_names: frozenset[str],
                      new_names: frozenset[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The entity sequences `compare_entities` diffs; its change indices point into these lists."""
    fps_old, fps_new = {e["fp"] for e in old}, {e["fp"] for e in new}
    return ([e for e in old if not (e["type"] == "name" and e["fp"] not in fps_new and e["fp"] in new_names)],
            [e for e in new if not (e["type"] == "name" and e["fp"] not in fps_old and e["fp"] in old_names)])


def compare_entities(old: list[dict[str, Any]], new: list[dict[str, Any]],
                     old_names: frozenset[str] = frozenset(), new_names: frozenset[str] = frozenset()) -> list[Change]:
    """Narrative entities as an ordered sequence of fingerprints; any difference is Major (D45).

    Names are found by matching the person fields of the same document, so a name changed in
    the header alone would make the unchanged narrative name look removed. `*_names` are the
    fingerprints of every capitalised word sequence in each narrative: a name entity whose text
    is still in the other narrative is not a narrative change (the header change is reported
    on its own field).
    """
    old, new = compared_entities(old, new, old_names, new_names)
    x, y = [e["fp"] for e in old], [e["fp"] for e in new]
    changes: list[Change] = []
    for op, i1, i2, j1, j2 in SequenceMatcher(a=x, b=y, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        kind = {"replace": "entity_changed", "delete": "entity_removed", "insert": "entity_added"}[op]
        types = sorted({e["type"] for e in old[i1:i2] + new[j1:j2]})
        changes.append(Change(kind, "narrative", True, ",".join(types),
                              tuple(range(i1, i2)), tuple(range(j1, j2))))
    return changes


def compare(old: dict[str, Any], new: dict[str, Any]) -> list[Change]:
    """All field and entity changes between two field-map records (same key required)."""
    if old.get("key_id") != new.get("key_id"):
        raise ValueError("field maps were made with different keys; they cannot be compared")
    return compare_fields(old["fields"], new["fields"]) + compare_entities(
        old["entities"], new["entities"], frozenset(old.get("name_index", ())), frozenset(new.get("name_index", ())))
