"""Values behind a verdict's changes, for the change view (Phase 9).

The verdict record names each change by field, page and boxes but holds no values (record.py).
This joins every change, and every "could not verify" item, back to the text read in the
original's field map and in the copy's field map. Entries are matched by key, page and boxes,
which `rules._where` copies unchanged from the field maps. Only the text as read (`raw`) is
returned: what a person sees on the page.
"""

from __future__ import annotations

import json
from typing import Any

Index = dict[tuple[str, int, str], str]


def _index(fmap: dict[str, Any]) -> Index:
    out: Index = {}
    for e in fmap["fields"]:
        out.setdefault((e["field"], e["page"], json.dumps(e["boxes"])), e.get("raw", ""))
    for e in fmap["entities"]:
        out.setdefault(("narrative", e["page"], json.dumps(e["boxes"])), e.get("raw", ""))
    return out


def _texts(key: str, where: list[dict[str, Any]], index: Index) -> list[str | None]:
    """Text of each entry of one side of a change; None when no entry matches."""
    return [index.get((key, w["page"], json.dumps(w["boxes"]))) for w in where]


def change_values(record: dict[str, Any], original: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """Old and new text for each item of `record["changes"]` and `record["could_not_verify"]`, in
    the same order."""
    a, b = _index(original), _index(candidate)

    def side(items: list[dict[str, Any]]) -> list[dict[str, list[str | None]]]:
        return [{"original": _texts(i["key"], i["original"], a), "candidate": _texts(i["key"], i["candidate"], b)}
                for i in items]

    return {"changes": side(record.get("changes", [])), "could_not_verify": side(record.get("could_not_verify", []))}
