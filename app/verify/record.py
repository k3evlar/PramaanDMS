"""The verdict record (Phase 8, FR-23): what was compared, with which versions and thresholds.

A record holds IDs, hashes, field names, pages, boxes and confidences, never document content,
so it can go into reports and logs. `same_result` is the repeatability check: a re-run must give
the same record apart from the time it took.
"""

from __future__ import annotations

from typing import Any

from ..version import APP_VERSION

RECORD_SCHEMA_VERSION = "1"
VOLATILE = ("ms",)  # run time only; everything else must repeat


def base_record(*, verdict: str, severity: str, original: dict[str, Any], candidate: dict[str, Any],
                build_commit: str, declared_redacted: bool) -> dict[str, Any]:
    return {"schema_version": RECORD_SCHEMA_VERSION, "verdict": verdict, "severity": severity, "changes": [],
            "could_not_verify": [], "redaction": {"declared": declared_redacted, "boxes": []},
            "original": original, "candidate": candidate,
            "versions": {"app": APP_VERSION, "git_commit": build_commit}}


def same_result(a: dict[str, Any], b: dict[str, Any]) -> bool:
    strip = lambda r: {k: v for k, v in r.items() if k not in VOLATILE}  # noqa: E731
    return strip(a) == strip(b)


def differing_keys(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    return sorted(k for k in set(a) | set(b) if k not in VOLATILE and a.get(k) != b.get(k))
