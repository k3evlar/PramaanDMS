"""Draw the forensic report and the Section 63 draft as PDFs with ReportLab (Phase 26, D198).

Both functions take plain data (dicts, strings, datetimes) and return PDF bytes. They read no database, so the
tests can draw a report from made-up facts and read the text back. Text is drawn with the built-in Helvetica and
Courier fonts. Characters those fonts cannot draw (for example Devanagari) are shown as [U+0915] and so on, never
as empty boxes (D198).

Rules for the words in a PDF are the same as for the UI (CLAUDE.md): plain short sentences, no claim of legal
effect, none of the banned words. `tests/app/test_reports.py` reads the text of a real PDF back and checks that.
"""

from __future__ import annotations

import io
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as rl_canvas
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, KeepTogether, PageBreak, PageTemplate, Paragraph,
                                Spacer, Table, TableStyle)

IST = timezone(timedelta(hours=5, minutes=30))  # India has no daylight saving time
ERROR_RATES = json.loads((Path(__file__).parent / "error_rates.json").read_text(encoding="utf-8"))
WATERMARK = "DRAFT FOR OFFICER REVIEW. NOT A CERTIFICATE."
RESTRICTED = "Restricted: contains case content"
LIMITS = "This report supports officer review. It is not a legal finding."
LOCAL_TSA_NOTE = "local test TSA, not a trusted authority"

NAVY = colors.HexColor("#1F2A44")
GREY = colors.HexColor("#555555")
LINE = colors.HexColor("#BBBBBB")
SHADE = colors.HexColor("#F1F3F6")

BASE = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=13, alignment=TA_LEFT)
SMALL = ParagraphStyle("small", parent=BASE, fontSize=8.5, leading=11.5)
H1 = ParagraphStyle("h1", parent=BASE, fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=NAVY, spaceAfter=4)
H2 = ParagraphStyle("h2", parent=BASE, fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=NAVY,
                    spaceBefore=12, spaceAfter=4)
MONO = ParagraphStyle("mono", parent=BASE, fontName="Courier", fontSize=8.2, leading=10.5)
BOLD = ParagraphStyle("bold", parent=BASE, fontName="Helvetica-Bold")
BANNER = ParagraphStyle("banner", parent=BASE, fontName="Helvetica-Bold", fontSize=10, textColor=colors.HexColor("#8A1C1C"))

VERDICT_MEANING = {
    "Identical": "The copy is the same file as the stored original, byte for byte (same SHA-256).",
    "Equivalent": ("Every critical field, narrative detail and the page count that were compared match the original. "
                   "The layout or format may differ. Small differences from printing, scanning or photographing are "
                   "not changes."),
    "Tampered": ("At least one difference was read clearly on both sides. Each one is listed below with where it is "
                 "on the page."),
    "Inconclusive": ("No clear change was found, but some parts could not be read well enough to check. They are "
                     "listed below. A sharper scan or photo of those pages may settle it."),
    "Not supported": "The copy was stored but not compared.",
}
SEVERITY_MEANING = {
    "Major": "Major: at least one change is to a critical field, a narrative detail, a negation, the page count or "
             "order, a stamp or signature, or a mark over a critical field.",
    "Minor": "Minor: the changes are to wording, punctuation, name order or a field that is not critical.",
    "None": "",
}
KIND_TEXT = {
    "field_changed": "Value differs", "field_added": "Found only on the copy", "field_removed": "Not found on the copy",
    "order_changed": "Order differs", "entity_changed": "Narrative detail differs",
    "entity_added": "Only in the copy's narrative", "entity_removed": "Missing from the copy's narrative",
    "page_count": "Page count differs", "narrative_wording_changed": "Wording differs in these sentences",
    "narrative_sentence_added": "Sentences only in the copy", "narrative_sentence_removed": "Sentences missing from the copy",
    "negation_flipped": "A negation was added or removed", "narrative_word_swapped": "A word was replaced",
    "narrative_unreadable": "Narrative not checked", "visual_removed": "Missing on the copy",
    "visual_changed": "Differs on the copy", "visual_added": "New on the copy", "visual_unreadable": "Not checked",
}
PAGE_ONLY = frozenset({"narrative_wording_changed", "narrative_sentence_added", "narrative_sentence_removed",
                       "negation_flipped", "narrative_word_swapped", "narrative_unreadable", "visual_removed",
                       "visual_changed", "visual_added", "visual_unreadable"})
