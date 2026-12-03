"""The full Legal Hash on val: joint thresholds and the ablation (Phase 15).

    python -m ml.eval.legal_hash.run measure-v      # visual measures for every copy of the val sample
    python -m ml.eval.legal_hash.run evaluate

On the Phase 8 val sample (501 copies, the set every earlier phase used), each part is computed
the way the worker computes it, from the stored OCR and the dataset images:
- F: field and entity fingerprints and the verify v1 rules (`app/verify/rules.py`), with or
  without the field tagger (Phase 13 settings);
- N: the narrative hash (shipped ONNX file, Phase 12) with the negation and word-swap checks;
- V: the visual check (Phase 14 thresholds).
`app/legalhash/verdict.py` combines them. Identical (same bytes) and Not supported (a redaction
box, Phase 8 detector results) come first, as in the worker.

Joint thresholds, chosen on these val copies: min_conf (F) x t_n (N) x whether a visual change
on a photo is Tampered or a warning x tagger on or off. Rule: the highest balanced accuracy over
all captures (mean of Tampered recall and 1 minus the false alarm on Equivalent copies); ties go
to the lower false alarm, then the lower Inconclusive rate. A first rule (no more false alarms
than verify v1 in any capture) was met by no setting; each row records whether it would be. The ablation reports F
only, N only, V only, F+N, F+V and F+N+V at the chosen thresholds. Test stays for Phase 27.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.legalhash.fields import extract, pages_from_ocr
from app.legalhash.narrative import load_lexicon, narrative_view
from app.legalhash.narrative_model import NarrativeModel
from app.legalhash.ocr_config import LOW_QUALITY
from app.legalhash.tagger import FieldTagger
from app.legalhash.verdict import Combined, combine, narrative_changes, visual_unsure
from app.legalhash.visual import change_items, decide_page
from app.verify.rules import decide
from ml.eval.baselines.data import SETS, TEST_SETS, dataset_info, load_ocr, load_set, ocr_seconds, split_of
from ml.eval.baselines.run import git_commit
from ml.eval.metrics import Outcome, _quantile, by_condition, rate
from ml.eval.visual.run import _job as v_job
from ml.eval.visual.run import _load as v_load
from ml.train.field_tagger.evaluate import CachedTagger

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "dataset_v3"
OUT = ROOT / "analysis" / "legal_hash"
MODELS = ROOT / "data" / "models"
KEY = b"phase15-evaluation-key-not-a-secret!"
CAPTURES = ("digital", "scan_sim", "photo_sim")
GRID = list(itertools.product((0.7, 0.8, 0.9), (0.04, 0.05078125, 0.0625, 0.08), ("tampered", "warning"), (False, True)))
TAGGER_SETTINGS = {"min_prob": 0.3, "conf_mode": "min"}


def _timed_job(job: Any) -> dict[str, Any]:
    t = time.perf_counter()
    r = v_job(job)
    r["wall_s"] = round(time.perf_counter() - t, 4)
    return r


def measure_v(workers: int, set_name: str = "val_sample") -> int:
    copies, originals = load_set(set_name)
    versions = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    done: dict[tuple[str, str], Any] = {}
    todo = [(versions[c.version_id], versions[originals[c.original_id].version_id], c.capture) for c in copies
            if (c.version_id, c.capture) not in done]
    with ProcessPoolExecutor(workers) as ex:
        for r in ex.map(_timed_job, todo, chunksize=2):
            done[(r["version_id"], r["capture"])] = r
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / f"v_measures_{set_name}.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for c in copies:
            f.write(json.dumps(done[(c.version_id, c.capture)]) + "\n")
    print(json.dumps({"copies": len(copies), "measured_now": len(todo)}))
    return 0


class Parts:
    """Every part of every copy, computed once; `verdict` combines them for one setting."""

    def __init__(self, set_name: str = "val_sample") -> None:
        self.set_name = set_name
        self.copies, self.originals = load_set(set_name)
        split = split_of(set_name)
        ocr = load_ocr(split)
        self.ocr = ocr
        self.red = json.loads((ROOT / "analysis" / "verify" / f"redaction_{split}.json").read_text(encoding="utf-8"))
        self.pages = {c.copy_id: pages_from_ocr({"pages": ocr[c.copy_id]}) for c in self.copies}
        self.sizes = {c.copy_id: {p["page"]: (p["width"], p["height"]) for p in ocr[c.copy_id]} for c in self.copies}
        self.low = {c.copy_id: frozenset(p["page"] for p in ocr[c.copy_id] if p["quality"] == LOW_QUALITY)
                    for c in self.copies}
        sha = lambda c: hashlib.sha256(b"".join((DATA / f).read_bytes() for f in c.files)).hexdigest()  # noqa: E731
        self.identical = {c.copy_id: c.capture == "digital" and sha(c) == sha(self.originals[c.original_id])
                          for c in self.copies}
        self.redacted = {c.copy_id: c.copy_id in self.red and any(n > 0 for n in self.red[c.copy_id]["pages"].values())
                         for c in self.copies}
        tagger = CachedTagger(FieldTagger.load(MODELS / "field_tagger" / "muril_v1"))
        self.fmap = {False: {c.copy_id: extract(self.pages[c.copy_id], KEY, c.doc_type) for c in self.copies},
                     True: {c.copy_id: extract(self.pages[c.copy_id], KEY, c.doc_type, tagger, TAGGER_SETTINGS)
                            for c in self.copies}}
        self.nm = NarrativeModel.load(MODELS / "narrative_hash" / "muril_v1")
        self.lexicon = load_lexicon(MODELS / "narrative_hash" / "muril_v1" / "vocab.txt")
        self.view = {c.copy_id: narrative_view(self.pages[c.copy_id], KEY, c.doc_type) for c in self.copies}
        self._bits: dict[str, str] = {}
        recs = [json.loads(x) for x in (OUT / f"v_measures_{set_name}.jsonl").read_text(encoding="utf-8").splitlines()]
        self.vm = {(r["version_id"], r["capture"]): v_load(r) for r in recs}
        self.v_seconds = {(r["version_id"], r["capture"]): r.get("wall_s") for r in recs}
        self.n_cache: dict[tuple[str, float], tuple[list[Any], list[Any]]] = {}

    def bits(self, texts: list[str]) -> list[str]:
        new = [t for t in texts if t not in self._bits]
        if new:
            self._bits.update(zip(new, self.nm.bits(new), strict=True))
        return [self._bits[t] for t in texts]

    def n_part(self, c: Any, t_n: float) -> tuple[list[Any], list[Any]]:
        k = (c.copy_id, t_n)
        if k not in self.n_cache:
            o = self.originals[c.original_id]
            ch, un, _ = narrative_changes(self.view[o.copy_id], self.view[c.copy_id], self.bits, t_n, self.lexicon)
            self.n_cache[k] = (ch, un)
        return self.n_cache[k]

    def v_part(self, c: Any) -> tuple[list[Any], list[Any]]:
        res = [decide_page(m) for m in self.vm[(c.version_id, c.capture)]]
        o = self.originals[c.original_id]
        sizes_o = {p: s for p, s in self.sizes[o.copy_id].items()}
        sizes_c = {p: s for p, s in self.sizes[c.copy_id].items()}
        pages = {r.page for r in res}
        sizes_o.update({p: (1000, 1414) for p in pages if p not in sizes_o})
        sizes_c.update({p: (1000, 1414) for p in pages if p not in sizes_c})
        return change_items(res, sizes_o, sizes_c), visual_unsure(res)

    def verdict(self, c: Any, min_conf: float, t_n: float, v_mode: str, tagger: bool, parts: str) -> str:
        return self.combined(c, min_conf, t_n, v_mode, tagger, parts).verdict

    def combined(self, c: Any, min_conf: float, t_n: float, v_mode: str, tagger: bool, parts: str) -> Combined:
        if self.identical[c.copy_id]:
            return Combined("Identical", "None")
        if self.redacted[c.copy_id]:
            return Combined("Not supported", "None")
        o = self.originals[c.original_id]
        f_ch: list[Any] = []
        f_un: list[Any] = []
        if "F" in parts:
            out = decide(self.fmap[tagger][o.copy_id], self.fmap[tagger][c.copy_id], original_pages=o.pages,
                         candidate_pages=c.pages, min_conf=min_conf, original_low_pages=self.low[o.copy_id],
                         candidate_low_pages=self.low[c.copy_id])
            f_ch, f_un = out.changes, out.could_not_verify
        n_ch, n_un = self.n_part(c, t_n) if "N" in parts else ([], [])
        v_ch, v_un = self.v_part(c) if "V" in parts else ([], [])
        return combine(f_ch, f_un, n_changes=n_ch, n_unsure=n_un, v_changes=v_ch, v_unsure=v_un,
                       photo=c.capture == "photo_sim", v_photo_mode=v_mode)

    def outcomes(self, *setting: Any, parts: str = "FNV") -> list[Outcome]:
        out = []
        for c in self.copies:
            v = self.verdict(c, *setting, parts=parts)
            out.append(Outcome(c.copy_id, c.expected, c.severity, v, (c.capture,)))
        return out


def _rate(m: dict[str, Any], key: str) -> float:
    return m[key]["value"] or 0.0


def evaluate() -> int:
    parts = Parts()
    base = by_condition(parts.outcomes(0.8, 0.05078125, "tampered", False, parts="F"))
    rows = []
    for setting in GRID:
        m = by_condition(parts.outcomes(*setting))
        ok = all(m[cap]["false_alarm_on_equivalent"]["k"] <= base[cap]["false_alarm_on_equivalent"]["k"] for cap in CAPTURES)
        rows.append({"min_conf": setting[0], "t_n": setting[1], "v_photo_mode": setting[2], "tagger": setting[3],
                     "ok": ok, "recall": _rate(m["all"], "tampered_recall"),
                     "false_alarm": _rate(m["all"], "false_alarm_on_equivalent"),
                     "inconclusive_on_equivalent": _rate(m["all"], "inconclusive_on_equivalent")})
        print(json.dumps(rows[-1]), flush=True)
    best = max(rows, key=lambda r: (round((r["recall"] + 1 - r["false_alarm"]) / 2, 9), -r["false_alarm"],
                                    -r["inconclusive_on_equivalent"]))
    lowest_fa = min(rows, key=lambda r: (r["false_alarm"], -r["recall"]))
    setting = (best["min_conf"], best["t_n"], best["v_photo_mode"], best["tagger"])
    ablation = {}
    for name in ("F", "N", "V", "FN", "FV", "FNV"):
        ablation[name] = by_condition(parts.outcomes(*setting, parts=name))
    ablation["FNV_with_tagger" if not setting[3] else "FNV_without_tagger"] = by_condition(
        parts.outcomes(setting[0], setting[1], setting[2], not setting[3]))
    report = {"made": datetime.now(UTC).isoformat(timespec="seconds"), "git_commit": git_commit(), **dataset_info(),
              "set": "val_sample", "copies": len(parts.copies), "verify_v1": base, "grid": rows, "chosen": best,
              "lowest_false_alarm": lowest_fa,
              "ablation": ablation,
              "models": {"narrative_hash": parts.nm.meta["onnx"]["fp32"]["sha256"]}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results_val_sample.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("chosen", best)
    for name, m in ablation.items():
        print(f"{name:20}", {cap: (m[cap]["tampered_recall"]["value"], m[cap]["false_alarm_on_equivalent"]["value"],
                                    m[cap]["inconclusive_on_equivalent"]["value"]) for cap in ("all", *CAPTURES)})
    return 0


def frozen_setting() -> tuple[tuple[float, float, str, bool], dict[str, Any]]:
    """The joint setting from the SIGNED registry (signature and model files are checked). Nothing
    here is chosen from test copies (D119, D132)."""
    from app.legalhash.registry import REGISTRY_FILE, SIGNATURE_FILE
    from app.legalhash.runtime import load_runtime

    rt = load_runtime(str(MODELS))
    cfg = rt.config
    setting = (cfg["f"]["min_conf"], cfg["n"]["t_n"], cfg["v"]["photo_mode"], bool(cfg["f"]["tagger"]))
    info = {"registry_sha256": hashlib.sha256(REGISTRY_FILE.read_bytes()).hexdigest(),
            "registry_signature_sha256": hashlib.sha256(SIGNATURE_FILE.read_bytes()).hexdigest(),
            "registry_version": rt.registry.version, "config": cfg, "models": rt.versions()["models"],
            "setting": {"min_conf": setting[0], "t_n": setting[1], "v_photo_mode": setting[2], "tagger": setting[3]}}
    return setting, info


def localisation(parts: Parts, setting: tuple[Any, ...], labels: dict[str, Any]) -> dict[str, Any]:
    """Of the labelled changed fields of each copy that was called Tampered, the share that appear
    in the change list (field changes only, as in verify v1, `analysis/verify/evaluate_verify.py`)."""
    tot: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for c in parts.copies:
        if c.expected != "Tampered":
            continue
        out = parts.combined(c, *setting, parts="FNV")
        if out.verdict != "Tampered":
            continue
        keys = {ch["key"] for ch in out.changes}
        labelled = {ch["key"] for ch in labels[c.version_id]["changes"] if ch["kind"] == "field_changed"}
        for k in ("all", c.capture):
            tot[k][0] += len(labelled & keys)
            tot[k][1] += len(labelled)
    return {k: rate(h, n) for k, (h, n) in sorted(tot.items())}


def breakdown(parts: Parts, setting: tuple[Any, ...], attr: str) -> dict[str, Any]:
    """Verdict counts by label for each value of a copy attribute (group or tamper class)."""
    rows: dict[str, dict[str, Any]] = {}
    for c in parts.copies:
        v = parts.verdict(c, *setting, parts="FNV")
        r = rows.setdefault(getattr(c, attr), {"conf": Counter(), "by_capture": defaultdict(Counter)})
        r["conf"][(c.expected, v)] += 1
        r["by_capture"][c.capture][(c.expected, v)] += 1
    out = {}
    for k, r in sorted(rows.items()):
        flat = {f"{e} -> {g}": n for (e, g), n in sorted(r["conf"].items())}
        t = sum(n for (e, _), n in r["conf"].items() if e == "Tampered")
        hit = r["conf"][("Tampered", "Tampered")]
        out[k] = {"confusion": flat, "tampered_caught": rate(hit, t) if t else None,
                  "by_capture": {cap: {f"{e} -> {g}": n for (e, g), n in sorted(cc.items())}
                                 for cap, cc in sorted(r["by_capture"].items())}}
    return out


def time_copies(parts: Parts, setting: tuple[Any, ...]) -> dict[str, Any]:
    """Time of the candidate-side work for every copy, one worker, nothing cached: the field tagger
    and the F fields, the narrative bits (of both sides, so a little more than the real system,
    which stores the original's), the comparison, and the visual measure (from `measure-v`)."""
    min_conf, t_n, v_mode, use_tagger = setting
    tagger = FieldTagger.load(MODELS / "field_tagger" / "muril_v1") if use_tagger else None
    rows = []
    for c in parts.copies:
        if parts.identical[c.copy_id] or parts.redacted[c.copy_id]:
            continue  # decided by the file hash or the redaction check, before any of this
        o = parts.originals[c.original_id]
        t = time.perf_counter()
        fm = extract(parts.pages[c.copy_id], KEY, c.doc_type, tagger, TAGGER_SETTINGS if tagger else None)
        out = decide(parts.fmap[use_tagger][o.copy_id], fm, original_pages=o.pages, candidate_pages=c.pages,
                     min_conf=min_conf, original_low_pages=parts.low[o.copy_id], candidate_low_pages=parts.low[c.copy_id])
        view = narrative_view(parts.pages[c.copy_id], KEY, c.doc_type)
        n_ch, n_un, _ = narrative_changes(parts.view[o.copy_id], view, parts.nm.bits, t_n, parts.lexicon)
        compute = time.perf_counter() - t
        v_s = parts.v_seconds[(c.version_id, c.capture)] or 0.0
        combine(out.changes, out.could_not_verify, n_changes=n_ch, n_unsure=n_un, photo=c.capture == "photo_sim",
                v_photo_mode=v_mode)
        rows.append({"copy_id": c.copy_id, "capture": c.capture, "pages": c.pages, "fn_s": compute, "v_s": v_s,
                     "ocr_s": ocr_seconds(parts.ocr[c.copy_id])})

    def stats(key: str, rs: list[dict[str, Any]]) -> dict[str, Any]:
        xs = sorted((r["fn_s"] + r["v_s"] + (r["ocr_s"] if key == "with_ocr" else 0.0)) / r["pages"] for r in rs)
        return {"n_copies": len(xs), "median_s_per_page": round(_quantile(xs, 0.5), 4),
                "p95_s_per_page": round(_quantile(xs, 0.95), 4)}

    out_stats = {}
    for cap in ("all", *CAPTURES):
        rs = [r for r in rows if cap == "all" or r["capture"] == cap]
        out_stats[cap] = {"compute_without_ocr": stats("no_ocr", rs), "with_stored_ocr_time": stats("with_ocr", rs)}
    return {"note": "one worker on the host laptop CPU, tagger and narrative model not cached; OCR time is the stored "
                    "time of the OCR run in the worker container (2 CPUs, three runs in parallel)", "stats": out_stats}


def final(set_name: str, phase27: bool, timing: bool) -> int:
    """The full Legal Hash at the frozen setting, ablation, per capture and tamper type, localisation."""
    if set_name in TEST_SETS and not phase27:
        print(f"{set_name} stays untouched until Phase 27 (D119); add --phase27 only for that final run")
        return 2
    setting, frozen = frozen_setting()
    parts = Parts(set_name)
    labels = {v["version_id"]: v for v in json.loads((DATA / "labels.json").read_text(encoding="utf-8"))["versions"]}
    ablation = {name: by_condition(parts.outcomes(*setting, parts=name)) for name in ("F", "N", "V", "FN", "FV", "FNV")}
    report: dict[str, Any] = {
        "made": datetime.now(UTC).isoformat(timespec="seconds"), "git_commit": git_commit(), **dataset_info(),
        "set": set_name, "copies": len(parts.copies), "frozen": frozen, "ablation": ablation,
        "overall": ablation["FNV"], "by_group": breakdown(parts, setting, "group"),
        "by_tamper_class": breakdown(parts, setting, "tamper_class"),
        "field_localisation": localisation(parts, setting, labels)}
    if timing:
        report["latency"] = time_copies(parts, setting)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"final_{set_name}.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8", newline="\n")
    for name, m in ablation.items():
        print(f"{name:4}", {cap: (m[cap]["tampered_recall"]["value"], m[cap]["false_alarm_on_equivalent"]["value"],
                                   m[cap]["inconclusive_on_equivalent"]["value"]) for cap in ("all", *CAPTURES)})
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("measure-v", "evaluate", "final"))
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--set", dest="set_name", default="val_sample", choices=SETS)
    ap.add_argument("--phase27", action="store_true", help="allow a test set (the one final run)")
    ap.add_argument("--timing", action="store_true", help="final: also time every copy (one worker)")
    a = ap.parse_args(argv)
    if a.set_name in TEST_SETS and not a.phase27:
        print(f"{a.set_name} stays untouched until Phase 27 (D119); add --phase27 only for that final run")
        return 2
    if a.cmd == "evaluate" and a.set_name != "val_sample":
        print("evaluate (the threshold grid) is val only; use final for another set")
        return 2
    if a.cmd == "measure-v":
        return measure_v(a.workers, a.set_name)
    return final(a.set_name, a.phase27, a.timing) if a.cmd == "final" else evaluate()


if __name__ == "__main__":
    raise SystemExit(main())
