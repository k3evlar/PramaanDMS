"""Shared metrics (Phase 11): a toy set whose answers are worked out by hand."""

from __future__ import annotations

import pytest

from ml.eval.metrics import (Outcome, Point, auc, by_condition, candidate_thresholds, choose_threshold, summarize, sweep,
                             wilson)


def toy() -> list[Outcome]:
    # 4 Major (3 caught), 2 Minor (1 caught), 5 Equivalent (1 false alarm, 1 Inconclusive),
    # 1 Identical (not flagged), 1 blur-only Inconclusive (called Equivalent), 1 Not supported.
    o = [
        Outcome("m1", "Tampered", "Major", "Tampered", ("digital",), 1.0, 1),
        Outcome("m2", "Tampered", "Major", "Tampered", ("scan_sim",), 2.0, 2),
        Outcome("m3", "Tampered", "Major", "Tampered", ("photo_sim",), 3.0, 1),
        Outcome("m4", "Tampered", "Major", "Equivalent", ("photo_sim",), 4.0, 2),
        Outcome("n1", "Tampered", "Minor", "Tampered", ("digital",), 5.0, 1),
        Outcome("n2", "Tampered", "Minor", "Inconclusive", ("scan_sim",), 6.0, 2),
        Outcome("e1", "Equivalent", "None", "Equivalent", ("digital",), 7.0, 1),
        Outcome("e2", "Equivalent", "None", "Equivalent", ("scan_sim",), 8.0, 2),
        Outcome("e3", "Equivalent", "None", "Tampered", ("photo_sim",), 9.0, 1),
        Outcome("e4", "Equivalent", "None", "Inconclusive", ("photo_sim",), 10.0, 2),
        Outcome("e5", "Equivalent", "None", "Equivalent", ("scan_sim",), None, 1),
        Outcome("i1", "Identical", "None", "Identical", ("digital",), 0.5, 1),
        Outcome("b1", "Inconclusive", "None", "Equivalent", ("photo_sim",), 1.5, 1),
        Outcome("r1", "Not supported", "None", "Tampered", ("digital",), 2.5, 1),
    ]
    return o


def test_summary_rates_match_hand_counts() -> None:
    s = summarize(toy())
    assert s["n"] == 14
    assert (s["tampered_recall"]["k"], s["tampered_recall"]["n"], s["tampered_recall"]["value"]) == (4, 6, 0.6667)
    assert (s["major_recall"]["k"], s["major_recall"]["n"], s["major_recall"]["value"]) == (3, 4, 0.75)
    assert (s["minor_recall"]["k"], s["minor_recall"]["n"], s["minor_recall"]["value"]) == (1, 2, 0.5)
    assert (s["false_alarm_on_equivalent"]["k"], s["false_alarm_on_equivalent"]["n"]) == (1, 5)
    assert s["false_alarm_on_equivalent"]["value"] == 0.2
    assert s["false_alarm_on_identical"]["value"] == 0.0
    # Inconclusive over every copy except Not supported: n2 and e4, of 13.
    assert (s["inconclusive_rate"]["k"], s["inconclusive_rate"]["n"]) == (2, 13)
    assert s["inconclusive_on_equivalent"]["value"] == 0.2
    assert s["confusion"]["Tampered"] == {"Equivalent": 1, "Tampered": 4, "Inconclusive": 1}
    assert s["confusion"]["Not supported"] == {"Tampered": 1}


def test_latency_per_copy_and_per_page() -> None:
    lat = summarize(toy())["latency"]
    assert lat["n"] == 13  # e5 has no timing
    times = sorted([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0, 0.5, 1.5, 2.5])
    assert lat["per_copy_s"]["mean"] == pytest.approx(sum(times) / 13, abs=1e-6)
    assert lat["per_copy_s"]["median"] == 4.0
    # p95 with linear interpolation: position 0.95 * 12 = 11.4 between 9.0 and 10.0.
    assert lat["per_copy_s"]["p95"] == pytest.approx(9.4)
    per_page = sorted([1.0, 1.0, 3.0, 2.0, 5.0, 3.0, 7.0, 4.0, 9.0, 5.0, 0.5, 1.5, 2.5])
    assert lat["per_page_s"]["median"] == pytest.approx(per_page[6])


def test_rates_with_nothing_counted_are_none_not_zero() -> None:
    s = summarize([Outcome("e", "Equivalent", "None", "Equivalent")])
    assert s["tampered_recall"] == {"value": None, "k": 0, "n": 0, "ci95": None}
    assert s["latency"] == {"n": 0, "per_copy_s": None, "per_page_s": None}