OTHER_LABELS = {"narrative": "Narrative", "pages": "Pages", "stamp": "Stamp", "signature": "Signature",
                "seal": "Stamp or signature", "seals": "Stamps and signatures", "annotation": "Pen mark"}
FIELD_LABELS = {
    "fir_number": "FIR number", "police_station": "Police station", "district": "District",
    "date_of_report": "Date of report", "time_of_report": "Time of report", "date_of_incident": "Date of incident",
    "time_of_incident": "Time of incident", "place_of_incident": "Place of incident",
    "complainant_name": "Complainant", "complainant_relative_name": "Complainant's father or husband",
    "accused_names": "Accused", "accused_relative_names": "Accused's father or husband",
    "accused_ages": "Age of accused", "victim_names": "Victim", "witness_names": "Witness",
    "law_sections": "Law sections", "property_value": "Property value", "vehicle_numbers": "Vehicle number",
    "phone_numbers": "Phone number", "officer_name": "Officer name", "officer_rank": "Officer rank",
    "officer_id": "Officer ID", "date_of_statement": "Date of statement", "charge_sheet_number": "Charge sheet number",
    "charge_sheet_date": "Charge sheet date", "court_name": "Court", "complainant_address": "Complainant address",
    "property_items": "Property item", "exhibit_ids": "Exhibit ID", "seizure_date": "Date of seizure",
}


# -- small helpers --------------------------------------------------------------------------------------------

def _draw_safe(text: Any) -> str:
    """Only characters Helvetica can draw; the rest as [U+XXXX]."""
    out = []
    for ch in str(text):
        try:
            ch.encode("cp1252")
            out.append(ch if (ch >= " " or ch in "\n\t") else " ")
        except UnicodeEncodeError:
            out.append(f"[U+{ord(ch):04X}]")
    return "".join(out)


def esc(text: Any) -> str:
    return escape(_draw_safe(text))


def p(text: Any, style: ParagraphStyle = BASE) -> Paragraph:
    return Paragraph(esc(text), style)


def rich(markup: str, style: ParagraphStyle = BASE) -> Paragraph:
    """Markup the caller built from esc() pieces."""
    return Paragraph(markup, style)


def ist(dt: datetime | str | None) -> str:
    """'01 Dec 2026, 14:05:09 IST (08:35:09 UTC on 01 Dec 2026)'."""
    if dt is None:
        return "not recorded"
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    a, u = dt.astimezone(IST), dt.astimezone(timezone.utc)
    return f"{a:%d %b %Y, %H:%M:%S} IST ({u:%H:%M:%S} UTC on {u:%d %b %Y})"


def key_label(key: str) -> str:
    return OTHER_LABELS.get(key) or FIELD_LABELS.get(key) or key


def flatten(obj: Any, prefix: str = "") -> list[tuple[str, str]]:
    """A nested dict as (dotted name, value) lines."""
    out: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for k in sorted(obj):
            out += flatten(obj[k], f"{prefix}.{k}" if prefix else str(k))
    else:
        out.append((prefix, json.dumps(obj, ensure_ascii=False) if isinstance(obj, (list, tuple)) else str(obj)))
    return out


def kv_table(rows: list[tuple[str, Any]], *, mono_values: frozenset[str] = frozenset(), width: float = 175 * mm) -> Table:
    data = [[p(k, BOLD), p(v, MONO if k in mono_values else BASE)] for k, v in rows]
    t = Table(data, colWidths=[44 * mm, width - 44 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
                           ("BACKGROUND", (0, 0), (0, -1), SHADE), ("TOPPADDING", (0, 0), (-1, -1), 3),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    return t


def grid(head: list[str], rows: list[list[Any]], widths: list[float], *, small: bool = True) -> Table:
    st = SMALL if small else BASE
    data = [[p(h, ParagraphStyle("th", parent=st, fontName="Helvetica-Bold")) for h in head]]
    data += [[c if isinstance(c, Flowable) else p(c, st) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.4, LINE),
                           ("BACKGROUND", (0, 0), (-1, 0), SHADE), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 3),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 3)]))
    return t


