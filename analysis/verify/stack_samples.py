"""Phase 8 exit check on the running stack: dataset copies sent through the real verify API.

For a fixed list of val versions (one or more per expected result), the base document is
uploaded as the stored original and read, then each copy is sent to
POST /documents/{id}/versions/1/verify (photos as one image per page), the result is waited
for, and the verification is re-run once. Prints one row per copy and writes
results/stack_samples_val.json. Needs the stack with the development identity on (the
integration overlay) and leaves one test case with its files in the dev stack.

Usage: python analysis/verify/stack_samples.py
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import httpx

HERE = Path(__file__).parent
DATA = HERE.parents[1] / "dataset_v3"
BASE = "http://127.0.0.1:8080/api"
HEADERS = {"X-Pramaan-User": "eval.verifier", "X-Pramaan-Role": "IO"}
# (tamper class, capture): chosen before running, one per kind of result, from the sample's bases.
WANTED = [("NONE", "digital"), ("NONE", "scan_sim"), ("NONE", "photo_sim"), ("T_DATE", "digital"),
          ("T_DATE", "photo_sim"), ("P_PAGE_REMOVED", "scan_sim"), ("B_BLUR_ONLY", "digital"),
          ("R_REDACTED", "digital"), ("F_DATETIME_FORMAT", "scan_sim"),
          # Added for a second run, after the first gave no Equivalent (all three were scans or
          # photos): digital format-only copies.
          ("F_NAME_CASE", "digital"), ("F_SPACING", "digital"), ("F_METADATA", "digital")]


def wait(http: httpx.Client, path: str, ok=lambda b: b["status"] not in ("queued", "running")) -> dict:  # type: ignore[no-untyped-def]
    deadline = time.time() + 600
    while time.time() < deadline:
        body = http.get(path).json()
        if ok(body):
            return body
        time.sleep(2)
    raise TimeoutError(path)


def main() -> None:
    sample = json.loads((HERE / "sample_val.json").read_text(encoding="utf-8"))
    labels = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    import csv
    expected = {r["sample_id"]: r["expected_verdict"] for r in csv.DictReader(open(DATA / "labels_eclass.csv", encoding="utf-8"))}
    versions = sorted({it["version_id"] for it in sample["items"]})
    picks = []
    for cls, cap in WANTED:
        v = next((v for v in versions if labels[v]["tamper_class"] == cls), None)
        if v:
            picks.append((v, cap))
    rows = []
    with httpx.Client(base_url=BASE, headers=HEADERS, timeout=120) as http:
        case = http.post("/cases", json={"title": "Phase 8 stack check (dataset copies)"}).json()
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
            rows.append({"version": v, "class": labels[v]["tamper_class"], "capture": cap, "files": len(paths),
                         "expected": expected[f"{v}-{cap}"], "got": v1.get("verdict"), "severity": v1.get("severity"),
                         "changes": [c["key"] for c in (v1.get("record") or {}).get("changes", [])],
                         "could_not_verify": [c["key"] for c in (v1.get("record") or {}).get("could_not_verify", [])],
                         "rerun_matches": again["reruns"][0]["matches_first"], "seconds": secs})
            print(json.dumps(rows[-1]), flush=True)
    out_path = HERE / "results" / "stack_samples_val.json"
    out_path.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
