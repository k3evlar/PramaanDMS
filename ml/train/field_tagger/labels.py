"""Word labels for the field tagger (Phase 13).

For a copy read by OCR, every OCR word gets a BIO tag: B-<field> or I-<field> when it belongs to
the printed value of a critical field, O otherwise (labels, narrative, headings). The printed
values come from the version's digital PDF text layer read by the Phase 7 rules, which are exact
on clean text (docs/FIELD_EXTRACTION.md section 3: extraction 1.0 on every split). Each printed
value is then placed on the OCR words by fuzzy matching: the run of words whose letters and
digits are most like the value's, at least MIN_RATIO alike, longest values first, without
overlap. When the same text is printed twice (a report date equal to the incident date), the
run nearer the value's height on the clean page wins (a small penalty per page height of
distance). A value with no good match is left out and counted, never guessed.
"""

from __future__ import annotations

import difflib
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.legalhash.fields import Page, extract, pages_from_ocr, rows_of

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "analysis" / "fields"))
from textlayer import pdf_pages  # noqa: E402

KEY = b"phase13-labelling-key-not-a-secret!!"
MIN_RATIO = 0.75
Y_WEIGHT = 0.5  # score penalty per page height between the value on the clean page and the OCR run


def key_text(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", s.casefold())


@dataclass
class Labelled:
    words: list[str]
    tags: list[str]
    matched: int
    unmatched: list[tuple[str, str]]


def printed_values(digital_pdf: Path, doc_type: str, page: int) -> list[tuple[str, str, float]]:
    """(field, printed text, height on the page from 0 to 1) of every field value on one page of
    a clean digital PDF."""
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(digital_pdf))
    try:
        height = doc[page - 1].get_height()
    finally:
        doc.close()
    rec = extract(pdf_pages(digital_pdf), KEY, doc_type)
    return [(f["field"], f["raw"], f["boxes"][0][2] / height) for f in rec["fields"]
            if f["page"] == page and f["raw"].strip() and f["boxes"]]


def page_words(result: dict[str, Any]) -> tuple[list[str], list[float]]:
    """OCR words of one page in the reading order the rules use (rows top to bottom), and each
    word's height on the cleaned page from 0 to 1."""
    page: Page = pages_from_ocr({"pages": [result]})[0]
    h = float(result["preprocess"]["clean_size"][1]) or 1.0
    words = [w for r in rows_of(page) for w in r.words]
    return [w.text for w in words], [w.y0 / h for w in words]


def label(words: list[str], values: list[tuple[str, str, float]], heights: list[float] | None = None,
          min_ratio: float = MIN_RATIO) -> Labelled:
    keys = [key_text(w) for w in words]
    taken = [False] * len(words)
    tags = ["O"] * len(words)
    matched, unmatched = 0, []
    for field, raw, y in sorted(values, key=lambda fv: -len(key_text(fv[1]))):
        target = key_text(raw)
        if not target:
            continue
        n = max(1, len(raw.split()))
        best = (-1.0, 0.0, -1, -1)  # (score, ratio, start, length)
        first = target[:2]
        for length in range(max(1, n - 1), n + 3):
            for i in range(0, len(words) - length + 1):
                if any(taken[i:i + length]):
                    continue
                cand = "".join(keys[i:i + length])
                if not cand or (first and first not in cand[: max(4, len(first) + 2)] and len(cand) > 3
                                and difflib.SequenceMatcher(None, cand[:4], target[:4]).ratio() < 0.5):
                    continue
                r = difflib.SequenceMatcher(None, cand, target, autojunk=False).ratio()
                score = r - (Y_WEIGHT * abs(heights[i] - y) if heights else 0.0)
                if r >= min_ratio and score > best[0]:
                    best = (score, r, i, length)
        _, r, i, length = best
        if r < min_ratio:
            unmatched.append((field, raw))
            continue
        for j in range(i, i + length):
            taken[j] = True
            tags[j] = ("B-" if j == i else "I-") + field
        matched += 1
    return Labelled(words, tags, matched, unmatched)