def _canvas_factory(report_id: str, title: str, watermark: str | None) -> Any:
    class Numbered(rl_canvas.Canvas):
        """Draws the header, the footer ("Page n of N") and, when asked, the watermark on every page."""

        def __init__(self, *a: Any, **kw: Any) -> None:
            super().__init__(*a, **kw)
            self._saved: list[dict[str, Any]] = []

        def showPage(self) -> None:  # noqa: N802 - ReportLab's name
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            total = len(self._saved)
            for state in self._saved:
                self.__dict__.update(state)
                self._decorate(total)
                super().showPage()
            super().save()

        def _decorate(self, total: int) -> None:
            w, h = A4
            self.saveState()
            if watermark:
                self.setFont("Helvetica-Bold", 10)
                self.setFillColor(colors.HexColor("#8A1C1C"))
                self.drawCentredString(w / 2, h - 11 * mm, watermark)
                self.saveState()
                self.setFillColor(colors.Color(0.55, 0.11, 0.11, alpha=0.10))
                self.setFont("Helvetica-Bold", 40)
                self.translate(w / 2, h / 2)
                self.rotate(38)
                self.drawCentredString(0, 14, "DRAFT FOR OFFICER REVIEW")
                self.drawCentredString(0, -30, "NOT A CERTIFICATE")
                self.restoreState()
            else:
                self.setFont("Helvetica-Bold", 8.5)
                self.setFillColor(colors.HexColor("#8A1C1C"))
                self.drawCentredString(w / 2, h - 11 * mm, RESTRICTED)
            self.setFillColor(GREY)
            self.setFont("Helvetica", 8)
            self.setStrokeColor(LINE)
            self.line(17 * mm, 14 * mm, w - 17 * mm, 14 * mm)
            self.drawString(17 * mm, 9.5 * mm, _draw_safe(f"{title}  |  Report ID {report_id}"))
            self.drawRightString(w - 17 * mm, 9.5 * mm, f"Page {self._pageNumber} of {total}")
            self.restoreState()
    return Numbered


def _build(story: list[Any], report_id: str, title: str, watermark: str | None) -> bytes:
    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, leftMargin=17 * mm, rightMargin=17 * mm, topMargin=19 * mm,
                          bottomMargin=19 * mm, title=_draw_safe(title), author="Pramaan DMS",
                          subject=_draw_safe(f"Report ID {report_id}"), invariant=True)
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="body")
    doc.addPageTemplates([PageTemplate(id="all", frames=[frame])])
    doc.build(story, canvasmaker=_canvas_factory(report_id, title, watermark))
    return buf.getvalue()


def seal_rows(seal: dict[str, Any]) -> list[tuple[str, Any]]:
    """Seal and time-stamp facts, as the seal screen shows them."""
    if not seal.get("sealed"):
        return [("Seal", "This version is not sealed (it was stored before sealing existed).")]
    sc = seal.get("signature_check") or {}
    rows: list[tuple[str, Any]] = [
        ("Seal key", f"{seal['key']['name']}, version {seal['key']['version']} ({seal['algorithm']})"),
        ("Seal signature check", "Good. The signature matches the signed record and the stored version." if sc.get("ok")
         else "Not good: " + ("; ".join(sc.get("reasons", [])) or "not checked")),
        ("Signed record SHA-256", seal["record_sha256"]), ("Sealed at", ist(seal.get("sealed_at")))]
    ts = seal.get("timestamp") or {}
    if ts.get("status") == "stamped":
        chk = ts.get("check") or {}
        rows += [("Time-stamp time", ist(ts.get("gen_time"))), ("Time-stamp TSA", ts.get("tsa", "")),
                 ("Time-stamp check", "Good." if chk.get("ok") else "Not good: " + ("; ".join(chk.get("reasons", [])) or "not checked"))]
        if LOCAL_TSA_NOTE in str(ts.get("tsa", "")).lower() or "local test" in str(ts.get("tsa", "")).lower():
            rows.append(("TSA note", "This is a " + LOCAL_TSA_NOTE + "."))
    else:
        rows.append(("Time-stamp", f"Pending (TSA: {ts.get('tsa', 'not set')}). No time-stamp has been stored yet."))
    return rows


