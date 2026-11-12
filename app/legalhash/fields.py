"""Critical field and narrative entity extraction (Phase 7, rules and regex).

Input is a list of pages of words with boxes (OCR output from Phase 6, or any other source in
the same form). Words are grouped into printed rows; a row that starts with a known label
("FIR No.:", "Police Station:", "Date & time of occurrence:") starts a field, and the words after
the label (plus wrapped rows in the value column) are its value. The narrative is the text
between its heading and the next label. The rules cover our three templates (FIR, witness
statement, charge sheet); other layouts are the job of the field tagger in Phase 13.

Each extracted value is normalized (normalize.py) and fingerprinted (fingerprint.py). The
record keeps, for every field and entity: raw text, normalized value, page, boxes, lowest word
confidence, fingerprint and flags. Boxes are in the coordinates of the input words (original
image pixels for OCR).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np

from .fingerprint import FINGERPRINT_VERSION, fingerprint, key_id
from .normalize import RULES_VERSION, ZERO_WIDTH_RE, Normalized, homoglyphs, match_form, normalize


EXTRACTOR_VERSION = "1"

FIELD_TYPES = {
    "fir_number": "id", "police_station": "place", "district": "place", "date_of_report": "date",
    "time_of_report": "time", "date_of_incident": "date", "time_of_incident": "time", "place_of_incident": "place",
    "complainant_name": "name", "complainant_relative_name": "name", "accused_names": "name",
    "accused_relative_names": "name", "accused_ages": "number", "victim_names": "name", "witness_names": "name",
    "law_sections": "section", "property_value": "number", "vehicle_numbers": "id", "phone_numbers": "id",
    "officer_name": "name", "officer_rank": "text", "officer_id": "id", "date_of_statement": "date",
    "charge_sheet_number": "id", "charge_sheet_date": "date", "court_name": "place", "complainant_address": "place",
    "property_items": "text", "exhibit_ids": "id", "seizure_date": "date", "custody_holders": "name",
    "custody_dates": "date",
}
NO_WRAP = frozenset({"fir_number", "date_of_report", "time_of_report", "date_of_incident", "time_of_incident",
                     "incident_dt", "report_dt", "property_value", "officer_rank", "officer_id", "charge_sheet_number",
                     "charge_sheet_date", "seizure_date", "date_of_statement"})
PERSON_FIELDS = ("complainant_name", "complainant_relative_name", "accused_names", "accused_relative_names",
                 "victim_names", "witness_names", "officer_name", "custody_holders")


@dataclass(frozen=True)
class Word:
    text: str
    x0: float  # layout coordinates (rows are found in these)
    y0: float
    x1: float
    y1: float
    conf: float = 1.0
    box: tuple[float, float, float, float] | None = None  # display box; layout box when None
    angle: float = 0.0  # slope of the word's baseline in radians (from OCR quads; 0 for a text layer)

    @property
    def display(self) -> tuple[float, float, float, float]:
        return self.box or (self.x0, self.y0, self.x1, self.y1)


@dataclass
class Page:
    number: int
    words: list[Word]


@dataclass
class Row:
    page: int
    words: list[Word]
    x0: float  # start and height of the row along the page's text-line direction
    y: float

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


# ---------------------------------------------------------------------------
# Input adapters
# ---------------------------------------------------------------------------

def pages_from_ocr(result: dict[str, Any]) -> list[Page]:
    """Pages from a Phase 6 OCR record. Rows are found on the cleaned page (straight and
    flattened); boxes stay in original-image pixels for display."""
    pages = []
    for p in result["pages"]:
        to_clean = np.linalg.inv(np.array(p["preprocess"]["to_original"], dtype=float))
        words = []
        for w in p["words"]:
            q = np.hstack([np.array(w["quad"], dtype=float), np.ones((4, 1))]) @ to_clean.T
            q = q[:, :2] / q[:, 2:]
            angle = float(np.arctan2(q[1, 1] - q[0, 1], q[1, 0] - q[0, 0]))  # top edge, left to right
            words.append(Word(w["text"], float(q[:, 0].min()), float(q[:, 1].min()), float(q[:, 0].max()),
                              float(q[:, 1].max()), float(w["conf"]),
                              (float(w["x"]), float(w["y"]), float(w["x"] + w["w"]), float(w["y"] + w["h"])),
                              angle))
        pages.append(Page(int(p["page"]), words))
    return pages


def rows_of(page: Page) -> list[Row]:
    """Group words into printed rows (top to bottom), each row left to right.

    Rows follow the page's text-line direction (the median slope of long words), so on a
    slightly tilted photo a label and its value far to the right stay on one row.
    """
    if not page.words:
        return []
    heights = [w.y1 - w.y0 for w in page.words if w.y1 > w.y0]
    tol = 0.5 * float(np.median(heights)) if heights else 1.0
    slopes = [w.angle for w in page.words if (w.x1 - w.x0) > 2 * (w.y1 - w.y0)]
    theta = float(np.median(slopes)) if slopes else 0.0
    c, s = np.cos(theta), np.sin(theta)

    def along(w: Word) -> tuple[float, float]:  # (x, y) in the frame of the text lines
        cx, cy = (w.x0 + w.x1) / 2, (w.y0 + w.y1) / 2
        return cx * c + cy * s, cy * c - cx * s

    rows: list[list[Word]] = []
    centres: list[float] = []
    for w in sorted(page.words, key=lambda w: along(w)[1]):
        y = along(w)[1]
        if rows and abs(y - centres[-1]) <= tol:
            rows[-1].append(w)
            centres[-1] = float(np.mean([along(v)[1] for v in rows[-1]]))
        else:
            rows.append([w])
            centres.append(y)
    out = []
    for r, y in zip(rows, centres):
        r = sorted(r, key=lambda w: along(w)[0])
        x0 = along(r[0])[0] - (r[0].x1 - r[0].x0) / 2
        out.append(Row(page.number, r, float(x0), y))
    return out


# ---------------------------------------------------------------------------
# Text with word positions: substrings keep track of the words they came from
# ---------------------------------------------------------------------------

@dataclass
class Span:
    """Text made of words (joined by single spaces); a slice remembers its words."""

    chars: list[tuple[str, Word | None, int]] = field(default_factory=list)  # (char, word, page)

    @classmethod
    def of_rows(cls, rows: list[Row]) -> "Span":
        s = cls()
        for r in rows:
            for w in r.words:
                if s.chars:
                    s.chars.append((" ", None, r.page))
                s.chars.extend((c, w, r.page) for c in w.text)
        return s

    @property
    def text(self) -> str:
        return "".join(c for c, _, _ in self.chars)

    def sub(self, a: int, b: int) -> "Span":
        out = Span(self.chars[a:b])
        while out.chars and out.chars[0][0].isspace():
            out.chars.pop(0)
        while out.chars and out.chars[-1][0].isspace():
            out.chars.pop()
        return out

    def strip_end(self, chars: str) -> "Span":
        out = Span(list(self.chars))
        while out.chars and out.chars[-1][0] in chars:
            out.chars.pop()
        return out

    def strip_start(self, chars: str) -> "Span":
        out = Span(list(self.chars))
        while out.chars and out.chars[0][0] in chars:
            out.chars.pop(0)
        return out

    def words(self) -> list[tuple[int, Word]]:
        seen: dict[int, tuple[int, Word]] = {}
        for _, w, p in self.chars:
            if w is not None and id(w) not in seen:
                seen[id(w)] = (p, w)
        return list(seen.values())

    def split(self, pattern: str) -> list["Span"]:
        out, start = [], 0
        for m in re.finditer(pattern, self.text):
            out.append(self.sub(start, m.start()))
            start = m.end()
        out.append(self.sub(start, len(self.chars)))
        return [s for s in out if s.chars]


# ---------------------------------------------------------------------------
# Labels per template. Labels are compared with the row text with spaces removed and lower
# case, so OCR spacing ("2.Police Station") does not matter. The number before a label
# (and stray dots, ".FIR No.") is skipped, and the final colon is optional. Longer labels
# may differ by one or two characters (OCR reads "TIR No.", "Viatim(s)"); short ones must match.
# ---------------------------------------------------------------------------

def _lab(text: str) -> str:
    return re.sub(r"\s+", "", text.lower())


def _allowed_edits(label: str) -> int:
    return 0 if len(label) < 5 else 1 if len(label) < 12 else 2


def _edit_distance(a: str, b: str, limit: int) -> int:
    """Levenshtein distance, stopping early once it is above `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return prev[-1]


# (pattern, target, mode). Target is a field key, a combined target, or a context switch.
# Modes: one (single value), list (comma list), rows (numbered rows), narr (narrative), head (heading)
LABELS: dict[str, list[tuple[str, str, str]]] = {
    "FIR": [
        (_lab("District"), "district", "one"),
        (_lab("Police Station"), "police_station", "one"),
        (_lab("FIR No."), "fir_number", "one"),
        (_lab("Acts and Sections"), "law_sections", "one"),
        (_lab("Date & time of occurrence"), "incident_dt", "one"),
        (_lab("Information received at PS"), "report_dt", "one"),
        (_lab("Place of occurrence"), "place_of_incident", "one"),
        (_lab("Complainant / Informant"), "complainant", "head"),
        (_lab("Father's/Husband's name"), "complainant_relative_name", "one"),
        (_lab("Address"), "complainant_address", "one"),
        (_lab("Phone"), "phone_numbers", "list"),
        (_lab("Known suspects / accused"), "accused", "rows"),
        (_lab("Victim(s)"), "victim_names", "list"),
        (_lab("Vehicle No(s)."), "vehicle_numbers", "list"),
        (_lab("Total value of property"), "property_value", "one"),
        (_lab("Property involved"), "items", "rows"),
        (_lab("First information contents"), "narrative", "narr"),
        (_lab("Action taken"), "end", "head"),
        (_lab("Officer in charge"), "officer", "head"),
        (_lab("Name"), "name", "one"),
        (_lab("Rank"), "officer_rank", "one"),
        (_lab("ID No."), "officer_id", "one"),
    ],
    "STATEMENT": [
        (_lab("FIR No."), "fir_number", "one"),
        (_lab("Police Station"), "police_station", "one"),
        (_lab("District"), "district", "one"),
        (_lab("Date of statement"), "date_of_statement", "one"),
        (_lab("Name of witness"), "witness_names", "list"),
        (_lab("Phone"), "phone_numbers", "list"),
        (_lab("Accused named in FIR"), "accused_names", "list"),
        (_lab("Date & time of incident"), "incident_dt", "one"),
        (_lab("Place of incident"), "place_of_incident", "one"),
        (_lab("Vehicle No(s)."), "vehicle_numbers", "list"),
        (_lab("Statement recorded by"), "officer", "head"),
        (_lab("Statement"), "narrative", "narr"),
        (_lab("Name"), "name", "one"),
        (_lab("Rank"), "officer_rank", "one"),
        (_lab("ID No."), "officer_id", "one"),
    ],
    "CHARGESHEET": [
        (_lab("District"), "district", "one"),
        (_lab("Police Station"), "police_station", "one"),
        (_lab("FIR No."), "fir_number", "one"),
        (_lab("FIR date"), "date_of_report", "one"),
        (_lab("Charge sheet No."), "charge_sheet_number", "one"),
        (_lab("Charge sheet date"), "charge_sheet_date", "one"),
        (_lab("In the court of"), "court_name", "one"),
        (_lab("Acts and Sections"), "law_sections", "one"),
        (_lab("Date of occurrence"), "date_of_incident", "one"),
        (_lab("Place of occurrence"), "place_of_incident", "one"),
        (_lab("Complainant"), "complainant_name", "one"),
        (_lab("Accused charge-sheeted"), "accused", "rows"),
        (_lab("Victim(s)"), "victim_names", "list"),
        (_lab("Value of property"), "property_value", "one"),
        (_lab("Vehicle No(s)."), "vehicle_numbers", "list"),
        (_lab("Property seized"), "exhibits", "rows"),
        (_lab("Date of seizure"), "seizure_date", "one"),
        (_lab("List of witnesses"), "witnesses", "rows"),
        (_lab("Brief facts of the case"), "narrative", "narr"),
        (_lab("Chain of custody of seized property"), "custody", "rows"),
        (_lab("Investigating officer"), "officer", "head"),
        (_lab("Name"), "name", "one"),
        (_lab("Rank"), "officer_rank", "one"),
        (_lab("ID No."), "officer_id", "one"),
    ],
}
TITLES = {"FIR": r"firstinformationreport", "STATEMENT": r"statementofwitness",
          "CHARGESHEET": r"finalreport\(?chargesheet\)?|chargesheet"}
SKIP_ROW = re.compile(r"syntheticdocument|notarealrecord|^page\d+$|signatureof|signature/thumb|"
                      r"recordedatthepolicestation|recordedduringinvestigation|policereportoncompletion")
# S/o, D/o, W/o; OCR may read the o as 0 or drop it ("S/ Sunil"). Matched without case.
RELATION = r"\b[SDW]/[o0]?(?=\s|[A-Z])"
# Purpose words before a custody holder ("Deposited ... with Suresh Rao on 07/09/2025").
# The holder follows the last purpose word: "Sent to the laboratory through X on <date>".
CUSTODY_HOLDER = re.compile(r"^.*\b(?:by|with|through|to)\s+(.+?)\s+on\s+(.+)$")


def _compact(text: str) -> tuple[str, list[int]]:
    out, idx = [], []
    for i, c in enumerate(text.lower()):
        if not c.isspace():
            out.append(c)
            idx.append(i)
    return "".join(out), idx


def detect_doc_type(rows: list[Row]) -> str | None:
    for r in rows[:6]:
        comp, _ = _compact(r.text)
        for dt, pat in TITLES.items():
            if re.search(pat, comp):
                return dt
    return None


def _label_of(row: Row, doc_type: str) -> tuple[str, str, int] | None:
    """(target, mode, number of characters of the row text that the label used)."""
    comp, idx = _compact(row.text)
    start = re.match(r"[\d.,]{0,4}", comp).end()  # type: ignore[union-attr]  # "3.", "12.", ".", ""
    best: tuple[int, int, str, str, int] | None = None  # (-label length, edits, target, mode, end)
    for label, target, mode in LABELS[doc_type]:
        k = _allowed_edits(label)
        for n in range(len(label) - k, len(label) + k + 1):
            d = _edit_distance(comp[start:start + n], label, k)
            if d <= k:
                end = start + n + (1 if comp[start + n:start + n + 1] == ":" else 0)
                cand = (-len(label), d, target, mode, end)
                if best is None or cand[:2] < best[:2]:
                    best = cand
    if best is None:
        return None
    _, _, target, mode, n = best
    end = idx[n - 1] + 1 if n else 0
    # A label is only a label when it ends where a word ends, or the value is glued to it
    # after a colon or full stop (OCR dropped the space): "No.:0200/2025".
    text = row.text
    if end < len(text) and text[end] != " " and text[end - 1] not in ":.":
        return None
    return target, mode, end


@dataclass
class _Block:
    target: str
    mode: str
    context: str
    rows: list[Row]
    first: Span
    value_x: float | None


def _blocks(rows: list[Row], doc_type: str) -> list[_Block]:
    blocks: list[_Block] = []
    context = ""
    line_gap = float(np.median(np.diff([r.y for r in rows]))) if len(rows) > 2 else 20.0
    line_gap = max(line_gap, 1.0)
    # Labels are printed in the left column; rows that start further right (item rows, wrapped
    # values, a centred title) are never labels.
    left: dict[int, float] = {}
    for pg in {r.page for r in rows}:
        left[pg] = float(np.percentile([r.x0 for r in rows if r.page == pg], 5))
    cur: _Block | None = None
    for r in rows:
        comp, _ = _compact(r.text)
        if SKIP_ROW.search(comp):
            continue
        # Indented labels ("   Name:") move right with wider word spacing; values start much
        # further right (about 13 rows' height), so 4 rows' height is a safe limit.
        lab = _label_of(r, doc_type) if r.x0 <= left[r.page] + 4.0 * line_gap else None
        if lab is not None and not (cur and cur.mode == "narr" and lab[1] not in ("head",) and lab[0] not in (
                "officer", "custody", "end")):
            target, mode, end = lab
            if mode == "head":
                context = target
                cur = None
                if target in ("end", "officer"):
                    continue
            span = Span.of_rows([r])
            first = span.sub(end, len(span.chars))
            value_x = first.words()[0][1].x0 if first.chars else None
            cur = _Block(target, mode, context, [r], first, value_x)
            blocks.append(cur)
            if mode == "head":
                cur = None
            continue
        if cur is None:
            continue
        prev = cur.rows[-1]
        near = r.page != prev.page or (r.y - prev.y) <= 2.6 * line_gap
        if cur.mode == "narr":
            if r.page == prev.page and not near:
                cur = None
                continue
            cur.rows.append(r)
            continue
        # A wrapped value line sits right below the line before it. Short typed values (IDs,
        # dates, times, amounts, ranks) never wrap, so nothing is added to them.
        if cur.target in NO_WRAP or r.page != prev.page or r.y - prev.y > 1.6 * line_gap:
            cur = None
            continue
        if cur.value_x is None:
            cur.value_x = r.x0
        if r.x0 >= cur.value_x - 1.5 * line_gap:
            cur.rows.append(r)
        else:
            cur = None
    return blocks


def _value(block: _Block) -> Span:
    return _join(block.first, Span.of_rows(block.rows[1:]))


def _join(a: Span, b: Span) -> Span:
    if not a.chars:
        return b
    if not b.chars:
        return a
    return Span(a.chars + [(" ", None, a.chars[-1][2])] + b.chars)


# "2. ", "2.Naresh", or "2 Smt" (OCR drops the full stop). Not a wrapped date: "03.06.2023" has
# a digit after the full stop, and "3 June 2023" has a month name after the number.
_ITEM_NO = re.compile(r"^\d{1,2}(?:[.,](?!\d)\s*|\s+(?=[A-Z])(?!(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)))")


def _items(block: _Block) -> list[Span]:
    """Numbered rows -> one span per item. Each item starts on its own printed row ("1. ...",
    "2 ..."); a row without a number continues the item above it (a wrapped line)."""
    spans = [block.first] + [Span.of_rows([r]) for r in block.rows[1:]]
    items: list[Span] = []
    for s in spans:
        if not s.chars:
            continue
        m = _ITEM_NO.match(s.text)
        # Only the next number starts a new item; "31 years" on a wrapped line is not item 31.
        if m and int(re.match(r"\d+", s.text).group()) != len(items) + 1:  # type: ignore[union-attr]
            m = None
        if m or not items:
            items.append(s.sub(m.end(), len(s.chars)) if m else s)
        else:
            items[-1] = _join(items[-1], s)
    return [i for i in items if i.chars]


# ---------------------------------------------------------------------------
# Building the record
# ---------------------------------------------------------------------------

@dataclass
class _Out:
    key: bytes
    zero_width: set[int] = field(default_factory=set)  # ids of words that had zero-width characters
    fields: list[dict[str, Any]] = field(default_factory=list)
    entities: list[dict[str, Any]] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    word_ids: list[set[int]] = field(default_factory=list)  # ids of the words of each field entry (not stored)

    def flags_of(self, span: Span, n: Normalized) -> list[str]:
        flags = list(n.flags)
        if any(id(w) in self.zero_width for _, w in span.words()) and "zero_width_removed" not in flags:
            flags.append("zero_width_removed")
        return flags

    def add(self, key: str, span: Span) -> Normalized | None:
        if not span.text.strip():
            return None
        n = normalize(key, span.text)
        i = self.counts.get(key, 0)
        self.counts[key] = i + 1
        self.fields.append({"field": key, "index": i, "type": FIELD_TYPES[key], **_where(span), "raw": n.raw,
                            "value": n.value, "parsed": n.parsed, "flags": self.flags_of(span, n),
                            "fp": fingerprint(self.key, key, match_form(key, n.value))})
        self.word_ids.append({id(w) for _, w in span.words()})
        return n


def _strip_zero_width(pages: list[Page]) -> tuple[list[Page], set[int], list[str]]:
    """Zero-width characters are removed before any parsing (they would split labels such as
    "Age:"); the words that had them are remembered so their fields carry the warning."""
    out, marked, homo = [], set(), False
    for p in pages:
        words = []
        for w in p.words:
            text = ZERO_WIDTH_RE.sub("", w.text)
            homo = homo or bool(homoglyphs(text))
            if text != w.text:
                w = replace(w, text=text)
                marked.add(id(w))
            if text:
                words.append(w)
        out.append(Page(p.number, words))
    flags = (["zero_width_removed"] if marked else []) + (["homoglyph"] if homo else [])
    return out, marked, flags


def _where(span: Span) -> dict[str, Any]:
    ws = span.words()
    if not ws:
        return {"page": None, "boxes": [], "conf": None}
    pages = sorted({p for p, _ in ws})
    boxes = [[p, *[round(c, 1) for c in w.display]] for p, w in ws]
    return {"page": pages[0], "boxes": boxes, "conf": round(min(w.conf for _, w in ws), 4)}


def _split_dt(span: Span) -> tuple[Span, Span | None]:
    m = list(re.finditer(r"\s+at\s+", span.text))
    if not m:
        return span, None
    return span.sub(0, m[-1].start()), span.sub(m[-1].end(), len(span.chars))


def _person_row(out: _Out, item: Span) -> None:
    """ "Ajay Tiwari, S/o Yogesh Kulkarni, Age: 48 years" -> accused, relative and age.
    Split around the relation marker and "Age", so a comma lost by OCR does not matter."""
    t = item.text
    age = re.search(r",?\s*\bAge\b", t, re.IGNORECASE)
    end = age.start() if age else len(t)
    rel = re.search(RELATION, t[:end], re.IGNORECASE)
    out.add("accused_names", item.sub(0, rel.start() if rel else end).strip_end(", "))
    if rel:
        out.add("accused_relative_names", item.sub(rel.end(), end).strip_end(", "))
    if age:
        out.add("accused_ages", item.sub(age.start(), len(t)).strip_start(", "))


@dataclass
class Parsed:
    """What the parser found on the pages, before the record is built."""
    out: _Out
    narrative: Span | None
    doc_type: str | None
    found: str | None
    warnings: list[str]
    page_flags: list[str]
    pages: list[Page] = field(default_factory=list)


def extract(pages: list[Page], key: bytes, doc_type: str | None = None, tagger: Any = None,
            tagger_settings: dict[str, Any] | None = None) -> dict[str, Any]:
    """Field-map record of one document: fields, narrative entities, fingerprints. With a field
    tagger (app/legalhash/tagger.py, Phase 13), its runs fill fields the rules missed and flag
    disagreements; without one the record is exactly the rules' record."""
    p = parse(pages, key, doc_type)
    tagger_info = apply_tagger(p, tagger, **(tagger_settings or {})) if tagger is not None else None
    out, narrative, dt, found = p.out, p.narrative, p.doc_type, p.found
    name_index: list[str] = []
    if narrative is not None:
        _entities(out, narrative)
        name_index = _name_index(key, narrative.text)
    return {"extractor_version": EXTRACTOR_VERSION, "rules_version": RULES_VERSION,
            "fingerprint_version": FINGERPRINT_VERSION, "key_id": key_id(key), "doc_type": dt,
            "doc_type_source": "title" if found else ("given" if doc_type else None),
            "fields": out.fields, "entities": out.entities, "name_index": name_index, "warnings": p.warnings,
            **({"tagger": tagger_info} if tagger_info is not None else {}),
            # Page-level flags count every word, labels included: a look-alike letter anywhere on
            # the page is reported even when it is not inside a field value.
            "flags": sorted({f for e in out.fields + out.entities for f in e["flags"]} | set(p.page_flags))}


def parse(pages: list[Page], key: bytes, doc_type: str | None = None) -> Parsed:
    """Fields and the narrative block of one document (narrative entities not yet added)."""
    pages, zero_width, page_flags = _strip_zero_width(pages)
    rows = [r for p in pages for r in rows_of(p)]
    found = detect_doc_type(rows)
    dt = found or doc_type
    warnings: list[str] = []
    if found and doc_type and found != doc_type:
        warnings.append(f"title says {found}, upload says {doc_type}")
    out = _Out(key, zero_width)
    narrative: Span | None = None
    if dt is None:
        warnings.append("document type not recognised")
    else:
        for b in _blocks(rows, dt):
            v = _value(b)
            t = b.target
            if t in ("incident_dt", "report_dt"):
                d, tm = _split_dt(v)
                out.add("date_of_incident" if t == "incident_dt" else "date_of_report", d)
                if tm is not None:
                    out.add("time_of_incident" if t == "incident_dt" else "time_of_report", tm)
            elif t == "name":
                out.add("officer_name" if b.context == "officer" else "complainant_name", v)
            elif t == "complainant_relative_name":
                m = re.match(RELATION + r"\s*", v.text, re.IGNORECASE)
                out.add(t, v.sub(m.end(), len(v.chars)) if m else v)
            elif b.mode == "list":
                for part in v.split(r",\s*"):
                    out.add(t, part)
            elif t == "accused":
                for item in _items(b):
                    _person_row(out, item)
            elif t == "items":
                for item in _items(b):
                    out.add("property_items", item)
            elif t == "exhibits":
                for item in _items(b):
                    m = re.match(r"(\S+?):\s+", item.text)
                    if m:
                        out.add("exhibit_ids", item.sub(0, m.end(1)))
                        out.add("property_items", item.sub(m.end(), len(item.chars)))
                    else:
                        out.add("property_items", item)
            elif t == "witnesses":
                for item in _items(b):
                    out.add("witness_names", item)
            elif t == "custody":
                for item in _items(b):
                    m = CUSTODY_HOLDER.match(item.text)
                    if m:
                        out.add("custody_holders", item.sub(m.start(1), m.end(1)))
                        out.add("custody_dates", item.sub(m.start(2), m.end(2)))
            elif t == "narrative":
                narrative = v if narrative is None else _join(narrative, v)
            elif t in FIELD_TYPES:
                out.add(t, v)
    return Parsed(out, narrative, dt, found, warnings, page_flags, pages)


def apply_tagger(p: Parsed, tagger: Any, min_prob: float | None = None, conf_mode: str | None = None) -> dict[str, Any]:
    """Combine field tagger runs with the rules' fields (rules first; see app/legalhash/tagger.py).
    `conf_mode` "min": an added value's confidence is the lower of its OCR confidence and the
    tagger's probability; "ocr": its OCR confidence alone."""
    from .tagger import CONF_MODE, CONFLICT_CONF, LIST_FIELDS, MIN_PROB, TAGGER_VERSION, runs

    min_prob = MIN_PROB if min_prob is None else min_prob
    conf_mode = CONF_MODE if conf_mode is None else conf_mode

    out = p.out
    added: set[str] = set()
    n_added = n_conflicts = 0

    def conflict(i: int) -> None:
        nonlocal n_conflicts
        e = out.fields[i]
        if "tagger_conflict" not in e["flags"]:
            e["flags"].append("tagger_conflict")
            e["conf"] = round(min(e["conf"] if e["conf"] is not None else 1.0, CONFLICT_CONF), 4)
            n_conflicts += 1

    for page in p.pages:
        words = [w for r in rows_of(page) for w in r.words]
        tags, probs = tagger.tag([w.text for w in words])
        for run in runs(tags, probs):
            if run.prob < min_prob or run.field not in FIELD_TYPES:
                continue
            ws = words[run.start:run.end]
            span = Span.of_rows([Row(page.number, ws, 0.0, 0.0)])
            f = run.field
            value = match_form(f, normalize(f, span.text).value)
            same_field = [i for i, e in enumerate(out.fields) if e["field"] == f]
            if any(match_form(f, out.fields[i]["value"]) == value for i in same_field):
                continue
            ids = {id(w) for w in ws}
            overlap = [i for i in same_field if out.word_ids[i] & ids]
            if (f in LIST_FIELDS and overlap) or (f not in LIST_FIELDS and same_field):
                for i in (overlap if f in LIST_FIELDS else same_field):
                    conflict(i)
                continue
            if any(out.word_ids[i] & ids for i in range(len(out.fields))):
                continue  # the words already belong to another field: not a missing value
            if out.add(f, span) is None:
                continue
            e = out.fields[-1]
            e["flags"].append("tagger")
            if conf_mode == "min":
                e["conf"] = round(min(e["conf"] if e["conf"] is not None else 1.0, run.prob), 4)
            e["tagger_prob"] = round(run.prob, 4)
            added.add(f)
            n_added += 1
    for f in added:  # list items in page order, so indices follow the page
        items = sorted((e for e in out.fields if e["field"] == f),
                       key=lambda e: (e["page"] or 0, e["boxes"][0][2] if e["boxes"] else 0.0,
                                      e["boxes"][0][1] if e["boxes"] else 0.0))
        for k, e in enumerate(items):
            e["index"] = k
    return {"version": TAGGER_VERSION, "model_sha256": tagger.meta["onnx"]["fp32"]["sha256"], "added": n_added,
            "conflicts": n_conflicts, "min_prob": min_prob, "conf_mode": conf_mode}


# ---------------------------------------------------------------------------
# Narrative entities (D45): dates, times, amounts, vehicle numbers, sections, numbers, and
# names that match a person field of the same document.
# ---------------------------------------------------------------------------

_MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
ENTITY_PATTERNS: list[tuple[str, str]] = [
    ("section", r"\b(?:u/s|[Ss]ections?|[Ss]ec\.?)\s*\d[\w() ,]*?\s(?:of\s+(?:the\s+)?)?(?:BNSS|BNS|BSA|IPC|CrPC)\b"),
    ("date", r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b|\b\d{1,2}(?:st|nd|rd|th)?\s+" + _MONTH + r"\.?,?\s+\d{4}\b"),
    ("amount", r"(?:Rs\.?|INR|₹)\s?\d(?:[\d,]*\d)?(?:\.\d{2})?(?:/-)?(?:\s(?:lakh|crore)s?)?"),
    ("time", r"\b\d{1,2}[:.]\d{2}(?:\s?(?:AM|PM|am|pm|hrs))?\b"),
    ("vehicle", r"\b[A-Z]{2}[ -]?\d{1,2}[ -]?[A-Z]{1,3}[ -]?\d{1,4}\b"),
    ("number", r"\b\d[\d,]*\b"),
]
_SENTENCE_END = re.compile(r"(?<!\bRs)(?<!\bNo)(?<!\bS/o)(?<!\bD/o)(?<!\bW/o)(?<!\bDr)(?<!\bMr)(?<!\bMrs)(?<!\bSmt)"
                           r"[.!?](?=\s+[A-Z\"'(]|\s*$)")


_CAPS = re.compile(r"\b(?:[A-Z][a-z]+|[A-Z]{2,})(?:\s+(?:[A-Z][a-z]+|[A-Z]{2,}))+\b")


def _name_index(key: bytes, text: str) -> list[str]:
    """Fingerprints (as `narr:name`) of every 2- and 3-word run of capitalised words, so a
    comparison can tell whether a name is still written in the narrative (fingerprint.py)."""
    out = set()
    for m in _CAPS.finditer(text):
        ws = m.group().split()
        for n in (2, 3):
            for i in range(len(ws) - n + 1):
                out.add(fingerprint(key, "narr:name", match_form("name", normalize("name", " ".join(ws[i:i + n])).value)))
    return sorted(out)


def person_names(fields: list[dict[str, Any]]) -> set[str]:
    """Normalized names of every person named in the fields of a document."""
    return {e["value"] for e in fields if e["field"] in PERSON_FIELDS and e["parsed"]}


def entity_spans(text: str, names: set[str]) -> list[tuple[int, int, str]]:
    """(start, end, type) of every narrative entity in `text`, in text order. `names` are the
    normalized person names of the document (person_names); they are matched case-folded."""
    taken = [False] * len(text)
    found: list[tuple[int, int, str]] = []
    for etype, pat in ENTITY_PATTERNS:
        for m in re.finditer(pat, text, re.ASCII if etype != "amount" else 0):
            a, b = m.start(), m.end()
            if any(taken[a:b]):
                continue
            found.append((a, b, etype))
            for i in range(a, b):
                taken[i] = True
    # Names: every person named in the fields of this document (honorific not needed).
    low = text.casefold()
    for nm in sorted(names, key=len, reverse=True):
        for m in re.finditer(r"(?<!\w)" + re.escape(nm) + r"(?!\w)", low):
            a, b = m.start(), m.end()
            if not any(taken[a:b]):
                found.append((a, b, "name"))
                for i in range(a, b):
                    taken[i] = True
    return sorted(found)


def sentence_ends(text: str) -> list[int]:
    return [m.end() for m in _SENTENCE_END.finditer(text)]


def _entities(out: _Out, narr: Span) -> None:
    text = narr.text
    ends = sentence_ends(text)
    for a, b, etype in entity_spans(text, person_names(out.fields)):
        span = narr.sub(a, b)
        n = normalize(etype, span.text)
        out.entities.append({"type": etype, "sentence": sum(1 for e in ends if e <= a), **_where(span),
                             "raw": n.raw, "value": n.value, "parsed": n.parsed, "flags": out.flags_of(span, n),
                             "fp": fingerprint(out.key, f"narr:{etype}", match_form(etype, n.value))})
