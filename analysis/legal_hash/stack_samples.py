"""Phase 15 exit check on the running stack: the full Legal Hash through the real verify API.

Copies chosen before running, from three val bases of the Phase 8 sample, so that every part is
exercised: honest copies (digital, scan, photo), a field edit (F), narrative edits (N: negation,
modal, sentence added), seal and signature changes (V: stamp removed, signature swapped, court
stamp added), and a format-only copy. Each base document is uploaded as the stored original and
read; each copy is sent to POST /documents/{id}/versions/1/verify, the result is waited for and
re-run once. Prints one row per copy (verdict, the kinds of change and what could not be
verified) and writes results/stack_samples_val.json. Needs the development identity on.

Usage: python analysis/legal_hash/stack_samples.py
"""
from __future__ import annotations

import csv
import json
import time
from pathlib import Path

import httpx

HERE = Path(__file__).parent
DATA = HERE.parents[1] / "dataset_v3"
BASE = "http://127.0.0.1:8080/api"
HEADERS = {"X-Pramaan-User": "eval.verifier", "X-Pramaan-Role": "IO"}
PICKS = [  # (version, capture), chosen before the run
    ("FIR-0038:untouched", "digital"), ("FIR-0038:untouched", "scan_sim"), ("FIR-0038:untouched", "photo_sim"),
    ("FIR-0038-ce452679d8", "photo_sim"),   # T_DATE
    ("FIR-0038-d2d608813d", "photo_sim"),   # N_NEGATION
    ("FIR-0038-f2bcfa6bdf", "scan_sim"),    # V_STAMP_REMOVED
    ("FIR-0010-02ddb9a5e5", "digital"),     # V_SIGNATURE_SWAPPED
    ("FIR-0010-ce076e0575", "scan_sim"),    # N_MODAL
    ("FIR-0010-60fa8a6f8a", "digital"),     # F_NAME_CASE
    ("STM-0052-e08ee5dee1", "photo_sim"),   # A_COURT_STAMP
    ("STM-0052-8498d0605c", "digital"),     # N_SENTENCE_ADD
]


def wait(http: httpx.Client, path: str, ok=lambda b: b["status"] not in ("queued", "running")) -> dict:  # type: ignore[no-untyped-def]
    deadline = time.time() + 900
    while time.time() < deadline:
        body = http.get(path).json()
        if ok(body):
            return body
        time.sleep(2)
    raise TimeoutError(path)


def main() -> None:
    labels = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    expected = {r["sample_id"]: (r["expected_verdict"], r["severity"])
                for r in csv.DictReader(open(DATA / "labels_eclass.csv", encoding="utf-8"))}
    untouched = {v["original_id"]: v["version_id"] for v in labels.values() if v["tamper_class"] == "NONE"}
    picks = [(untouched[v.split(":")[0]] if v.endswith(":untouched") else v, cap) for v, cap in PICKS]
    rows = []
    with httpx.Client(base_url=BASE, headers=HEADERS, timeout=300) as http:
        case = http.post("/cases", json={"title": "Phase 15 stack check (full Legal Hash, dataset copies)"}).json()
        docs: dict[str, str] = {}
        for v, cap in picks:
            orig = labels[v]["original_id"]
            if orig not in docs:
                f = DATA / "base_docs" / f"{orig}.pdf"
                up = http.post(f"/cases/{case['id']}/documents", data={"doc_type": labels[v]["doc_type"], "title": orig},
                               files={"file": (f.name, f.read_bytes(), "application/pdf")})
                up.raise_for_status()
                docs[orig] = up.json()["document_id"]
                job = http.post(f"/documents/{docs[orig]}/versions/1/ocr").json()
                assert wait(http, f"/ocr-jobs/{job['job_id']}")["status"] == "done"
            paths = labels[v]["files"][cap]
            paths = paths if isinstance(paths, list) else [paths]
            files = [("files", (Path(p).name, (DATA / p).read_bytes(), "application/octet-stream")) for p in paths]
            t0 = time.time()
            r = http.post(f"/documents/{docs[orig]}/versions/1/verify", files=files)
            r.raise_for_status()
            vid = r.json()["verification_id"]
            out = wait(http, f"/verifications/{vid}")
            secs = round(time.time() - t0, 1)
            http.post(f"/verifications/{vid}/rerun").raise_for_status()
            again = wait(http, f"/verifications/{vid}", ok=lambda b: bool(b["reruns"]) and b["status"] == "done")
            v1 = out["verdict"] or {}
            rec = v1.get("record") or {}
            exp, sev = expected[f"{v}-{cap}"]
            rows.append({"version": v, "class": labels[v]["tamper_class"], "capture": cap, "files": len(paths),
                         "expected": exp, "expected_severity": sev, "got": v1.get("verdict"),
                         "severity": v1.get("severity"), "rule": rec.get("rule"),
                         "changes": [f"{c['key']}:{c['kind']}" for c in rec.get("changes", [])],
                         "could_not_verify": [f"{c['key']}:{c['kind']}" for c in rec.get("could_not_verify", [])],
                         "rerun_matches": again["reruns"][0]["matches_first"], "seconds": secs,
                         "verification_id": vid, "errors": out.get("errors")})
            print(json.dumps(rows[-1]), flush=True)
    out_path = HERE / "results" / "stack_samples_val.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
