r"""Normalization of critical field values and narrative entities (Phase 7).

Follows `docs/CRITICAL_FIELDS.md` section 3. Every value first goes through the common steps
(NFC, zero-width removal with a warning, homoglyph flagging, whitespace collapse), then the
rule for its type. A rule returns the canonical form, or None when the text does not parse.

Spacing rule (D40): inside an id, number, date or time only the standard separators of that
type are format. A value with any other space (for example "14 2/2026") does not parse, and
its fallback form `raw:<text>` keeps it different from the real value, so the edit is seen.

Homoglyphs are flagged, never fixed: a Cyrillic "а" stays in the value, so its fingerprint
differs from the Latin one, and the field carries the flag `homoglyph`.

All patterns are ASCII-only (`re.ASCII`): Python's `\d` would otherwise accept other scripts'
digits and `int()` would read them as the real digits.

Pure functions, no I/O and no third-party libraries.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date as _date

RULES_VERSION = "1"

ZERO_WIDTH = "​‌‍﻿⁠"
ZERO_WIDTH_RE = re.compile(f"[{ZERO_WIDTH}]")

MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"])}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})
MONTHS["sept"] = 9

# Honorifics removed for matching; the raw text is kept (D48).
HONORIFICS = frozenset({"shri", "smt", "sri", "shrimati", "kumari", "mr", "mrs", "ms", "dr"})

# Rank codes. The list is fixed; an unknown rank is kept as written and flagged.
RANKS = {
    "constable": "CONSTABLE",
    "head constable": "HEAD_CONSTABLE",
    "assistant sub-inspector": "ASSISTANT_SUB_INSPECTOR", "assistant sub inspector": "ASSISTANT_SUB_INSPECTOR",
    "asi": "ASSISTANT_SUB_INSPECTOR", "a.s.i.": "ASSISTANT_SUB_INSPECTOR",
    "sub-inspector": "SUB_INSPECTOR", "sub inspector": "SUB_INSPECTOR", "si": "SUB_INSPECTOR",
    "s.i.": "SUB_INSPECTOR",
    "inspector": "INSPECTOR",
}

# Acts and their codes. Only acts named in docs/CRITICAL_FIELDS.md section 3.
ACTS = {
    "bns": "BNS", "bharatiya nyaya sanhita": "BNS",
    "bnss": "BNSS", "bharatiya nagarik suraksha sanhita": "BNSS",
    "bsa": "BSA", "bharatiya sakshya adhiniyam": "BSA",
    "ipc": "IPC", "indian penal code": "IPC",
    "crpc": "CRPC", "cr.p.c.": "CRPC", "code of criminal procedure": "CRPC",
}


@dataclass(frozen=True)
class Normalized:
    """One normalized value. `value` is what gets fingerprinted."""

    value: str
    raw: str
    parsed: bool  # False: the rule did not match; value is the `raw:` fallback
    flags: tuple[str, ...] = field(default=())  # homoglyph, zero_width_removed, two_digit_year, unknown_rank


# ---------------------------------------------------------------------------
# Common steps
# ---------------------------------------------------------------------------

EDGE_PUNCTUATION = " .,;:'\"`°·"  # stray marks OCR reads at the start or end of a value


def common(text: str) -> tuple[str, list[str]]:
    """NFC, zero-width removal, homoglyph check, whitespace collapse, and stray punctuation at
    the very start or end removed ("' Anil Agarwal", "16:45°"). Returns (text, flags)."""
    flags: list[str] = []
    t = unicodedata.normalize("NFC", text)
    if ZERO_WIDTH_RE.search(t):
        t = ZERO_WIDTH_RE.sub("", t)
        flags.append("zero_width_removed")
    if homoglyphs(t):
        flags.append("homoglyph")
    return " ".join(t.split()).strip(EDGE_PUNCTUATION), flags


def homoglyphs(text: str) -> list[str]:
    """Letters and digits that are not Latin or ASCII (documents are English only, D39)."""
    out = []
    for ch in text:
        if ch.isascii():
            continue
        if ch.isdigit() or ch.isalpha():
            if ch.isalpha() and unicodedata.name(ch, "").startswith("LATIN"):
                continue
            out.append(ch)
    return out


def _fallback(text: str) -> str:
    return "raw:" + text


# ---------------------------------------------------------------------------
# Type rules. Each takes text after the common steps and returns the canonical form or None.
# ---------------------------------------------------------------------------

_DATE_NUM = re.compile(r"^(\d{1,2})([/.-])(\d{1,2})\2(\d{4}|\d{2})$", re.ASCII)
# The spaces around the month name are optional: "16 January2026" (OCR) is still one date. A
# space inside the digits is never accepted (D40).
_DATE_WORD = re.compile(r"^(\d{1,2})(?:st|nd|rd|th)? ?([A-Za-z]{3,9})\.?,? ?(\d{4})$", re.ASCII)


def date(text: str) -> tuple[str, list[str]] | None:
    """DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY, "12 March 2026", "12th Mar 2026" -> YYYY-MM-DD."""
    flags: list[str] = []
    m = _DATE_NUM.match(text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(3)), m.group(4)
        if len(y) == 2:
            flags.append("two_digit_year")
            y = "20" + y
    else:
        m = _DATE_WORD.match(text)
        if not m or m.group(2).lower() not in MONTHS:
            return None
        d, mo, y = int(m.group(1)), MONTHS[m.group(2).lower()], m.group(3)
    try:
        return _date(int(y), mo, d).isoformat(), flags
    except ValueError:
        return None


# A middle dot before AM or PM ("2:30·PM") is an OCR reading of a space.
_TIME = re.compile(r"^(\d{1,2})[:.](\d{2})(?:[ ·]?(hrs|AM|PM|am|pm|a\.m\.|p\.m\.))?$", re.ASCII)


def time(text: str) -> str | None:
    """24-hour, 12-hour with AM/PM, and "14.30 hrs" -> HH:MM (24-hour)."""
    m = _TIME.match(text)
    if not m:
        return None
    h, mi, suf = int(m.group(1)), int(m.group(2)), (m.group(3) or "").lower().replace(".", "")
    if mi > 59:
        return None
    if suf in ("am", "pm"):
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if suf == "pm" else 0)
    elif h > 23:
        return None
    return f"{h:02d}:{mi:02d}"


_INDIAN = re.compile(r"^\d{1,2}(?:,\d{2})*,\d{3}$", re.ASCII)
_INTL = re.compile(r"^\d{1,3}(?:,\d{3})+$", re.ASCII)
_AMOUNT = re.compile(r"^(?:Rs\.?|INR|₹) ?([\d,]+)(?:\.00)?(?:/-)?$|^([\d,]+)(?:\.00)?(?:/-)?$", re.IGNORECASE | re.ASCII)
_LAKH = re.compile(r"^(?:Rs\.? ?)?(\d+(?:\.\d+)?) (lakh|lakhs|crore|crores)$", re.IGNORECASE | re.ASCII)


def number(text: str) -> str | None:
    """Amounts and plain numbers -> canonical integer: "Rs 5,00,000/-" -> "500000"."""
    m = _LAKH.match(text)
    if m:
        mult = 100_000 if m.group(2).lower().startswith("lakh") else 10_000_000
        value = float(m.group(1)) * mult
        return str(int(value)) if value == int(value) else None
    m = _AMOUNT.match(text)
    if not m:
        return None
    digits = m.group(1) or m.group(2)
    if "," in digits and not (_INDIAN.match(digits) or _INTL.match(digits)):
        return None  # commas in a non-standard place are content (D40)
    return str(int(digits.replace(",", "")))


def age(text: str) -> str | None:
    m = re.match(r"^(?:Age:? ?)?(\d{1,3})(?: ?(?:years|yrs|year))?$", text, re.IGNORECASE | re.ASCII)
    return str(int(m.group(1))) if m else None


_VEHICLE = re.compile(r"^([A-Z]{2})([ -]?)(\d{1,2})\2([A-Z]{1,3})\2(\d{1,4})$", re.ASCII)


def vehicle(text: str) -> str | None:
    """ZZ 01 AB 1234, ZZ-01-AB-1234, ZZ01AB1234 -> ZZ01AB1234 (one separator style per number)."""
    m = _VEHICLE.match(text.upper())
    if not m:
        return None
    return m.group(1) + m.group(3) + m.group(4) + m.group(5)


_PHONE = re.compile(r"^(?:\+91 ?|91 ?|0)?(\d{5}) ?(\d{5})$", re.ASCII)


def phone(text: str) -> str | None:
    """+91 10879 32910, 1087932910, 01087932910 -> 1087932910."""
    m = _PHONE.match(text)
    return m.group(1) + m.group(2) if m else None


_CASE_NO = re.compile(r"^(\d+)/(\d{4})$", re.ASCII)


def case_number(text: str) -> str | None:
    """FIR and charge sheet numbers: NUMBER/YEAR, leading zeros removed. No space inside."""
    m = _CASE_NO.match(text)
    return f"{int(m.group(1))}/{m.group(2)}" if m else None


_ID = re.compile(r"^[A-Z0-9][A-Z0-9/-]*$", re.ASCII)


def plain_id(text: str) -> str | None:
    """Officer IDs and exhibit IDs: uppercase, no space inside, kept as written otherwise."""
    t = text.upper()
    return t if _ID.match(t) else None


_SEC_NUM = re.compile(r"\d{1,4}[A-Z]?(?: ?\(\w{1,4}\))*", re.ASCII)


def sections(text: str) -> list[str] | None:
    """Every act and section reference -> sorted set of ACT:NUMBER(SUB)(CLAUSE).

    Each number takes the first act named after it; numbers after the last act name take the
    last one ("BNS Sec. 331(4), 305"). A four-digit number right after an act name is its year.
    """
    low = text.lower()
    acts: list[tuple[int, int, str]] = []
    for name in sorted(ACTS, key=len, reverse=True):
        for m in re.finditer(r"(?<![a-z])" + re.escape(name) + r"(?![a-z])", low):
            if not any(a <= m.start() < b for a, b, _ in acts):
                acts.append((m.start(), m.end(), ACTS[name]))
    acts.sort()
    if not acts:
        return None
    out = set()
    for m in _SEC_NUM.finditer(text):
        if any(a <= m.start() < b for a, b, _ in acts):
            continue
        if re.fullmatch(r"\d{4}", m.group(), re.ASCII) and any(0 <= m.start() - b <= 2 for _, b, _ in acts):
            continue  # "BNS, 2023": the act's year
        after = [code for a, _, code in acts if a > m.start()]
        before = [code for a, _, code in acts if a < m.start()]
        code = after[0] if after else before[-1]
        out.add(f"{code}:{m.group().replace(' ', '')}")
    return sorted(out) if out else None


def name(text: str) -> str:
    """Case fold and drop leading honorifics: "Shri RAMESH  KUMAR" -> "ramesh kumar".
    A full stop, comma, colon or semicolon at the very end is punctuation, not part of the name."""
    tokens = text.casefold().rstrip(".,;: ").split(" ")
    while len(tokens) > 1 and tokens[0].rstrip(".") in HONORIFICS:
        tokens = tokens[1:]
    return " ".join(tokens)


def place(text: str) -> str:
    return text.casefold().rstrip(".,;: ")


def rank(text: str) -> str | None:
    return RANKS.get(text.casefold().strip(" .,;:"))


WORD_KINDS = frozenset({"name", "place", "text", "complainant_name", "complainant_relative_name", "accused_names",
                        "accused_relative_names", "victim_names", "witness_names", "officer_name", "custody_holders",
                        "police_station", "district", "place_of_incident", "court_name", "complainant_address",
                        "property_items"})


def match_form(kind: str, value: str) -> str:
    """What is fingerprinted. For names, places and item text only the letters and digits count:
    spaces between words are format (D40), and OCR often splits a word ("PRAM OD ANSARI") or
    misreads punctuation ("Ashok' Reddy", "(black); quantity"). The stored value keeps its spaces
    and punctuation for people to read. Every other type is fingerprinted as normalized, so a
    space inside an ID or a date still counts (D40). A value that did not parse keeps its
    `raw:` prefix, so it never matches a parsed one."""
    if kind not in WORD_KINDS:
        return value
    prefix = "raw:" if value.startswith("raw:") else ""
    return prefix + "".join(ch for ch in value[len(prefix):] if ch.isalnum())


# ---------------------------------------------------------------------------
# Dispatch by field key or entity type
# ---------------------------------------------------------------------------

def normalize(kind: str, raw: str) -> Normalized:
    """Normalize `raw` for a field key (fir_number, law_sections, ...) or an entity type."""
    text, flags = common(raw)
    value: str | None
    if kind in ("date", "date_of_report", "date_of_incident", "date_of_statement", "charge_sheet_date",
                "seizure_date", "custody_dates"):
        got = date(text)
        value = got[0] if got else None
        flags += got[1] if got else []
    elif kind in ("time", "time_of_report", "time_of_incident"):
        value = time(text)
    elif kind in ("amount", "number", "property_value"):
        value = number(text)
    elif kind == "accused_ages":
        value = age(text)
    elif kind in ("vehicle", "vehicle_numbers"):
        value = vehicle(text)
    elif kind in ("phone", "phone_numbers"):
        value = phone(text)
    elif kind in ("fir_number", "charge_sheet_number"):
        value = case_number(text)
    elif kind in ("officer_id", "exhibit_ids"):
        value = plain_id(text)
    elif kind in ("section", "law_sections"):
        secs = sections(text)
        value = ",".join(secs) if secs else None
    elif kind in ("name", "complainant_name", "complainant_relative_name", "accused_names",
                  "accused_relative_names", "victim_names", "witness_names", "officer_name", "custody_holders"):
        value = name(text) if text else None
    elif kind in ("place", "police_station", "district", "place_of_incident", "court_name",
                  "complainant_address", "text", "property_items"):
        value = place(text) if text else None
    elif kind == "officer_rank":
        value = rank(text)
        if value is None and text:
            flags.append("unknown_rank")
            value = text.casefold()
            return Normalized(value, raw, False, tuple(flags))
    else:
        raise ValueError(f"no normalization rule for {kind!r}")
    if value is None:
        return Normalized(_fallback(text), raw, False, tuple(flags))
    return Normalized(value, raw, True, tuple(flags))