def test_by_condition_splits_and_keeps_all() -> None:
    r = by_condition(toy())
    assert list(r) == ["all", "digital", "photo_sim", "scan_sim"]
    assert r["photo_sim"]["tampered_recall"]["k"] == 1 and r["photo_sim"]["tampered_recall"]["n"] == 2
    assert r["photo_sim"]["false_alarm_on_equivalent"]["value"] == 0.5
    assert r["digital"]["false_alarm_on_equivalent"]["value"] == 0.0
    assert r["all"] == summarize(toy())


def test_an_outcome_can_carry_several_conditions() -> None:
    o = Outcome("c", "Equivalent", "None", "Tampered", ("photo", "low", "angled", "folded"))
    r = by_condition([o])
    assert set(r) == {"all", "photo", "low", "angled", "folded"}
    assert all(v["false_alarm_on_equivalent"]["value"] == 1.0 for v in r.values())


def test_bad_labels_are_refused() -> None:
    with pytest.raises(ValueError):
        Outcome("x", "Changed", "Major", "Tampered")
    with pytest.raises(ValueError):
        Outcome("x", "Tampered", "None", "Tampered")
    with pytest.raises(ValueError):
        Outcome("x", "Equivalent", "None", "Equivalent", pages=0)


def test_wilson_interval_known_values() -> None:
    assert wilson(0, 0) is None
    lo, hi = wilson(5, 10)  # type: ignore[misc]
    assert lo == pytest.approx(0.2366, abs=1e-4) and hi == pytest.approx(0.7634, abs=1e-4)
    assert wilson(0, 10)[0] == 0.0  # type: ignore[index]
    assert wilson(10, 10)[1] == 1.0  # type: ignore[index]


SCORED = [(0.0, "Equivalent"), (1.0, "Equivalent"), (2.0, "Equivalent"), (3.0, "Equivalent"),
          (2.0, "Tampered"), (4.0, "Tampered"), (5.0, "Tampered"), (6.0, "Tampered"),
          (9.0, "Inconclusive"), (9.0, "Not supported")]


def test_candidate_thresholds_cover_every_split() -> None:
    assert candidate_thresholds([3.0, 1.0, 1.0, 2.0]) == [0.0, 1.0, 2.0, 3.0]
    assert candidate_thresholds([]) == []


def test_sweep_counts_strictly_above_threshold() -> None:
    pts = {p.threshold: p for p in sweep(SCORED)}
    assert pts[-1.0] == Point(-1.0, 1.0, 1.0)
    assert pts[2.0] == Point(2.0, 0.75, 0.25)  # the Tampered copy at 2.0 is not caught; Equivalent 3.0 is a false alarm
    assert pts[3.0] == Point(3.0, 0.75, 0.0)
    assert pts[9.0] == Point(9.0, 0.0, 0.0)  # Inconclusive and Not supported labels do not count


def test_choose_threshold_rules() -> None:
    pts = sweep(SCORED)
    best = choose_threshold(pts)  # 3.0: recall 0.75, false alarm 0 -> balanced 0.875 (the best)
    assert best.threshold == 3.0 and best.balanced == 0.875
    # Cap 0.25: thresholds 2.0 and 3.0 both give recall 0.75; the tie goes to the lower false alarm (3.0).
    capped = choose_threshold(pts, "capped", max_false_alarm=0.25)
    assert (capped.threshold, capped.recall, capped.false_alarm) == (3.0, 0.75, 0.0)
    # Cap 0.5: threshold 1.0 catches every Tampered copy with false alarm 0.5.
    capped = choose_threshold(pts, "capped", max_false_alarm=0.5)
    assert (capped.threshold, capped.recall, capped.false_alarm) == (1.0, 1.0, 0.5)


def test_capped_rule_respects_the_cap() -> None:
    pts = sweep(SCORED)
    for cap in (0.0, 0.25, 0.5):
        p = choose_threshold(pts, "capped", max_false_alarm=cap)
        assert p.false_alarm <= cap
        assert p.recall == max(q.recall for q in pts if q.false_alarm <= cap)


def test_auc_known_values() -> None:
    # Tampered 2,4,5,6 against Equivalent 0,1,2,3: 4 + 4 + 4 + (2 below + half a tie) of 16 pairs.
    assert auc(SCORED) == round((4 + 4 + 4 + 2.5) / 16, 4)
    assert auc([(1.0, "Tampered"), (0.0, "Equivalent")]) == 1.0
    assert auc([(0.0, "Tampered"), (1.0, "Equivalent")]) == 0.0
    assert auc([(1.0, "Tampered"), (1.0, "Equivalent")]) == 0.5
    assert auc([(1.0, "Tampered")]) is None


def test_tuning_needs_both_labels() -> None:
    with pytest.raises(ValueError):
        sweep([(1.0, "Tampered")])
    with pytest.raises(ValueError):
        choose_threshold([], "balanced")
    with pytest.raises(ValueError):
        choose_threshold(sweep(SCORED), "other")
