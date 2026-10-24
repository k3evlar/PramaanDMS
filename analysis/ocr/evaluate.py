"""Score OCR benchmark results against the FIR-Tamper v3 ground truth (Phase 6).

Runs on the host (no OCR engine needed). Reads results/<group>/*.jsonl.gz from run_benchmark.py.

Ground truth per page:
  text    the version's digital PDF text layer (characters with positions -> words -> lines)
  fields  critical field values printed on that page (labels.json + the generator's display
          formatting), typed as dates, times, amounts, ids, names, sections

Metrics are on RAW OCR output (only whitespace collapsed); normalisation belongs to Phase 7.
  critical-field exact match  the printed value appears exactly (case-sensitive) in the OCR text
  CER, WER                    Levenshtein on characters / words, both sides in the same reading
                              order (lines top to bottom, words left to right)
  confidence quality          error rate per confidence band; AUROC of confidence for "word correct"

Usage: python analysis/ocr/evaluate.py --group trainval   (writes results/<group>/metrics.json)
       --group real scores the real phone photos in real_capture_set/photos (real_items.py)
"""
from __future__ import annotations

import argparse
import gzip
import json

import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from rapidfuzz.distance import Levenshtein

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))
from ml.data.generator.check import _style, _tuple_fields, displays  # noqa: E402
from ml.data.generator.model import FIELD_SPECS  # noqa: E402

DATA = ROOT / "dataset_v3"
HERE = Path(__file__).parent
TYPES = ("dates", "times", "amounts", "ids", "names", "sections")
BANDS = [(0.0, 0.5), (0.5, 0.8), (0.8, 0.9), (0.9, 0.95), (0.95, 1.01)]


def field_type(key: str) -> str:
    spec = FIELD_SPECS[key]
    if key == "property_value":
        return "amounts"
    return {"date": "dates", "time": "times", "id": "ids", "name": "names", "section": "sections"}.get(spec.ftype, "other")


def squash(s: str) -> str:
    return " ".join(s.split())


def lines_to_text(words: list[tuple[float, float, float, str]]) -> str:
    """words: (x centre, y centre, height, text) in one coordinate system -> reading-order text."""
    if not words:
        return ""
    tol = 0.6 * float(np.median([h for _, _, h, _ in words]))
    rows: list[list[tuple[float, float, float, str]]] = []
    for w in sorted(words, key=lambda w: w[1]):
        if rows and abs(w[1] - np.mean([r[1] for r in rows[-1]])) <= tol:
            rows[-1].append(w)
        else:
            rows.append([w])
    return "\n".join(" ".join(t for _, _, _, t in sorted(r)) for r in rows)


_gt_cache: dict[tuple[str, int], tuple[str, list[str]]] = {}


def ground_truth_text(pdf_rel: str, page: int) -> tuple[str, list[str]]:
    key = (pdf_rel, page)
    if key in _gt_cache:
        return _gt_cache[key]
    doc = pdfium.PdfDocument(str(DATA / pdf_rel))
    try:
        tp = doc[page - 1].get_textpage()
        words, cur, boxes = [], "", []
        for i in range(tp.count_chars()):
            ch = tp.get_text_range(i, 1)
            if ch.isspace() or not ch:
                if cur:
                    words.append((cur, boxes))
                cur, boxes = "", []
                continue
            cur += ch
            boxes.append(tp.get_charbox(i))
        if cur:
            words.append((cur, boxes))
    finally:
        doc.close()
    items = []
    for text, bx in words:
        b = np.array(bx)
        items.append(((b[:, 0].min() + b[:, 2].max()) / 2, -(b[:, 1].min() + b[:, 3].max()) / 2,
                      float(b[:, 3].max() - b[:, 1].min()) or 1.0, text))
    text = lines_to_text(items)
    _gt_cache[key] = (text, text.split())
    return _gt_cache[key]


