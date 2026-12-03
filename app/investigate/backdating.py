"""Backdating checks (Phase 25): flags for documents whose dates do not make sense. Advice for the officer only.

The rules run on the field map of a stored document version (the latest one) and use only extracted values. A value that
is missing, not parsed or read with low confidence gives no flag: the rule is listed as "could not check". A flag never
changes a verdict and never reaches the public page. The result is computed on every read (no table).

Rules (each one small function):
- L1 law anachronism: the document's own date is before the new laws started (1 July 2024, `law_dates.json`) and a cited
  section is BNS, BNSS or BSA. Citing only BNS 106(2) is not flagged, because its start date was kept apart by the
  Gazette notification.
- L2 (low): dated on or after 1 July 2024 but cites only IPC or CrPC sections (older matters can still use the old law).
  The Indian Evidence Act is not parsed by normalize.py, so L2 does not look at it.
- T1 date of incident after date of report. T2 statement dated before the FIR's date of report. T3 charge sheet dated
  before the FIR's date of report. T4 date of seizure after the charge sheet date. T2 and T3 need a FIR with a date of
  report in the same case (the earliest one is used).
- S1 time-stamp evidence: the document's own date is after the seal time (the RFC 3161 time when stamped, else the seal
  time), or, as a low flag, more than `PRAMAAN_BACKDATING_MAX_DAYS` before it. Days are counted in India time.

Reading flags is a custody event (`backdating.viewed`).
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import READ_ROLES, Actor
from ..cases.service import require_member
from ..custody.events import record
from ..errors import ApiError
from ..evidence.models import Document, DocumentVersion
from ..legalhash.models import FieldMap
from ..seal.models import STAMPED, Seal, SealTimestamp

RULES_VERSION = "1"
MIN_CONF = 0.80  # below this an extracted value is not used (the same bar as the field tagger, D114)
LAW_DATES = json.loads((Path(__file__).with_name("law_dates.json")).read_text(encoding="utf-8"))
NEW_LAWS_START = date.fromisoformat(LAW_DATES["new_laws_start"])
NEW_ACTS = frozenset(LAW_DATES["new_acts"])
OLD_ACTS = frozenset({"IPC", "CRPC"})
EXCEPTION = LAW_DATES["exception"]  # "BNS:106(2)"
OWN_DATE_FIELD = {"FIR": "date_of_report", "STATEMENT": "date_of_statement", "CHARGESHEET": "charge_sheet_date"}
DATE_FIELDS = ("date_of_report", "date_of_incident", "date_of_statement", "charge_sheet_date", "seizure_date")
IST = timezone(timedelta(hours=5, minutes=30))
LOCAL_TSA = "local test TSA"
ADVICE = "These checks are advice for the officer. They do not change a verdict."


@dataclass
class Facts:
    """What the rules read. Dates are lists of ISO dates from fields that were parsed and read with enough confidence."""
    doc_type: str
    dates: dict[str, list[date]] = field(default_factory=dict)
    sections: list[str] = field(default_factory=list)
    sections_present: bool = False  # a law_sections field exists but could not be used
    fir_date: date | None = None  # earliest date of report of a FIR in the same case
    sealed_at: datetime | None = None
    seal_kind: str = ""  # "time-stamp", "local test TSA time-stamp" or "seal"
    max_days: int = 365

    def one(self, name: str) -> date | None:
        v = self.dates.get(name)
        return min(v) if v else None

    def own(self) -> tuple[str, date] | None:
        name = OWN_DATE_FIELD.get(self.doc_type)
        if name and self.one(name):
            return name, self.one(name)  # type: ignore[return-value]
        every = [(n, d) for n in DATE_FIELDS for d in self.dates.get(n, [])]
        return min(every, key=lambda x: x[1]) if every else None


def flag(code: str, severity: str, message: str, fields: list[str]) -> dict[str, Any]:
    return {"rule": code, "severity": severity, "message": message, "fields": fields}


def skip(code: str, reason: str) -> dict[str, Any]:
    return {"rule": code, "reason": reason}


def _fmt(d: date) -> str:
    return d.strftime("%d %B %Y").lstrip("0")


def _act(sec: str) -> str:
    return sec.split(":", 1)[0]


def rule_l1(f: Facts) -> dict[str, Any] | None:
    own = f.own()
    if own is None or not f.sections:
        return skip("L1", "No usable document date or no usable law sections.")
    name, d = own
    new = [s for s in f.sections if _act(s) in NEW_ACTS and s != EXCEPTION]
    if d < NEW_LAWS_START and new:
        return flag("L1", "high", f"The document is dated {_fmt(d)} ({name}) but cites {', '.join(new)}, and these laws started on "
                    f"{_fmt(NEW_LAWS_START)}. A section of BNS 106(2) alone would not be flagged here.", [name, "law_sections"])
    return None


def rule_l2(f: Facts) -> dict[str, Any] | None:
    own = f.own()
    if own is None or not f.sections:
        return skip("L2", "No usable document date or no usable law sections.")
    name, d = own
    if d >= NEW_LAWS_START and all(_act(s) in OLD_ACTS for s in f.sections):
        return flag("L2", "low", f"Check: the document is dated {_fmt(d)} ({name}), after the new laws started on "
                    f"{_fmt(NEW_LAWS_START)}, but it cites only old law ({', '.join(f.sections)}). Older matters can still use old law.",
                    [name, "law_sections"])
    return None


def rule_t1(f: Facts) -> dict[str, Any] | None:
    inc, rep = f.one("date_of_incident"), f.one("date_of_report")
    if inc is None or rep is None:
        return skip("T1", "Needs a usable date of incident and a usable date of report.")
    if inc > rep:
        return flag("T1", "high", f"The date of incident ({_fmt(inc)}) is after the date of report ({_fmt(rep)}).",
                    ["date_of_incident", "date_of_report"])
    return None


def rule_t2(f: Facts) -> dict[str, Any] | None:
    st = f.one("date_of_statement")
    if st is None or f.fir_date is None:
        return skip("T2", "Needs a usable date of statement and a FIR with a date of report in this case.")
    if st < f.fir_date:
        return flag("T2", "high", f"The statement is dated {_fmt(st)}, before the FIR's date of report ({_fmt(f.fir_date)}).",
                    ["date_of_statement", "date_of_report"])
    return None


def rule_t3(f: Facts) -> dict[str, Any] | None:
    cs = f.one("charge_sheet_date")
    if cs is None or f.fir_date is None:
        return skip("T3", "Needs a usable charge sheet date and a FIR with a date of report in this case.")
    if cs < f.fir_date:
        return flag("T3", "high", f"The charge sheet is dated {_fmt(cs)}, before the FIR's date of report ({_fmt(f.fir_date)}).",
                    ["charge_sheet_date", "date_of_report"])
    return None


def rule_t4(f: Facts) -> dict[str, Any] | None:
    sz, cs = f.one("seizure_date"), f.one("charge_sheet_date")
    if sz is None or cs is None:
        return skip("T4", "Needs a usable date of seizure and a usable charge sheet date.")
    if sz > cs:
        return flag("T4", "high", f"The date of seizure ({_fmt(sz)}) is after the charge sheet date ({_fmt(cs)}).",
                    ["seizure_date", "charge_sheet_date"])
    return None


def rule_s1(f: Facts) -> list[dict[str, Any]]:
    own = f.own()
    if own is None or f.sealed_at is None:
        return [skip("S1", "Needs a usable document date and a sealed version.")]
    name, d = own
    sealed_day = (f.sealed_at if f.sealed_at.tzinfo else f.sealed_at.replace(tzinfo=timezone.utc)).astimezone(IST).date()
    when = f"{_fmt(sealed_day)} ({f.seal_kind})"
    if d > sealed_day:
        return [flag("S1", "high", f"The document says it was made on {_fmt(d)} ({name}), after it was sealed on {when}.", [name])]
    if (sealed_day - d).days > f.max_days:
        return [flag("S1", "low", f"The document is dated {_fmt(d)} ({name}), {(sealed_day - d).days} days before it was sealed on "
                     f"{when}. Dated long before it was received.", [name])]
    return []


def run_rules(f: Facts) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(flags, could-not-check list). Rules that do not apply to this document type are left out of both."""
    out: list[dict[str, Any] | None] = [rule_l1(f), rule_l2(f), rule_t1(f)]
    if f.doc_type == "STATEMENT":
        out.append(rule_t2(f))
    if f.doc_type == "CHARGESHEET":
        out += [rule_t3(f), rule_t4(f)]
    out += rule_s1(f)
    flags = [o for o in out if o and "severity" in o]
    skipped = [o for o in out if o and "reason" in o]
    # T1 only applies when the document type can carry both dates (a FIR, mainly); do not list it for the rest
    if f.doc_type not in ("FIR", "CHARGESHEET") and not flags_have(flags, "T1"):
        skipped = [s for s in skipped if s["rule"] != "T1"]
    return flags, skipped


