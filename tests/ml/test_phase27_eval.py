"""Phase 27 evaluation helpers: the test-set gate, the error-rate file made from a result, and the file the report reads."""

from __future__ import annotations

import json
from pathlib import Path

from ml.eval.legal_hash import run as lh
from ml.eval.metrics import rate
from tools import phase27_eval as p27

ROOT = Path(__file__).resolve().parents[2]


def _summary(k: int, n: int) -> dict:
    return {m: rate(k, n) for m in ("tampered_recall", "major_recall", "minor_recall", "false_alarm_on_equivalent",
                                    "inconclusive_on_equivalent", "inconclusive_rate")}


def test_a_test_set_is_refused_without_the_phase27_flag(capsys) -> None:
    assert lh.main(["final", "--set", "test_sample"]) == 2
    assert "stays untouched until Phase 27" in capsys.readouterr().out
    assert lh.main(["evaluate", "--set", "val", "--phase27"]) == 2  # the threshold grid is for the val sample only


def test_error_rates_file_is_made_from_a_result() -> None:
    rep = {"copies": 504, "git_commit": "a" * 40, "dataset_hash": "b" * 64,
           "overall": {c: _summary(3, 4) for c in ("all", "digital", "scan_sim", "photo_sim")}}
    out = p27.error_rates(rep, rep)
    assert out["overall"]["tampered_caught"] == {"rate": 0.75, "count": 3, "of": 4}
    assert set(out["per_capture"]) == {"digital", "scan", "photo"}
    assert "simulated captures" in out["statement"]


def test_the_report_error_rates_file_loads_with_every_key_the_report_reads() -> None:
    er = json.loads((ROOT / "app" / "reports" / "error_rates.json").read_text(encoding="utf-8"))
    for key in ("source", "sample", "statement", "replaced_by", "overall", "per_capture"):
        assert key in er
    assert set(er["overall"]) == {"tampered_caught", "major_caught", "minor_caught", "false_alarm_on_equivalent",
                                  "inconclusive_on_equivalent"}
    assert "simulated" in er["statement"]
