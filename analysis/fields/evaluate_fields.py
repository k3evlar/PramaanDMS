"""Phase 7 measurement: field extraction, equivalence traps and single-character edits.

Sources:
  text  the digital PDF's text layer (clean input, no OCR errors): the 100% exit gates
  ocr   Phase 6 OCR records (`analysis/ocr/results/<group>/<run>.jsonl.gz`), one page each:
        extraction accuracy on real OCR output

Measures (text):
  1. extraction accuracy per field: extracted normalized value == the label's canonical value
  2. change detection per class: each version against its base (the untouched original);
     format versions (F_*) are equivalence traps and must give zero changes; a labelled change
     whose old and new values differ by one character is a single-character edit and must be caught
  3. injected traps: a zero-width character inside a value (no change, warning) and a Cyrillic
     look-alike letter (flagged and changed)

Usage:
  python analysis/fields/evaluate_fields.py --split val
  python analysis/fields/evaluate_fields.py --source ocr --group trainval
  python analysis/fields/evaluate_fields.py --source pairs --group pairs_val   (after make_pairs.py and OCR)
Rules are built on train and tuned on val; test and test_unseen are run once at the end.
"""
from __future__ import annotations

import argparse
import gzip
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path
from dataclasses import replace
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
from app.legalhash.fields import FIELD_TYPES, Page, extract, pages_from_ocr  # noqa: E402
from app.legalhash.fingerprint import compare  # noqa: E402
from app.legalhash.normalize import match_form, normalize  # noqa: E402
from textlayer import pdf_pages  # noqa: E402

DATA = ROOT / "dataset_v3"
KEY = b"phase7-evaluation-key-not-a-secret!!"  # measurement only; the app key comes from the env
NO_ACCURACY_GROUPS = {"redaction", "page", "annotation"}  # values on the page differ from the labels by design
NO_TEXT_LAYER = {"blur"}  # blurred versions are image-only PDFs: measured through OCR only
NO_F_CHANGE = {"N_REWORD", "N_WORD_SWAP", "N_PUNCT", "N_MODAL", "N_NEGATION", "N_SENTENCE_ADD", "N_SENTENCE_REMOVE",
               "A_MARGIN_NOTE", "A_COURT_STAMP", "V_SIGNATURE_SWAPPED", "V_STAMP_REMOVED", "V_STAMP_SWAPPED",
               "B_BLUR_ONLY", "F_DATETIME_FORMAT", "F_FONT", "F_HONORIFIC", "F_METADATA", "F_NAME_CASE",
               "F_NUMBER_FORMAT", "F_REFLOW", "F_SECTION_FORMAT", "F_SPACING"}


def expected(key: str, value: Any) -> list[str]:
    """Canonical label value(s) in the normalizer's output form."""
    vals = value if isinstance(value, list) else [value]
    if key == "law_sections":
        return [",".join(sorted(vals))]
    return [match_form(key, x) for x in _expected(key, vals)]


def _expected(key: str, vals: list[Any]) -> list[str]:
    out = []
    for v in vals:
        if key == "officer_rank":
            out.append(str(v))  # labels hold the rank code already
        elif FIELD_TYPES[key] in ("name", "place", "text", "id"):  # a spaced ID label stays raw, as printed
            out.append(normalize(key, str(v)).value)
        else:
            out.append(str(v))
    return out


