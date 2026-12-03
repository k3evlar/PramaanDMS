"""Phase 25: false flag rate of the backdating rules on the 230 untouched base documents of dataset_v3.

Text layer of each PDF (analysis/fields/textlayer.py) stands in for a perfect reader. Rules L1, L2, T1 to T4 run on the
extracted fields. S1 is not measured here: base documents have no seal. A STATEMENT or CHARGESHEET is paired with the
FIR that has the same FIR number, police station and district (the dataset has no case ID). In this dataset no statement or charge sheet
matches a base FIR (each has its own FIR number), so T2 cannot be measured. For T3 the charge sheet's own printed date of
report stands in for the FIR's date (a measurement stand-in; the app reads the FIR document of the case).
Run: python analysis/backdating/false_flags.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "analysis" / "fields"))
from textlayer import pdf_pages  # noqa: E402

from app.investigate.backdating import facts_from_fields, run_rules  # noqa: E402
from app.legalhash.fields import extract  # noqa: E402

DATA = ROOT / "dataset_v3"
KEY = b"phase25-measurement-key-000000000"


def main() -> None:
    meta = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "base_docs").glob("*.json"))}
    recs: dict[str, tuple[str, list[dict]]] = {}
    for doc_id, m in meta.items():
        r = extract(pdf_pages(DATA / "base_docs" / f"{doc_id}.pdf"), KEY, m["doc_type"])
        recs[doc_id] = (m["doc_type"], r["fields"])

    def ident(fields: list[dict]) -> tuple:
        return tuple(next((e["value"] for e in fields if e["field"] == n), None) for n in ("fir_number", "police_station", "district"))

    firs: dict[tuple, object] = {}
    for doc_id, (t, fields) in recs.items():
        if t == "FIR":
            d = facts_from_fields("FIR", fields).one("date_of_report")
            if d:
                k = ident(fields)
                firs[k] = min(d, firs.get(k, d))  # type: ignore[type-var]
    flagged: Counter[str] = Counter()
    docs_flagged, linked, skipped = [], 0, Counter()
    for doc_id, (t, fields) in recs.items():
        f = facts_from_fields(t, fields)
        if t != "FIR":
            f.fir_date = firs.get(ident(fields))  # type: ignore[assignment]
            if f.fir_date is None and t == "CHARGESHEET":
                f.fir_date = f.one("date_of_report")  # stand-in, see the docstring
            linked += f.fir_date is not None
        flags, skips = run_rules(f)
        for x in flags:
            flagged[x["rule"]] += 1
        for x in skips:
            skipped[x["rule"]] += 1
        if flags:
            docs_flagged.append((doc_id, [x["rule"] for x in flags]))
    n = len(recs)
    print(json.dumps({"documents": n, "by_type": dict(Counter(t for t, _ in recs.values())),
                      "statements_and_charge_sheets_paired_with_a_fir": linked,
                      "documents_with_a_flag": len(docs_flagged), "false_flag_rate": round(len(docs_flagged) / n, 4),
                      "flags_by_rule": dict(flagged), "could_not_check_by_rule": dict(skipped),
                      "flagged_documents": docs_flagged[:20]}, indent=1))
    dates = [d for t, fl in recs.values() for e in fl if e["field"] in ("date_of_report", "date_of_statement", "charge_sheet_date")
             and e["parsed"] for d in [e["value"]]]
    print("earliest document date:", min(dates), "latest:", max(dates))
    secs = Counter(s.split(":")[0] for t, fl in recs.values() for e in fl if e["field"] == "law_sections" for s in str(e["value"]).split(",") if ":" in s)
    print("act counts in cited sections:", dict(secs))


if __name__ == "__main__":
    main()
