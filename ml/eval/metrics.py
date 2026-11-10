"""Shared evaluation metrics for verify methods and baselines (Phase 11).

Every method (a baseline, verify v1, later the full Legal Hash) is scored the same way: one
`Outcome` per candidate copy, with the labelled verdict, the labelled severity, the method's
verdict, the copy's capture conditions and how long the method took. `summarize` gives:

- Tampered recall: share of copies labelled Tampered that the method called Tampered, overall
  and split by labelled severity (Major, Minor).
- False alarm rate on Equivalent: share of copies labelled Equivalent that the method called
  Tampered (the number that matters most for trust, LEGAL_HASH_SPEC.md section 12). The same for
  copies labelled Identical is reported on its own.
- Inconclusive rate: share of copies the method called Inconclusive, over every copy except
  those labelled Not supported, and over Equivalent copies alone.
- Latency: mean, median and 95th percentile seconds per copy and per page.

`by_condition` gives the same summary for every capture condition (for example digital,
scan_sim, photo_sim, or a real capture's light, angle and conditions), so a result table can
show how a method holds up per condition.

A rate is None when nothing was counted (never a made-up 0). Each rate comes with its count
and a 95% Wilson interval, because several val groups are small.

Threshold tuning for score-based methods (`sweep`, `choose_threshold`) works on a distance:
larger means more different, and a copy is called Tampered when its distance is above the
threshold. Thresholds are chosen on validation only.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

VERDICTS = ("Identical", "Equivalent", "Tampered", "Inconclusive", "Not supported")
SEVERITIES = ("Major", "Minor")


@dataclass(frozen=True)
class Outcome:
    item_id: str
    expected: str
    severity: str
    predicted: str
    conditions: tuple[str, ...] = ()
    latency_s: float | None = None
    pages: int = 1

    def __post_init__(self) -> None:
        for name in ("expected", "predicted"):
            if getattr(self, name) not in VERDICTS:
                raise ValueError(f"{name} {getattr(self, name)!r} is not one of {', '.join(VERDICTS)}")
        if self.expected == "Tampered" and self.severity not in SEVERITIES:
            raise ValueError(f"{self.item_id}: a Tampered label needs severity Major or Minor, got {self.severity!r}")
        if self.pages < 1:
            raise ValueError(f"{self.item_id}: pages must be at least 1")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | None:
    """95% Wilson score interval for k of n, or None when n is 0."""
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round(max(0.0, (c - r) / d), 4), round(min(1.0, (c + r) / d), 4))


def rate(k: int, n: int) -> dict[str, Any]:
    return {"value": round(k / n, 4) if n else None, "k": k, "n": n, "ci95": wilson(k, n)}


def _quantile(xs: Sequence[float], q: float) -> float:
    """Linear interpolation between closest ranks (numpy's default), xs sorted."""
    pos = (len(xs) - 1) * q
    lo = math.floor(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def latency(outcomes: Iterable[Outcome]) -> dict[str, Any]:
    timed = [o for o in outcomes if o.latency_s is not None]
    if not timed:
        return {"n": 0, "per_copy_s": None, "per_page_s": None}
    per_copy = sorted(o.latency_s for o in timed)  # type: ignore[misc]
    per_page = sorted(o.latency_s / o.pages for o in timed)  # type: ignore[operator]

    def stats(xs: list[float]) -> dict[str, float]:
        return {"mean": round(sum(xs) / len(xs), 6), "median": round(_quantile(xs, 0.5), 6),
                "p95": round(_quantile(xs, 0.95), 6)}

    return {"n": len(timed), "per_copy_s": stats(per_copy), "per_page_s": stats(per_page)}


def summarize(outcomes: Iterable[Outcome]) -> dict[str, Any]:
    items = list(outcomes)
    conf: Counter[tuple[str, str]] = Counter((o.expected, o.predicted) for o in items)

    def count(expected: str, predicted: str | None = None, severity: str | None = None) -> int:
        return sum(1 for o in items if o.expected == expected and (predicted is None or o.predicted == predicted)
                   and (severity is None or o.severity == severity))

    scored = [o for o in items if o.expected != "Not supported"]
    return {
        "n": len(items),
        "confusion": {e: {p: conf[(e, p)] for p in VERDICTS if conf[(e, p)]} for e in VERDICTS
                      if any(conf[(e, p)] for p in VERDICTS)},
        "tampered_recall": rate(count("Tampered", "Tampered"), count("Tampered")),
        "major_recall": rate(count("Tampered", "Tampered", "Major"), count("Tampered", severity="Major")),
        "minor_recall": rate(count("Tampered", "Tampered", "Minor"), count("Tampered", severity="Minor")),
        "false_alarm_on_equivalent": rate(count("Equivalent", "Tampered"), count("Equivalent")),
        "false_alarm_on_identical": rate(count("Identical", "Tampered"), count("Identical")),
        "inconclusive_rate": rate(sum(1 for o in scored if o.predicted == "Inconclusive"), len(scored)),
        "inconclusive_on_equivalent": rate(count("Equivalent", "Inconclusive"), count("Equivalent")),
        "latency": latency(items),
    }


def by_condition(outcomes: Iterable[Outcome]) -> dict[str, dict[str, Any]]:
    """A summary over all outcomes ("all") and one per condition word, sorted by name."""
    items = list(outcomes)
    groups: dict[str, list[Outcome]] = defaultdict(list)
    for o in items:
        for c in o.conditions:
            groups[c].append(o)
    return {"all": summarize(items), **{c: summarize(groups[c]) for c in sorted(groups)}}


# Threshold tuning on a distance (larger = more different; Tampered when distance > threshold).

@dataclass(frozen=True)
class Point:
    threshold: float
    recall: float
    false_alarm: float

    @property
    def balanced(self) -> float:
        return (self.recall + 1 - self.false_alarm) / 2


def candidate_thresholds(distances: Iterable[float]) -> list[float]:
    """Every threshold that gives a different split: below the smallest value, and each distinct
    value (a copy at exactly the threshold is not Tampered)."""
    vals = sorted(set(distances))
    if not vals:
        return []
    return [vals[0] - 1.0, *vals]


def sweep(scored: Sequence[tuple[float, str]], thresholds: Iterable[float] | None = None) -> list[Point]:
    """`scored` is (distance, labelled verdict). Recall over Tampered copies, false alarm over
    Equivalent copies; other labels are ignored for tuning."""
    tampered = sorted(d for d, e in scored if e == "Tampered")
    equivalent = sorted(d for d, e in scored if e == "Equivalent")
    if not tampered or not equivalent:
        raise ValueError("tuning needs at least one Tampered and one Equivalent copy")
    ts = list(thresholds) if thresholds is not None else candidate_thresholds(d for d, _ in scored)
    out = []
    for t in ts:
        out.append(Point(t, sum(d > t for d in tampered) / len(tampered), sum(d > t for d in equivalent) / len(equivalent)))
    return out


def auc(scored: Sequence[tuple[float, str]]) -> float | None:
    """Area under the ROC curve for Tampered against Equivalent copies: the chance that a random
    Tampered copy has a larger distance than a random Equivalent one (ties count half). It does
    not depend on a threshold. None when either label is missing."""
    t = [d for d, e in scored if e == "Tampered"]
    q = sorted(d for d, e in scored if e == "Equivalent")
    if not t or not q:
        return None
    from bisect import bisect_left, bisect_right

    wins = sum(bisect_left(q, d) + 0.5 * (bisect_right(q, d) - bisect_left(q, d)) for d in t)
    return round(wins / (len(t) * len(q)), 4)


def choose_threshold(points: Sequence[Point], rule: str = "balanced", max_false_alarm: float = 0.05) -> Point:
    """`balanced`: the highest balanced accuracy (mean of recall and 1 - false alarm).
    `capped`: the highest recall with false alarm at or below `max_false_alarm`.
    Ties go to the lower false alarm, then the higher threshold (the more cautious call)."""
    if not points:
        raise ValueError("no threshold points")
    if rule == "balanced":
        key = lambda p: (round(p.balanced, 12), -p.false_alarm, p.threshold)  # noqa: E731
        return max(points, key=key)
    if rule == "capped":
        ok = [p for p in points if p.false_alarm <= max_false_alarm + 1e-12]
        if not ok:
            raise ValueError(f"no threshold keeps false alarm at or below {max_false_alarm}")
        return max(ok, key=lambda p: (round(p.recall, 12), -p.false_alarm, p.threshold))
    raise ValueError(f"unknown rule {rule!r}")