def got(rec: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for f in rec["fields"]:
        out[f["field"]].append((f["index"], match_form(f["field"], f["value"])))
    return {k: [v for _, v in sorted(x)] for k, x in out.items()}


def one_char(a: Any, b: Any) -> bool:
    """True when the change is a single-character edit of one value."""
    if isinstance(a, dict) and isinstance(b, dict):
        diff = [(a[k], b.get(k)) for k in a if a[k] != b.get(k)]
        return len(diff) == 1 and one_char(*diff[0])
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return False
        diff = [(x, y) for x, y in zip(a, b) if x != y]
        return len(diff) == 1 and one_char(*diff[0])
    if a is None or b is None:
        return False
    x, y = str(a), str(b)
    if len(x) == len(y):
        return sum(p != q for p, q in zip(x, y)) == 1
    if abs(len(x) - len(y)) == 1:
        s, t = (x, y) if len(x) < len(y) else (y, x)
        return any(t[:i] + t[i + 1:] == s for i in range(len(t)))
    return False


def text_run(split: str, limit: int | None) -> dict[str, Any]:
    versions = [v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]
                if v["split"] == split]
    bases = sorted({v["original_id"] for v in versions})[:limit]
    versions = [v for v in versions if v["original_id"] in set(bases) and v["group"] not in NO_TEXT_LAYER]
    recs = {}
    for v in versions:
        recs[v["version_id"]] = extract(pdf_pages(DATA / v["files"]["digital"]), KEY, v["doc_type"])

    # 1. extraction accuracy
    acc: dict[str, Counter[str]] = defaultdict(Counter)
    misses = []
    for v in versions:
        if v["group"] in NO_ACCURACY_GROUPS:
            continue
        g = got(recs[v["version_id"]])
        for key, val in v["variant"]["fields"].items():
            if any(r.startswith(key) for r in v["variant"]["redacted"]):
                continue
            exp = expected(key, val)
            have = g.get(key, [])
            for i, e in enumerate(exp):
                ok = i < len(have) and have[i] == e
                acc[key]["n"] += 1
                acc[key]["ok"] += ok
                if not ok and len(misses) < 60:
                    misses.append({"version": v["version_id"], "field": key, "expected": e,
                                   "got": have[i] if i < len(have) else None})
            acc[key]["extra"] += max(0, len(have) - len(exp))

    # 2. change detection against the base
    base_of = {v["original_id"]: v["version_id"] for v in versions if v["tamper_class"] == "NONE"}
    per_class: dict[str, Counter[str]] = defaultdict(Counter)
    trap_fails, digit_misses, examples = [], [], []
    for v in versions:
        if v["tamper_class"] == "NONE":
            continue
        ch = compare(recs[base_of[v["original_id"]]], recs[v["version_id"]])
        keys = {c.key for c in ch}
        c = per_class[v["tamper_class"]]
        c["n"] += 1
        c["any_change"] += bool(ch)
        labelled = [x for x in v["changes"] if x["kind"] not in ("page_removed", "page_added", "page_reordered")]
        want = {x["key"] for x in labelled if x["key"] in FIELD_TYPES or x["key"] == "narrative"}
        # F is expected to catch field edits and narrative-entity edits. Wording-only narrative
        # edits belong to N (Phase 12), notes over a field to V (Phase 14, D46).
        f_relevant = v["group"] in ("field", "narrative") and v["tamper_class"] not in NO_F_CHANGE
        if v["tamper_class"] == "N_SENTENCE_ADD_ENTITY" or v["tamper_class"] == "N_SENTENCE_REMOVE_ENTITY" \
                or v["tamper_class"].startswith("N_ENTITY") or v["tamper_class"] == "E_ROLE_SWAP":
            want = {"narrative"} | (want - {"narrative"} if v["tamper_class"] == "E_ROLE_SWAP" else set())
        if want and f_relevant:
            c["expected_caught"] += bool(want & keys)
            c["expected_n"] += 1
            if not (want & keys) and len(examples) < 40:
                examples.append({"version": v["version_id"], "class": v["tamper_class"], "want": sorted(want),
                                 "got": [x.as_dict() for x in ch]})
        if v["tamper_class"] in NO_F_CHANGE:
            c["false_f_change"] += bool(ch)
            if ch and v["group"] == "format":
                trap_fails.append({"version": v["version_id"], "class": v["tamper_class"],
                                   "changes": [x.as_dict() for x in ch]})
        for x in labelled:
            if x["kind"] in ("field_changed", "narrative_entity_changed") and one_char(x["old"], x["new"]) and f_relevant:
                hit = x["key"] in keys
                per_class["_single_character_edits"]["n"] += 1
                per_class["_single_character_edits"]["caught"] += hit
                if not hit:
                    digit_misses.append({"version": v["version_id"], "class": v["tamper_class"], "key": x["key"],
                                         "old": x["old"], "new": x["new"]})

    # 3. injected traps on the base documents
    rng = random.Random(20261026)
    inj = Counter()
    inj_fail = []
    for vid in base_of.values():
        v = next(x for x in versions if x["version_id"] == vid)
        pages = pdf_pages(DATA / v["files"]["digital"])
        rec = recs[vid]
        f = rng.choice([e for e in rec["fields"] if e["parsed"] and e["boxes"]])
        for kind in ("zero_width", "homoglyph"):
            mod = _inject(pages, f, kind, rng)
            if mod is None:
                inj[kind + "_skipped"] += 1
                continue
            r2 = extract(mod, KEY, v["doc_type"])
            ch = compare(rec, r2)
            flags = set(r2["flags"])
            if kind == "zero_width":
                ok = not ch and "zero_width_removed" in flags
            else:
                ok = "homoglyph" in flags  # flagged every time; it changes F only inside a value
                inj["homoglyph_changed"] += bool(ch)
            inj[kind + "_n"] += 1
            inj[kind + "_ok"] += ok
            if not ok:
                inj_fail.append({"version": vid, "kind": kind, "field": f["field"], "changes": [x.as_dict() for x in ch],
                                 "flags": sorted(flags)})
    acc_all = sum(c["ok"] for c in acc.values()) / max(1, sum(c["n"] for c in acc.values()))
    return {"split": split, "bases": len(bases), "versions": len(versions),
            "extraction": {"all": round(acc_all, 4),
                           "by_field": {k: {"n": c["n"], "exact": round(c["ok"] / c["n"], 4), "extra": c["extra"]}
                                        for k, c in sorted(acc.items())},
                           "misses_sample": misses},
            "classes": {k: dict(c) for k, c in sorted(per_class.items())},
            "trap_failures": trap_fails[:40], "trap_failures_n": len(trap_fails),
            "single_character_misses": digit_misses[:40], "single_character_misses_n": len(digit_misses),
            "missed_change_examples": examples, "injected": dict(inj), "injected_failures": inj_fail[:20]}