def ocr_text(result: dict) -> tuple[str, list[tuple[str, float]]]:
    """Reading-order text of an OCR page, using cleaned-image coordinates for the ordering."""
    to_clean = np.linalg.inv(np.array(result["preprocess"]["to_original"]))
    items, conf = [], []
    for w in result["words"]:
        q = np.hstack([np.array(w["quad"]), np.ones((4, 1))]) @ to_clean.T
        q = q[:, :2] / q[:, 2:]
        items.append((q[:, 0].mean(), q[:, 1].mean(), float(q[:, 1].max() - q[:, 1].min()) or 1.0, w["text"]))
        conf.append((w["text"], w["conf"]))
    return lines_to_text(items), conf


def auroc(scores: list[float], labels: list[bool]) -> float | None:
    """Area under the ROC curve of confidence for "word is correct" (Mann-Whitney, average ranks for ties)."""
    s, lab = np.asarray(scores, float), np.asarray(labels, bool)
    npos, nneg = int(lab.sum()), int((~lab).sum())
    if not npos or not nneg:
        return None
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s))
    srt = s[order]
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and srt[j + 1] == srt[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return round(float((ranks[lab].sum() - npos * (npos + 1) / 2) / (npos * nneg)), 3)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", required=True)
    ap.add_argument("--results", type=Path, default=HERE / "results")
    a = ap.parse_args()
    labels = json.loads((DATA / "labels.json").read_text(encoding="utf-8"))
    if a.group == "real":
        from real_items import real_items
        group_items = real_items(ROOT / "real_capture_set", labels)
    else:
        group_items = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))["groups"][a.group]
    sample = {(p["sample_id"], p["page"]): p for p in group_items}
    versions = {v["version_id"]: v for v in labels["versions"]}
    mem = {}  # peak memory per run, from the per-run summary files run_benchmark.py writes
    for f in (a.results / a.group).glob("*.summary.json"):
        info = json.loads(f.read_text(encoding="utf-8"))
        mem[info["run"]] = info.get("peak_rss_mb")
    metrics = {}
    for path in sorted((a.results / a.group).glob("*.jsonl.gz")):
        engine, mode = path.name.replace(".jsonl.gz", "").split("__")[:2]
        run_key = path.name.replace(".jsonl.gz", "")
        try:
            lines = [json.loads(l) for l in gzip.open(path, "rt", encoding="utf-8")]
        except (EOFError, OSError, json.JSONDecodeError):
            lines = []
        if not lines or "meta" not in lines[0]:
            print(f"skipping {path.name}: incomplete (still running?)")
            continue
        meta, recs = lines[0]["meta"], lines[1:]
        per_cap: dict[str, dict] = defaultdict(lambda: {"pages": 0, "fail": 0, "empty": 0, "low_quality": 0,
                                                        "cer_e": 0, "cer_n": 0, "wer_e": 0, "wer_n": 0,
                                                        "fields": Counter(), "fields_ok": Counter(), "ms": []})
        conf_s, conf_l = [], []
        misses = []
        for r in recs:
            it = sample[(r["sample_id"], r["page"])]
            c = per_cap[r["capture"]]
            c["pages"] += 1
            if not r["ok"]:
                c["fail"] += 1
                continue
            res = r["result"]
            c["ms"].append(res["ms"]["preprocess"] + res["ms"]["ocr"])
            c["low_quality"] += res["quality"] == "low_quality_input"
            if not res["words"]:
                c["empty"] += 1
            gt_text, gt_words = ground_truth_text(it["digital_pdf"], it["page"])
            hyp_text, confs = ocr_text(res)
            c["cer_e"] += Levenshtein.distance(squash(hyp_text), squash(gt_text))
            c["cer_n"] += len(squash(gt_text))
            c["wer_e"] += Levenshtein.distance(hyp_text.split(), gt_words)
            c["wer_n"] += len(gt_words)
            pool = Counter(gt_words)
            for text, cf in confs:
                ok = pool[text] > 0
                if ok:
                    pool[text] -= 1
                conf_s.append(cf)
                conf_l.append(ok)
            v = versions[it["version_id"]]["variant"]
            disp = displays(_tuple_fields(v["fields"]), _style(v["style"]), set(v["redacted"]))
            page_text = squash(gt_text)
            hyp = squash(hyp_text)
            for bk, s in disp.items():
                t = field_type(bk.split("[")[0])
                if squash(s) not in page_text:
                    continue  # this field is printed on another page
                c["fields"][t] += 1
                if squash(s) in hyp:
                    c["fields_ok"][t] += 1
                elif t != "other":
                    misses.append({"sample_id": it["sample_id"], "page": it["page"], "capture": r["capture"],
                                   "type": t, "expected": s})
        out: dict = {"engine": meta["engine"], "mode": mode, "peak_rss_mb": mem.get(run_key), "by_capture": {}}
        tot_f, tot_ok = Counter(), Counter()
        for cap, c in sorted(per_cap.items()):
            crit_n = sum(c["fields"][t] for t in TYPES)
            crit_ok = sum(c["fields_ok"][t] for t in TYPES)
            tot_f.update(c["fields"])
            tot_ok.update(c["fields_ok"])
            ms = np.array(c["ms"]) if c["ms"] else np.array([0.0])
            out["by_capture"][cap] = {
                "pages": c["pages"], "failures": c["fail"], "empty": c["empty"], "low_quality": c["low_quality"],
                "cer": round(c["cer_e"] / max(1, c["cer_n"]), 4), "wer": round(c["wer_e"] / max(1, c["wer_n"]), 4),
                "critical_exact": round(crit_ok / max(1, crit_n), 4), "critical_n": crit_n,
                "by_type": {t: {"n": c["fields"][t], "exact": round(c["fields_ok"][t] / c["fields"][t], 4) if c["fields"][t] else None}
                            for t in (*TYPES, "other")},
                "s_per_page_mean": round(float(ms.mean()) / 1000, 2), "s_per_page_p95": round(float(np.percentile(ms, 95)) / 1000, 2),
            }
        crit_n = sum(tot_f[t] for t in TYPES)
        out["critical_exact_all"] = round(sum(tot_ok[t] for t in TYPES) / max(1, crit_n), 4)
        out["critical_n_all"] = crit_n
        out["digits_dates_exact"] = round(sum(tot_ok[t] for t in ("dates", "times", "amounts", "ids"))
                                          / max(1, sum(tot_f[t] for t in ("dates", "times", "amounts", "ids"))), 4)
        bands = []
        for lo, hi in BANDS:
            sel = [l for s, l in zip(conf_s, conf_l) if lo <= s < hi]
            bands.append({"band": f"{lo:.2f}-{min(hi, 1.0):.2f}", "words": len(sel),
                          "error_rate": round(1 - sum(sel) / len(sel), 4) if sel else None})
        out["confidence"] = {"auroc": auroc(conf_s, conf_l), "bands": bands}
        out["misses_sample"] = misses[:25]
        out["misses_n"] = len(misses)
        metrics[run_key] = out
    (a.results / a.group / "metrics.json").write_text(json.dumps(metrics, indent=1) + "\n", encoding="utf-8")
    for k, m in metrics.items():
        caps = " | ".join(f"{cap}: crit {v['critical_exact']:.3f} cer {v['cer']:.3f} wer {v['wer']:.3f} "
                          f"{v['s_per_page_mean']}s fail {v['failures']}" for cap, v in m["by_capture"].items())
        print(f"{k:28s} crit_all {m['critical_exact_all']:.4f} (n={m['critical_n_all']}) auroc {m['confidence']['auroc']} "
              f"mem {m['peak_rss_mb']} | {caps}")


if __name__ == "__main__":
    main()