# -- forensic report ------------------------------------------------------------------------------------------

def _where(item: dict[str, Any]) -> tuple[str, str]:
    """Page and box text of one change or could-not-verify item: both sides, as 'p1 [x0,y0,x1,y1]'."""
    pages: list[str] = []
    boxes: list[str] = []
    for side, label in (("original", "orig."), ("candidate", "copy")):
        for w in item.get(side, []):
            if w.get("page") is not None and f"{label} {w['page']}" not in pages:
                pages.append(f"{label} {w['page']}")
            for b in w.get("boxes", []):
                coords = ",".join(str(round(x)) for x in b[1:5]) if len(b) >= 5 else ""
                boxes.append(f"{label} p{b[0]} [{coords}]")
    return ", ".join(pages) or "-", "; ".join(boxes[:4]) + ("; ..." if len(boxes) > 4 else "") if boxes else "-"


def _values(texts: list[str | None] | None) -> str:
    if not texts:
        return "-"
    return " | ".join(t if t is not None else "(not matched)" for t in texts)


def _why_unsure(item: dict[str, Any], min_conf: float) -> str:
    all_w = [*item.get("original", []), *item.get("candidate", [])]
    low = [w for w in all_w if w.get("conf") is None or w["conf"] < min_conf]
    if item.get("detail") == "narrative not found":
        return "The narrative was not found on one side."
    if item["kind"] in ("narrative_unreadable", "visual_unreadable"):
        return f"{item.get('detail') or 'Not checked'}."
    if low:
        worst = min((w.get("conf") or 0) for w in low)
        return f"Read with low confidence ({round(worst * 100)}%, needs {round(min_conf * 100)}%)."
    if any(not w.get("parsed", True) for w in all_w):
        return "The text read is not in a known format, so it may be a misread."
    if item["kind"] in ("field_added", "field_removed"):
        return "The field label was found on one side only, often a cropped or skewed photo."
    if item.get("key") == "narrative":
        return "The reader may have split or joined words, or the page is low quality."
    return "Not read clearly enough to call it a change."


def _rate(r: dict[str, Any]) -> str:
    base = f"{r['rate']:.3f}"
    return f"{base} ({r['count']} of {r['of']})" if r.get("count") is not None else base