def _inject(pages: list[Page], field: dict[str, Any], kind: str, rng: random.Random) -> list[Page] | None:
    """Copy of the pages with one word of `field` changed."""
    page_no, *box = field["boxes"][0]
    target = None
    for p in pages:
        if p.number != page_no:
            continue
        for i, w in enumerate(p.words):
            if [round(c, 1) for c in w.display] == box:
                target = (p, i, w)
    if target is None:
        return None
    p, i, w = target
    if kind == "zero_width":
        if len(w.text) < 2:
            return None
        k = rng.randrange(1, len(w.text))
        text = w.text[:k] + "​" + w.text[k:]
    else:
        swap = {"a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "A": "А",
                "B": "В", "E": "Е", "H": "Н", "K": "К", "M": "М", "O": "О",
                "P": "Р", "T": "Т", "X": "Х", "Z": "З",
                "0": "О", "3": "З"}  # look-alike digits: Cyrillic O for zero, Ze for three
        spots = [k for k, ch in enumerate(w.text) if ch in swap]
        if not spots:
            return None
        k = rng.choice(spots)
        text = w.text[:k] + swap[w.text[k]] + w.text[k + 1:]
    out = []
    for q in pages:
        words = list(q.words)
        if q is p:
            words[i] = replace(w, text=text)
        out.append(Page(q.number, words))
    return out