def flags_have(flags: list[dict[str, Any]], code: str) -> bool:
    return any(x["rule"] == code for x in flags)


# -- reading a stored document ---------------------------------------------------------------------------------

def _usable(e: dict[str, Any]) -> bool:
    return bool(e.get("parsed")) and e.get("conf") is not None and e["conf"] >= MIN_CONF


def facts_from_fields(doc_type: str, fields: list[dict[str, Any]]) -> Facts:
    f = Facts(doc_type=doc_type)
    for e in fields:
        name = e.get("field")
        if name in DATE_FIELDS and _usable(e) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(e.get("value"))):
            try:
                f.dates.setdefault(name, []).append(date.fromisoformat(e["value"]))
            except ValueError:
                pass
        elif name == "law_sections":
            f.sections_present = True
            if _usable(e):
                f.sections += [s.strip() for s in str(e["value"]).replace(";", ",").split(",") if ":" in s]
    return f


def _fields_of(s: Session, version_id: uuid.UUID) -> list[dict[str, Any]] | None:
    fm = s.scalar(select(FieldMap).where(FieldMap.document_version_id == version_id).order_by(FieldMap.created_at.desc()).limit(1))
    return None if fm is None else list(fm.record.get("fields", []))


def _fir_date(s: Session, case_id: uuid.UUID) -> date | None:
    best: date | None = None
    for doc in s.scalars(select(Document).where(Document.case_id == case_id, Document.doc_type == "FIR")):
        vid = s.scalar(select(DocumentVersion.id).where(DocumentVersion.document_id == doc.id).order_by(DocumentVersion.version_no.desc()).limit(1))
        fields = _fields_of(s, vid) if vid else None
        d = facts_from_fields("FIR", fields).one("date_of_report") if fields else None
        if d and (best is None or d < best):
            best = d
    return best