def render_forensic(f: dict[str, Any]) -> bytes:
    """`f` holds: report_id, generated_at, generated_by, code_commit, app_version, case_number, case_title, doc
    (id, type, title, version_no, original_name, page_count, sha256), verification (id, created_at, created_by,
    candidate_sha256, page_count, declared_redacted, verdict, severity, record, values), seal (the seal screen's
    JSON), custody (list of events), custody_truncated."""
    d, v = f["doc"], f["verification"]
    rec, vals = v["record"], v.get("values") or {}
    story: list[Any] = [p("Forensic verification report", H1), p(RESTRICTED, BANNER), Spacer(1, 4)]
    story.append(kv_table([("Report ID", f["report_id"]), ("Made on", ist(f["generated_at"])),
                           ("Made by", f["generated_by"]),
                           ("Tool", f"Pramaan DMS {f['app_version']}, build {f['code_commit']}")],
                          mono_values=frozenset({"Report ID"})))
    story += [p("Document", H2), kv_table([("Case number", f["case_number"]), ("Case title", f["case_title"]),
                                           ("Document type", d["type"]), ("Document title", d["title"]),
                                           ("Version", d["version_no"]), ("Original file name", d["original_name"]),
                                           ("Pages in the original", d["page_count"]), ("Document ID", d["id"]),
                                           ("Verification ID", v["id"])],
                                          mono_values=frozenset({"Document ID", "Verification ID"}))]
    sev = "" if v["severity"] == "None" else f" ({v['severity']})"
    story += [p("Result", H2), p(f"{v['verdict']}{sev}", ParagraphStyle("verdict", parent=H1, fontSize=16)),
              p(VERDICT_MEANING.get(v["verdict"], ""))]
    if SEVERITY_MEANING.get(v["severity"]):
        story.append(p(SEVERITY_MEANING[v["severity"]], SMALL))
    story.append(p(f"The copy was sent by {v['created_by']} on {ist(v['created_at'])}. It has {v['page_count']} "
                   f"page(s)." + (" It was declared redacted." if v["declared_redacted"] else ""), SMALL))
    if rec.get("rule"):
        story.append(p(f"Rule used: {rec['rule']}.", SMALL))

    changes = rec.get("changes", [])
    story.append(p("Changes found", H2))
    if not changes:
        story.append(p("No change was found."))
    else:
        texts = vals.get("changes") or []
        rows = []
        for i, c in enumerate(changes):
            page, box = _where(c)
            t = texts[i] if i < len(texts) else None
            what = f"{key_label(c['key'])}: {c['detail'] if c['kind'] == 'page_count' else KIND_TEXT.get(c['kind'], c['kind'])}"
            if c["kind"] in PAGE_ONLY:
                old = new = "See the boxes on the pages."
            elif c["kind"] == "page_count":
                old = new = "-"
            elif t is None:
                old = new = "(text not available)"
            else:
                old, new = _values(t.get("original")), _values(t.get("candidate"))
            rows.append([str(i + 1), what, "Major" if c.get("major") else "Minor", page, box, old, new])
        story.append(grid(["#", "What", "Level", "Page", "Box", "Original reads", "Copy reads"], rows,
                          [7 * mm, 33 * mm, 12 * mm, 15 * mm, 31 * mm, 38.5 * mm, 38.5 * mm]))
    story.append(p("Could not verify", H2))
    unsure = rec.get("could_not_verify", [])
    if not unsure:
        story.append(p("Nothing was left unchecked."))
    else:
        min_conf = (rec.get("thresholds") or {}).get("min_conf", 0.8)
        texts = vals.get("could_not_verify") or []
        rows = []
        for i, c in enumerate(unsure):
            page, box = _where(c)
            t = texts[i] if i < len(texts) else None
            old = _values(t.get("original")) if t and c["kind"] not in PAGE_ONLY else "-"
            new = _values(t.get("candidate")) if t and c["kind"] not in PAGE_ONLY else "-"
            rows.append([str(i + 1), f"{key_label(c['key'])}: {KIND_TEXT.get(c['kind'], c['kind'])}",
                         _why_unsure(c, min_conf), page, old, new])
        story.append(grid(["#", "What", "Why", "Page", "Original reads", "Copy reads"], rows,
                          [7 * mm, 36 * mm, 50 * mm, 15 * mm, 33.5 * mm, 33.5 * mm]))
    if rec.get("warnings"):
        story.append(p("Warnings (these do not change the result)", H2))
        for w in rec["warnings"]:
            story.append(p(f"{key_label(w['key'])}: {KIND_TEXT.get(w['kind'], w['kind'])} (page "
                           f"{(w.get('original') or w.get('candidate') or [{}])[0].get('page', '?')})", SMALL))

    story += [p("Files compared", H2),
              kv_table([("SHA-256 of the original", d["sha256"]), ("SHA-256 of the copy", v["candidate_sha256"])],
                       mono_values=frozenset({"SHA-256 of the original", "SHA-256 of the copy"})),
              p("For a copy of several page images, the copy's SHA-256 is the SHA-256 of the images' SHA-256 values "
                "in page order.", SMALL)]
    story += [p("Seal and time-stamp of the original", H2),
              kv_table(seal_rows(f["seal"]), mono_values=frozenset({"Signed record SHA-256"}))]

    story.append(p("Custody history of this document", H2))
    if not f["custody"]:
        story.append(p("No custody events are recorded for this document."))
    else:
        rows = [[str(e["id"]), ist(e["occurred_at"]), e["label"], f"{e['actor_id']} ({e['actor_role']})",
                 str(e["log_index"]) if e["log_index"] is not None else "not yet in the log"] for e in f["custody"]]
        story.append(grid(["Event", "Time", "What happened", "Who", "Log index"], rows,
                          [14 * mm, 52 * mm, 50 * mm, 38 * mm, 21 * mm]))
        story.append(p("The log index is the place of the event in the transparency log. Events up to the moment this "
                       "report was made are listed."
                       + (" The list stops at the first 500 events." if f.get("custody_truncated") else ""), SMALL))

    bd = f.get("backdating")
    if bd is not None:
        story.append(p("Date checks", H2))
        if bd.get("status") != "checked":
            story.append(p("The fields of this version were not extracted, so no date check was made."))
        else:
            if bd["flags"]:
                story.append(grid(["Rule", "Severity", "What was found"],
                                  [[x["rule"], x["severity"], x["message"]] for x in bd["flags"]], [16 * mm, 20 * mm, 139 * mm]))
            else:
                story.append(p("No date problems found."))
            if bd["not_checked"]:
                story.append(p("Could not check: " + "; ".join(f"{x['rule']} ({x['reason']})" for x in bd["not_checked"]), SMALL))
        story.append(p("These checks are advice for the officer. They do not change the verdict.", SMALL))

    story.append(p("Tool and model versions, and thresholds", H2))
    ver = flatten(rec.get("versions", {}))
    thr = flatten(rec.get("thresholds", {}), "thresholds")
    rows = [[k, v_] for k, v_ in ver + thr]
    story.append(grid(["Name", "Value"], rows or [["-", "-"]], [70 * mm, 105 * mm]))

    er = ERROR_RATES
    story.append(KeepTogether([p("Known error rates", H2), p(er["statement"]), p(f"Source: {er['source']}. Sample: "
                                                                                f"{er['sample']}. {er['replaced_by']}", SMALL),
                               grid(["Measure", "Rate (count)"],
                                    [["Tampered copies caught", _rate(er["overall"]["tampered_caught"])],
                                     ["Major changes caught", _rate(er["overall"]["major_caught"])],
                                     ["Minor changes caught", _rate(er["overall"]["minor_caught"])],
                                     ["False alarm on equivalent copies", _rate(er["overall"]["false_alarm_on_equivalent"])],
                                     ["Inconclusive on equivalent copies", _rate(er["overall"]["inconclusive_on_equivalent"])]],
                                    [90 * mm, 85 * mm]),
                               Spacer(1, 4),
                               grid(["Capture", "Tampered caught", "False alarm", "Inconclusive"],
                                    [[cap, _rate(m["tampered_caught"]), _rate(m["false_alarm_on_equivalent"]),
                                      _rate(m["inconclusive_on_equivalent"])] for cap, m in er["per_capture"].items()],
                                    [30 * mm, 55 * mm, 45 * mm, 45 * mm])]))
    story += [p("What this report is, and its limits", H2), p(LIMITS),
              p("It is made from the stored records of this system. It does not say who changed a document or why. "
                "A change that the reader could not see, or text it could not read, is not in the list. Text in "
                "scripts that this PDF font cannot draw is shown as [U+XXXX] code points.", SMALL),
              p(f"Check this report: the server compares this PDF with its signed manifest at GET /reports/"
                f"{f['report_id']}/verify. The signature can also be checked offline with tools/verify_report.py.",
                SMALL)]
    return _build(story, f["report_id"], "Forensic verification report", None)


