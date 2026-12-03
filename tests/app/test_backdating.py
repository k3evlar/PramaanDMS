"""Phase 25: backdating rules. One positive and one negative case per rule, on plain facts (no database)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from app.investigate.backdating import Facts, facts_from_fields, run_rules


def d(s: str) -> date:
    return date.fromisoformat(s)


def codes(f: Facts) -> list[str]:
    return [x["rule"] for x in run_rules(f)[0]]


def skipped(f: Facts) -> list[str]:
    return [x["rule"] for x in run_rules(f)[1]]


def fir(**dates: str) -> Facts:
    return Facts("FIR", dates={k: [d(v)] for k, v in dates.items()})


def test_l1_new_law_before_start_is_flagged() -> None:
    f = fir(date_of_report="2024-03-01")
    f.sections = ["BNS:303(2)"]
    flags, _ = run_rules(f)
    assert flags[0]["rule"] == "L1" and flags[0]["severity"] == "high" and "BNS:303(2)" in flags[0]["message"]


def test_l1_new_law_after_start_is_clean() -> None:
    f = fir(date_of_report="2024-08-01")
    f.sections = ["BNS:303(2)"]
    assert "L1" not in codes(f)


def test_l1_bns_106_2_alone_is_not_flagged_but_with_others_it_is() -> None:
    f = fir(date_of_report="2024-03-01")
    f.sections = ["BNS:106(2)"]
    assert "L1" not in codes(f)
    f.sections = ["BNS:106(2)", "BNS:303(2)"]
    flags, _ = run_rules(f)
    msg = next(x for x in flags if x["rule"] == "L1")["message"]
    assert "BNS:303(2)" in msg and "BNS:106(2)," not in msg


def test_l1_old_law_before_start_is_clean() -> None:
    f = fir(date_of_report="2024-03-01")
    f.sections = ["IPC:379"]
    assert codes(f) == []


def test_l2_old_law_after_start_is_low_and_mixed_is_clean() -> None:
    f = fir(date_of_report="2025-02-01")
    f.sections = ["IPC:379", "CRPC:154"]
    flags, _ = run_rules(f)
    assert [(x["rule"], x["severity"]) for x in flags] == [("L2", "low")]
    f.sections = ["IPC:379", "BNS:303(2)"]
    assert codes(f) == []


def test_t1_incident_after_report() -> None:
    assert "T1" in codes(fir(date_of_report="2026-03-01", date_of_incident="2026-03-05"))
    assert "T1" not in codes(fir(date_of_report="2026-03-05", date_of_incident="2026-03-05"))


def test_t2_statement_before_fir() -> None:
    f = Facts("STATEMENT", dates={"date_of_statement": [d("2026-02-28")]}, fir_date=d("2026-03-01"))
    assert "T2" in codes(f)
    f.dates["date_of_statement"] = [d("2026-03-01")]
    assert "T2" not in codes(f)


def test_t2_without_a_fir_is_could_not_check_not_a_flag() -> None:
    f = Facts("STATEMENT", dates={"date_of_statement": [d("2026-02-28")]})
    assert "T2" not in codes(f) and "T2" in skipped(f)


def test_t3_charge_sheet_before_fir() -> None:
    f = Facts("CHARGESHEET", dates={"charge_sheet_date": [d("2026-02-01")]}, fir_date=d("2026-03-01"))
    assert "T3" in codes(f)
    f.dates["charge_sheet_date"] = [d("2026-05-01")]
    assert "T3" not in codes(f)


def test_t4_seizure_after_charge_sheet() -> None:
    f = Facts("CHARGESHEET", dates={"charge_sheet_date": [d("2026-05-01")], "seizure_date": [d("2026-05-02")]})
    assert "T4" in codes(f)
    f.dates["seizure_date"] = [d("2026-04-20")]
    assert "T4" not in codes(f)


def test_s1_dated_after_sealing_is_high() -> None:
    f = fir(date_of_report="2026-12-10")
    f.sealed_at, f.seal_kind = datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc), "local test TSA time-stamp, not a trusted authority"
    flags, _ = run_rules(f)
    s1 = next(x for x in flags if x["rule"] == "S1")
    assert s1["severity"] == "high" and "local test TSA" in s1["message"]


def test_s1_same_day_is_clean_and_long_before_is_low() -> None:
    f = fir(date_of_report="2026-12-01")
    f.sealed_at, f.seal_kind = datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc), "seal"  # 2 Dec in India: still fine
    assert "S1" not in codes(f)
    f = fir(date_of_report="2024-12-01")
    f.sealed_at, f.seal_kind = datetime(2026, 12, 1, 6, 0, tzinfo=timezone.utc), "seal"
    flags, _ = run_rules(f)
    assert [(x["rule"], x["severity"]) for x in flags] == [("S1", "low")]


def test_low_confidence_or_unparsed_values_give_no_flag() -> None:
    fields = [{"field": "date_of_report", "value": "2026-03-01", "parsed": True, "conf": 0.99},
              {"field": "date_of_incident", "value": "2026-03-09", "parsed": True, "conf": 0.50}]
    f = facts_from_fields("FIR", fields)
    assert codes(f) == [] and "T1" in skipped(f)
    fields[1].update(conf=0.99, parsed=False)
    assert "T1" in skipped(facts_from_fields("FIR", fields))
