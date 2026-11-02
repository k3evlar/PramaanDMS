"""The evaluation exclusion list for repeated dataset versions (D112)."""

from __future__ import annotations

import csv
from pathlib import Path

from ml.data.eval_exclusions import COLUMNS, find_repeats, load_excluded, main

HEADER = ["sample_id", "original_id", "tamper_class", "field_changed", "severity", "expected_verdict",
          "capture_type", "split", "files", "version_id", "e_class"]


def make(tmp: Path, versions: list[tuple[str, bytes, str]]) -> Path:
    """versions: (version_id, digital PDF bytes, split). Each gets a digital and a scan_sim row."""
    rows = []
    for vid, body, split in versions:
        (tmp / f"{vid}.pdf").write_bytes(body)
        (tmp / f"{vid}_scan.pdf").write_bytes(body + vid.encode())  # captures always differ
        for cap, name in (("digital", f"{vid}.pdf"), ("scan_sim", f"{vid}_scan.pdf")):
            rows.append({"sample_id": f"{vid}-{cap}", "original_id": "FIR-0001", "tamper_class": "E_ROLE_SWAP",
                         "field_changed": "complainant_name", "severity": "Major", "expected_verdict": "Tampered",
                         "capture_type": cap, "split": split, "files": name, "version_id": vid, "e_class": "E7"})
    with open(tmp / "labels_eclass.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
        w.writerows(rows)
    return tmp


def test_keeps_the_smallest_version_id_and_lists_the_rest(tmp_path: Path) -> None:
    data = make(tmp_path, [("FIR-0001-bbb", b"same", "val"), ("FIR-0001-aaa", b"same", "val"),
                           ("FIR-0001-ccc", b"same", "val"), ("FIR-0001-ddd", b"other", "val")])
    repeats, problems = find_repeats(data)
    assert problems == []
    assert [(r["version_id"], r["kept_version_id"]) for r in repeats] == [
        ("FIR-0001-bbb", "FIR-0001-aaa"), ("FIR-0001-ccc", "FIR-0001-aaa")]


def test_a_repeat_with_different_labels_is_an_error_not_an_exclusion(tmp_path: Path) -> None:
    data = make(tmp_path, [("FIR-0001-aaa", b"same", "val"), ("FIR-0001-bbb", b"same", "test")])
    out = tmp_path / "out.csv"
    assert main(["--data", str(data), "--out", str(out)]) == 1
    assert not out.exists()


def test_written_list_reads_back(tmp_path: Path) -> None:
    data = make(tmp_path, [("FIR-0001-aaa", b"same", "val"), ("FIR-0001-bbb", b"same", "val")])
    out = tmp_path / "list" / "exclude.csv"
    assert main(["--data", str(data), "--out", str(out)]) == 0
    assert out.read_text(encoding="utf-8").splitlines()[0] == ",".join(COLUMNS)
    assert load_excluded(out) == frozenset({"FIR-0001-bbb"})


def test_no_repeats_gives_an_empty_list(tmp_path: Path) -> None:
    data = make(tmp_path, [("FIR-0001-aaa", b"one", "val"), ("FIR-0001-bbb", b"two", "val")])
    assert find_repeats(data) == ([], [])