# -- Section 63 draft -----------------------------------------------------------------------------------------

BLANK = "_" * 44


def _blank_rows(labels: list[str]) -> Table:
    data = [[p(lab, BOLD), p(BLANK)] for lab in labels]
    t = Table(data, colWidths=[48 * mm, 127 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("TOPPADDING", (0, 0), (-1, -1), 9)]))
    return t


def render_section63(f: dict[str, Any]) -> bytes:
    """`f` holds: report_id, generated_at, generated_by, code_commit, app_version, case_number, doc (id, type,
    title), version (id, no, original_name, media_type, size_bytes, page_count, sha256, uploaded_at, uploaded_by),
    seal (the seal screen's JSON). Only facts the system holds are filled in. Every declaration, name, designation,
    signature and place is a blank line (D203)."""
    d, v = f["doc"], f["version"]
    now = f["generated_at"]
    story: list[Any] = [
        p("Section 63 draft", H1),
        p("Draft for officer review. Not a certificate. Under the Bharatiya Sakshya Adhiniyam, 2023, section 63 "
          "(admissibility of electronic records). Form: [See section 63(4)(c)].", BASE),
        Spacer(1, 4),
        p("This draft holds only facts that this system stores. Every declaration, name, designation, signature and "
          "place is left blank for the officer and the expert to complete. Check the facts against the record before "
          "use. The official form is the Schedule to the Adhiniyam.", SMALL),
        p("Facts held by the system", H2),
        kv_table([("Case number", f["case_number"]), ("Document", f"{d['type']}: {d['title']}"),
                  ("Version", v["no"]), ("File name", v["original_name"]), ("Media type", v["media_type"]),
                  ("Size in bytes", v["size_bytes"]), ("Pages", v["page_count"]),
                  ("Uploaded", f"{ist(v['uploaded_at'])} by {v['uploaded_by']}"),
                  ("Document ID", d["id"]), ("Version ID", v["id"])],
                 mono_values=frozenset({"Document ID", "Version ID"})),
        p("HASH value", H2),
        kv_table([("HASH value (SHA-256)", v["sha256"]),
                  ("Algorithm", "SHA1: [ ]   SHA256: [X]   MD5: [ ]   Other: [ ]")],
                 mono_values=frozenset({"HASH value (SHA-256)"})),
        p("(Hash report to be enclosed with the certificate.) The hash report is the last page of this draft.", SMALL),
        p("Date and time", H2),
        kv_table([("Date", f"{now.astimezone(IST):%d %B %Y} (the day this draft was made)"),
                  ("Time (IST)", f"{now.astimezone(IST):%H:%M:%S} (the time this draft was made)")]),
        p("Change the date and time if the form is signed on a later day.", SMALL),
        p("Part A", H2), p("To be completed by the party.", SMALL),
        _blank_rows(["Declaration", "", "", "Name", "Designation", "Signature", "Place", "Date", "Time (IST)"]),
        p("Part B", H2), p("To be completed by the expert.", SMALL),
        _blank_rows(["Declaration", "", "", "Name", "Designation", "Signature", "Place", "Date", "Time (IST)"]),
        PageBreak(),
        p("Hash report", H1),
        p("Facts from the stored records of this system, for the draft above.", SMALL),
        kv_table([("Report ID", f["report_id"]), ("Made on", ist(now)), ("Made by", f["generated_by"]),
                  ("Tool", f"Pramaan DMS {f['app_version']}, build {f['code_commit']}"),
                  ("Case number", f["case_number"]), ("Document ID", d["id"]), ("Version ID", v["id"]),
                  ("Version", v["no"]), ("File name", v["original_name"]), ("Media type", v["media_type"]),
                  ("Size in bytes", v["size_bytes"]), ("Pages", v["page_count"]),
                  ("Uploaded", f"{ist(v['uploaded_at'])} by {v['uploaded_by']}"),
                  ("Algorithm", "SHA-256"), ("HASH value", v["sha256"])],
                 mono_values=frozenset({"Report ID", "Document ID", "Version ID", "HASH value"})),
        p("Seal and time-stamp", H2), kv_table(seal_rows(f["seal"]), mono_values=frozenset({"Signed record SHA-256"})),
        Spacer(1, 6),
        p("The seal is a signature made by the system when the file was stored. The time-stamp, when present, was made "
          "by the time-stamp authority named above. They support the checking of the record. They do not complete "
          "the form.", SMALL),
        p(WATERMARK, BANNER),
    ]
    return _build(story, f["report_id"], "Section 63 draft", WATERMARK)
