"""Field extraction with and without the field tagger on val (Phase 13).

On the Phase 8 val sample (the same 501 copies as Phases 8, 11 and 12), from the stored OCR:
1. extraction accuracy (the Phase 7 measure: an extracted value equals the label's canonical
   value), rules alone and rules with the tagger, per capture;
2. what the tagger did: values added (right or wrong against the labels) and conflicts (was
   the rule value right or wrong);
3. verify v1 (app/verify/rules.py at min_conf 0.80) with and without the tagger: Tampered
   caught, false alarm and Inconclusive on Equivalent copies.

The tagger's settings (the lowest run probability used, and how an added value's confidence is
set) are chosen on these val copies: the highest extraction accuracy among the settings that
neither raise the false alarm on Equivalent copies nor lower Tampered caught, in any capture,
compared with the rules alone. With no such setting, the tagger is not used (the card's
fallback).

    .venv-eval/Scripts/python -m ml.train.field_tagger.evaluate --run data/models/field_tagger/<run>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.legalhash.fields import extract, pages_from_ocr
from app.legalhash.normalize import match_form
from app.legalhash.ocr_config import LOW_QUALITY
from app.legalhash.tagger import FieldTagger
from app.verify.rules import decide
from ml.eval.baselines.data import dataset_info, load_ocr, load_set
from ml.eval.baselines.run import git_commit
from ml.eval.metrics import rate

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "analysis" / "fields"))
from evaluate_fields import expected  # noqa: E402

DATA = ROOT / "dataset_v3"
KEY = b"phase13-evaluation-key-not-a-secret!"
NO_ACCURACY_GROUPS = {"redaction", "page", "annotation", "blur"}  # as in Phase 7
CAPTURES = ("digital", "scan_sim", "photo_sim")
GRID = [(p, m) for m in ("min", "ocr") for p in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)]


class CachedTagger:
    """The same tags for the same words, computed once (a sweep re-uses every page)."""

    def __init__(self, tagger: FieldTagger) -> None:
        self.tagger = tagger
        self.meta = tagger.meta
        self.cache: dict[tuple[str, ...], tuple[list[str], list[float]]] = {}

    def tag(self, words: list[str]) -> tuple[list[str], list[float]]:
        k = tuple(words)
        if k not in self.cache:
            self.cache[k] = self.tagger.tag(words)
        return self.cache[k]


def got(rec: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for f in rec["fields"]:
        out[f["field"]].append((f["index"], match_form(f["field"], f["value"])))
    return {k: [v for _, v in sorted(x)] for k, x in out.items()}


def accuracy(rec: dict[str, Any], fields: dict[str, Any]) -> tuple[int, int]:
    g = got(rec)
    ok = n = 0
    for key, val in fields.items():
        for i, e in enumerate(expected(key, val)):
            n += 1
            ok += i < len(g.get(key, [])) and g[key][i] == e
    return ok, n


class Bench:
    def __init__(self) -> None:
        self.copies, self.originals = load_set("val_sample")
        self.ocr = load_ocr("val")
        self.labels = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
        self.red = json.loads((ROOT / "analysis" / "verify" / "redaction_val.json").read_text(encoding="utf-8"))
        self.pages = {c.copy_id: pages_from_ocr({"pages": self.ocr[c.copy_id]}) for c in self.copies}
        self.low = {c.copy_id: frozenset(p["page"] for p in self.ocr[c.copy_id] if p["quality"] == LOW_QUALITY)
                    for c in self.copies}
        self.identical = {c.copy_id: c.capture == "digital" and self._sha(c) == self._sha(self.originals[c.original_id])
                          for c in self.copies}

    @staticmethod
    def _sha(c: Any) -> str:
        return hashlib.sha256(b"".join((DATA / f).read_bytes() for f in c.files)).hexdigest()

    def records(self, tagger: Any = None, settings: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
        return {c.copy_id: extract(self.pages[c.copy_id], KEY, c.doc_type, tagger, settings) for c in self.copies}

    def measure(self, recs: dict[str, dict[str, Any]]) -> dict[str, Any]:
        cells: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        actions: dict[str, Counter[str]] = defaultdict(Counter)
        for c in self.copies:
            v = self.labels[c.version_id]
            if v["group"] in NO_ACCURACY_GROUPS:
                continue
            ok, n = accuracy(recs[c.copy_id], v["variant"]["fields"])
            for k in ("all", c.capture):
                cells[k][0] += ok
                cells[k][1] += n
            exp = {k: set(expected(k, val)) for k, val in v["variant"]["fields"].items()}
            for e in recs[c.copy_id]["fields"]:
                right = match_form(e["field"], e["value"]) in exp.get(e["field"], set())
                if "tagger" in e["flags"]:
                    actions[c.capture]["added_right" if right else "added_wrong"] += 1
                if "tagger_conflict" in e["flags"]:
                    actions[c.capture]["conflict_rule_was_right" if right else "conflict_rule_was_wrong"] += 1
        verify: dict[str, Any] = {}
        for cap in CAPTURES:
            conf: Counter[tuple[str, str]] = Counter()
            for c in self.copies:
                if c.capture != cap:
                    continue
                o = self.originals[c.original_id]
                if self.identical[c.copy_id]:
                    verdict = "Identical"
                elif c.copy_id in self.red and any(n > 0 for n in self.red[c.copy_id]["pages"].values()):
                    verdict = "Not supported"
                else:
                    verdict = decide(recs[o.copy_id], recs[c.copy_id], original_pages=o.pages, candidate_pages=c.pages,
                                     min_conf=0.8, original_low_pages=self.low[o.copy_id],
                                     candidate_low_pages=self.low[c.copy_id]).verdict
                conf[(c.expected, verdict)] += 1
            n_t = sum(v for (e, _), v in conf.items() if e == "Tampered")
            n_e = sum(v for (e, _), v in conf.items() if e == "Equivalent")
            verify[cap] = {"tampered_caught": rate(conf[("Tampered", "Tampered")], n_t),
                           "false_alarm_on_equivalent": rate(conf[("Equivalent", "Tampered")], n_e),
                           "inconclusive_on_equivalent": rate(conf[("Equivalent", "Inconclusive")], n_e)}
        return {"extraction": {k: rate(*cells[k]) for k in ("all", *CAPTURES)},
                "tagger_actions": {k: dict(v) for k, v in sorted(actions.items())}, "verify": verify}


def safe(base: dict[str, Any], m: dict[str, Any]) -> bool:
    for cap in CAPTURES:
        b, x = base["verify"][cap], m["verify"][cap]
        if x["false_alarm_on_equivalent"]["k"] > b["false_alarm_on_equivalent"]["k"]:
            return False
        if x["tampered_caught"]["k"] < b["tampered_caught"]["k"]:
            return False
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--run", type=Path, required=True)
    a = ap.parse_args(argv)
    tagger = CachedTagger(FieldTagger.load(a.run))
    bench = Bench()
    base = bench.measure(bench.records())
    sweep = []
    for min_prob, mode in GRID:
        settings = {"min_prob": min_prob, "conf_mode": mode}
        m = bench.measure(bench.records(tagger, settings))
        sweep.append({"settings": settings, **m, "safe": safe(base, m)})
        ex = m["extraction"]["all"]
        print(f"min_prob {min_prob} conf {mode}: extraction {ex['value']} ({ex['k']}/{ex['n']}) safe {sweep[-1]['safe']} "
              f"actions {m['tagger_actions'].get('photo_sim', {})}", flush=True)
    ok = [s for s in sweep if s["safe"] and s["extraction"]["all"]["k"] > base["extraction"]["all"]["k"]]
    chosen = max(ok, key=lambda s: (s["extraction"]["all"]["k"], s["settings"]["min_prob"])) if ok else None
    report = {"made": datetime.now(UTC).isoformat(timespec="seconds"), "git_commit": git_commit(), **dataset_info(),
              "set": "val_sample", "tagger": tagger.meta["onnx"]["fp32"]["sha256"], "rules": base,
              "chosen": chosen, "sweep": sweep}
    out = ROOT / "analysis" / "field_tagger" / "results" / f"{a.run.name}_val_sample.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("rules", {k: v["value"] for k, v in base["extraction"].items()})
    if chosen is None:
        print("no setting improves extraction without hurting verify: the tagger is not used (card fallback)")
    else:
        print("chosen", chosen["settings"], {k: v["value"] for k, v in chosen["extraction"].items()},
              chosen["tagger_actions"])
        for cap in CAPTURES:
            b, x = base["verify"][cap], chosen["verify"][cap]
            print(f"  {cap}: Tampered {b['tampered_caught']['value']} -> {x['tampered_caught']['value']}, false alarm "
                  f"{b['false_alarm_on_equivalent']['value']} -> {x['false_alarm_on_equivalent']['value']}, Inconclusive "
                  f"{b['inconclusive_on_equivalent']['value']} -> {x['inconclusive_on_equivalent']['value']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