def _seal_time(s: Session, version_id: uuid.UUID) -> tuple[datetime | None, str]:
    seal = s.scalar(select(Seal).where(Seal.document_version_id == version_id))
    if seal is None:
        return None, ""
    ts = s.scalar(select(SealTimestamp).where(SealTimestamp.seal_id == seal.id, SealTimestamp.status == STAMPED,
                                              SealTimestamp.gen_time.is_not(None)).order_by(SealTimestamp.id).limit(1))
    if ts is not None and ts.gen_time is not None:
        local = LOCAL_TSA in ts.tsa_name.lower() or "local test" in ts.tsa_name.lower()
        return ts.gen_time, ("local test TSA time-stamp, not a trusted authority" if local else "time-stamp")
    return seal.created_at, "seal time, not yet time-stamped"


def backdating_for(s: Session, doc: Document, version: DocumentVersion, max_days: int) -> dict[str, Any]:
    fields = _fields_of(s, version.id)
    base: dict[str, Any] = {"document_id": str(doc.id), "version_no": version.version_no, "doc_type": doc.doc_type,
                            "rules_version": RULES_VERSION, "note": ADVICE}
    if fields is None:
        return {**base, "status": "no_field_map", "flags": [], "not_checked": [],
                "message": "The fields of this version have not been extracted yet, so no date check was made."}
    f = facts_from_fields(doc.doc_type, fields)
    f.max_days = max_days
    if doc.doc_type == "STATEMENT" or doc.doc_type == "CHARGESHEET":
        f.fir_date = _fir_date(s, doc.case_id)
    f.sealed_at, f.seal_kind = _seal_time(s, version.id)
    flags, skipped = run_rules(f)
    own = f.own()
    return {**base, "status": "checked", "flags": flags, "not_checked": skipped,
            "own_date": {"field": own[0], "date": own[1].isoformat()} if own else None,
            "sealed_at": f.sealed_at.isoformat() if f.sealed_at else None, "sealed_by": f.seal_kind or None}


def read(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID, version_no: int | None, max_days: int,
         ip: str | None) -> dict[str, Any]:
    with sf() as s, s.begin():
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        require_member(s, actor, doc.case_id, READ_ROLES)
        q = select(DocumentVersion).where(DocumentVersion.document_id == document_id)
        q = q.where(DocumentVersion.version_no == version_no) if version_no is not None else q.order_by(DocumentVersion.version_no.desc()).limit(1)
        v = s.scalar(q)
        if v is None:
            raise ApiError(404, "version_not_found", "No such version of this document.")
        out = backdating_for(s, doc, v, max_days)
        record(s, "backdating.viewed", actor, case_id=doc.case_id, document_id=document_id, client_ip=ip,
               details={"version_no": v.version_no, "status": out["status"], "flags": len(out["flags"])})
        return out


__all__ = ["Facts", "run_rules", "read", "backdating_for", "facts_from_fields"]