def ocr_run(group: str, run: str) -> dict[str, Any]:
    """Extraction accuracy on Phase 6 OCR pages (only fields printed on that page are scored)."""
    versions = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    sample = {(s["sample_id"], s["page"]): s for s in
              json.loads((ROOT / "analysis/ocr/sample.json").read_text(encoding="utf-8"))["groups"][group]}
    acc: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    misses = []
    for line in gzip.open(ROOT / f"analysis/ocr/results/{group}/{run}.jsonl.gz", "rt", encoding="utf-8"):
        r = json.loads(line)
        if "meta" in r or not r["ok"]:
            continue
        it = sample[(r["sample_id"], r["page"])]
        v = versions[it["version_id"]]
        if v["group"] in NO_ACCURACY_GROUPS:
            continue
        clean = got(extract(pdf_pages(DATA / it["digital_pdf"]), KEY, v["doc_type"]))
        res = dict(r["result"])
        res["page"] = 1
        hyp = got(extract(pages_from_ocr({"pages": [res]}), KEY, v["doc_type"]))
        boxes = json.loads((DATA / "base_docs" / f"{v['original_id']}.json").read_text(encoding="utf-8"))["boxes"]
        on_page = {k.split("[")[0] for k, bs in boxes.items() if any(b[0] == it["page"] for b in bs)}
        for key, val in v["variant"]["fields"].items():
            if key not in on_page or any(x.startswith(key) for x in v["variant"]["redacted"]):
                continue
            exp = expected(key, val)
            have = hyp.get(key, [])
            for i, e in enumerate(exp):
                ok = i < len(have) and have[i] == e
                for cap in (r["capture"], "all"):
                    acc[(cap, key)]["n"] += 1
                    acc[(cap, key)]["ok"] += ok
                    if v["group"] not in NO_TEXT_LAYER:  # blurred versions have no text layer to compare with
                        acc[(cap, key)]["clean_n"] += 1
                        acc[(cap, key)]["clean_ok"] += i < len(clean.get(key, [])) and clean[key][i] == e
                if not ok and len(misses) < 80:
                    misses.append({"sample": r["sample_id"], "page": r["page"], "field": key, "expected": e,
                                   "got": have[i] if i < len(have) else None})
    caps = sorted({c for c, _ in acc})
    out: dict[str, Any] = {"group": group, "run": run, "by_capture": {}}
    for cap in caps:
        items = {k: c for (cp, k), c in acc.items() if cp == cap}
        n = sum(c["n"] for c in items.values())
        out["by_capture"][cap] = {"n": n, "exact": round(sum(c["ok"] for c in items.values()) / max(1, n), 4),
                                  "same_pages_clean_text": round(sum(c["clean_ok"] for c in items.values())
                                                                 / max(1, sum(c["clean_n"] for c in items.values())), 4),
                                  "by_field": {k: {"n": c["n"], "exact": round(c["ok"] / c["n"], 4)}
                                               for k, c in sorted(items.items())}}
    out["misses_sample"] = misses
    return out


