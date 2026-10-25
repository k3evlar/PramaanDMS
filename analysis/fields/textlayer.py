"""Clean-text input for the Phase 7 measurement: a digital PDF's text layer as `fields.Page` words.

Measurement only. The app always reads pages through OCR (Phase 6), because a PDF text layer
can say something different from what the page shows. Here the text layer stands in for a
perfect reader, so normalization and extraction can be tested without OCR errors.

Coordinates are PDF points from the top-left corner of the page.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.legalhash.fields import Page, Word  # noqa: E402


def pdf_pages(path: Path) -> list[Page]:
    doc = pdfium.PdfDocument(str(path))
    pages = []
    try:
        for i in range(len(doc)):
            pg = doc[i]
            h = pg.get_height()
            tp = pg.get_textpage()
            words: list[Word] = []
            cur, boxes = "", []

            def flush() -> None:
                nonlocal cur, boxes
                if cur:
                    x0 = min(b[0] for b in boxes)
                    x1 = max(b[2] for b in boxes)
                    y0 = h - max(b[3] for b in boxes)
                    y1 = h - min(b[1] for b in boxes)
                    words.append(Word(cur, x0, y0, x1, y1))
                cur, boxes = "", []

            prev = None

            for k in range(tp.count_chars()):
                ch = tp.get_text_range(k, 1)
                if not ch or ch.isspace():
                    flush()
                    prev = None
                    continue
                box = tp.get_charbox(k)
                size = pdfium_c.FPDFText_GetFontSize(tp.raw, k)
                # A wide gap with no space character (label column -> value column) ends a word.
                if prev is not None and box[0] - prev[2] > 1.2 * size:
                    flush()
                cur += ch
                boxes.append(box)
                prev = box
            flush()
            pages.append(Page(i + 1, words))
    finally:
        doc.close()
    return pages