def pairs_run(group: str, run: str) -> dict[str, Any]:
    """Whole documents read by OCR (make_pairs.py sample): every version against its base, per capture.

    Reports the equivalence traps that gave no change, the single-character edits that were
    caught, extraction accuracy, and the lowest word confidence of each falsely changed field
    (an input for the confidence threshold of Phase 8)."""
    pairs = json.loads((HERE / f"{group}.json").read_text(encoding="utf-8"))
    labels = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    pages: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    failed = Counter()
    for line in gzip.open(HERE / "ocr" / group / f"{run}.jsonl.gz", "rt", encoding="utf-8"):
        r = json.loads(line)
        if "meta" in r:
            continue
        vid = r["sample_id"].rsplit("-", 1)[0]
        if not r["ok"]:
            failed[r["capture"]] += 1
            continue
        pages[(vid, r["capture"])].append(r["result"])
    recs = {k: extract(pages_from_ocr({"pages": sorted(v, key=lambda p: p["page"])}), KEY, labels[k[0]]["doc_type"])
            for k, v in pages.items()}
    roles = {it["version_id"]: (it["role"], it["original_id"], it["tamper_class"]) for it in pairs["items"]}
    base = {b: next(v for v, (role, o, _) in roles.items() if role == "base" and o == b) for b in pairs["bases"]}
    out: dict[str, Any] = {"group": group, "run": run, "page_failures": dict(failed), "by_capture": {}}
    for cap in ("digital", "scan_sim", "photo_sim"):
        c, trap_changes, misses, low_conf = Counter(), [], [], []
        acc = Counter()
        for vid, (role, orig, cls) in sorted(roles.items()):
            if (vid, cap) not in recs:
                continue
            g = got(recs[(vid, cap)])
            v = labels[vid]
            for key, val in v["variant"]["fields"].items():
                for i, e in enumerate(expected(key, val)):
                    acc["n"] += 1
                    acc["ok"] += i < len(g.get(key, [])) and g[key][i] == e
            if role == "base" or (base[orig], cap) not in recs:
                continue
            ch = compare(recs[(base[orig], cap)], recs[(vid, cap)])
            if role == "trap":
                c["traps"] += 1
                c["traps_no_change"] += not ch
                for x in ch:
                    confs = [f["conf"] for rec in (recs[(base[orig], cap)], recs[(vid, cap)])
                             for f in rec["fields"] if f["field"] == x.key and f["conf"] is not None]
                    low_conf.append(min(confs) if confs else None)
                    trap_changes.append({"version": vid, "class": cls, "key": x.key, "kind": x.kind,
                                         "min_conf": min(confs) if confs else None})
            else:
                keys = {x.key for x in ch}
                for lab in v["changes"]:
                    if lab["kind"] in ("field_changed", "narrative_entity_changed") and one_char(lab["old"], lab["new"]):
                        c["single_char"] += 1
                        hit = lab["key"] in keys
                        c["single_char_caught"] += hit
                        if not hit:
                            misses.append({"version": vid, "class": cls, "key": lab["key"]})
        out["by_capture"][cap] = {**dict(c), "extraction_exact": round(acc["ok"] / max(1, acc["n"]), 4),
                                  "extraction_n": acc["n"], "trap_false_changes": trap_changes,
                                  "single_char_misses": misses}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=("text", "ocr", "pairs"), default="text")
    ap.add_argument("--split", default="val")
    ap.add_argument("--group", default="trainval", help="Phase 6 sample group (source ocr)")
    ap.add_argument("--run", default="ppocrv5_mobile__clean__side2000")
    ap.add_argument("--limit-bases", type=int, default=None)
    ap.add_argument("--out", type=Path, default=HERE / "results")
    a = ap.parse_args()
    if a.source == "text":
        res = text_run(a.split, a.limit_bases)
        name = f"text_{a.split}" + (f"_first{a.limit_bases}" if a.limit_bases else "")
    elif a.source == "pairs":
        res = pairs_run(a.group, a.run)
        name = f"{a.group}_{a.run}"
    else:
        res = ocr_run(a.group, a.run)
        name = f"ocr_{a.group}_{a.run}"
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{name}.json").write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
    if a.source == "text":
        print(f"{name}: extraction {res['extraction']['all']}  traps failed {res['trap_failures_n']}  "
              f"single-char missed {res['single_character_misses_n']} of "
              f"{res['classes'].get('_single_character_edits', {}).get('n', 0)}  injected {res['injected']}")
        weak = {k: v for k, v in res["extraction"]["by_field"].items() if v["exact"] < 1}
        print("fields below 1.0:", weak)
        for k, c in res["classes"].items():
            print(f"  {k:28s} {c}")
    elif a.source == "pairs":
        for cap, c in res["by_capture"].items():
            print(f"{cap:10s} traps {c.get('traps_no_change', 0)}/{c.get('traps', 0)} with no change, "
                  f"single-char {c.get('single_char_caught', 0)}/{c.get('single_char', 0)} caught, "
                  f"extraction {c['extraction_exact']} (n={c['extraction_n']})")
    else:
        for cap, c in res["by_capture"].items():
            print(f"{cap:10s} n={c['n']} exact={c['exact']} (clean text on the same pages {c['same_pages_clean_text']})")


if __name__ == "__main__":
    main()
