"""Evaluate narrative change detection on val (Phase 12).

For every copy of the Phase 8 val sample (the set the baselines and verify v1 were measured
on) and its stored original: read both narratives from the stored OCR (full pages, exactly as
the system will), split into windows, encode every window, align the windows in order, and
score the copy by the largest distance of an aligned window pair. A window found on one side
only (a gap) is scored separately.

Labels for this task (narrative only):
- edit: a narrative wording version (negation, modal, word swap, reword, sentence added or
  removed, punctuation); entity-only versions (N_ENTITY_*) are F's job and are reported apart;
- honest: copies labelled Equivalent or Identical.
Metrics: AUC, and recall on edits with false alarm on honest copies at a threshold tuned on
these val copies (balanced, and false alarm at most 5%), per capture and per edit class. The
negation check (deterministic) is reported alone and combined.

The same procedure runs for the trained hash (Hamming on sign bits) and for the plain MuRIL
embedding (cosine, mean-pooled, no training), so the comparison is like for like.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.legalhash.fields import pages_from_ocr
from app.legalhash.narrative import Sentence, align, load_lexicon, narrative_view, negation_flips, windows, word_swaps
from ml.eval.baselines.data import Copy, load_ocr, load_set
from ml.eval.metrics import auc, choose_threshold, rate, sweep

ROOT = Path(__file__).resolve().parents[3]
KEY = b"phase12-evaluation-key-not-a-secret!"
EDITS = ("N_NEGATION", "N_MODAL", "N_SENTENCE_ADD", "N_SENTENCE_REMOVE", "N_SENTENCE_ADD_ENTITY",
         "N_SENTENCE_REMOVE_ENTITY", "N_WORD_SWAP", "N_REWORD", "N_PUNCT")
ENTITY_ONLY = ("N_ENTITY_DATE", "N_ENTITY_TIME", "N_ENTITY_NAME", "N_ENTITY_NUMBER")
GAP = 0.5  # alignment cost of a window found on one side only


def role(c: Copy) -> str:
    if c.tamper_class in EDITS:
        return "edit"
    if c.tamper_class in ENTITY_ONLY:
        return "entity_only"
    if c.expected in ("Equivalent", "Identical"):
        return "honest"
    return "other"


@dataclass
class Views:
    copies: list[Copy]
    originals: dict[str, Copy]
    view: dict[str, list[Sentence] | None]


def load_views(set_name: str = "val_sample") -> Views:
    copies, originals = load_set(set_name)
    ocr = load_ocr(set_name.removesuffix("_sample"))
    view = {c.copy_id: narrative_view(pages_from_ocr({"pages": ocr[c.copy_id]}), KEY, c.doc_type) for c in copies}
    return Views(copies, originals, view)


Encode = Callable[[list[str]], np.ndarray]
Dist = Callable[[np.ndarray, np.ndarray], float]


def hamming_dist(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.mean((a > 0) != (b > 0)))


def cosine_dist(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 1.0
    return float((1.0 - float(np.dot(a, b)) / (na * nb)) / 2.0)


LEXICON_FILE = ROOT / "data" / "models" / "muril-base-cased@afd9f36c7923" / "vocab.txt"


def score_copies(v: Views, encode: Encode, dist: Dist) -> dict[str, dict[str, Any]]:
    """Per copy: matched (largest aligned window distance), gaps, negation flips, word swaps."""
    lexicon = load_lexicon(LEXICON_FILE)
    texts = sorted({w.text for sv in v.view.values() if sv for w in windows(sv)})
    vec = dict(zip(texts, encode(texts), strict=True))
    out: dict[str, dict[str, Any]] = {}
    for c in v.copies:
        a, b = v.view[v.originals[c.original_id].copy_id], v.view[c.copy_id]
        if a is None or b is None:
            out[c.copy_id] = {"matched": None, "gaps": None, "negation": None, "swaps": None}
            continue
        wa, wb = windows(a), windows(b)
        pairs = align(wa, wb, lambda x, y: dist(vec[x.text], vec[y.text]), gap=GAP)
        matched = [p.cost for p in pairs if p.a is not None and p.b is not None]
        out[c.copy_id] = {"matched": max(matched, default=0.0), "gaps": sum(p.a is None or p.b is None for p in pairs),
                          "negation": len(negation_flips(a, b)), "swaps": len(word_swaps(a, b, lexicon))}
    return out


def score_of(s: dict[str, Any], mode: str) -> float | None:
    if s["matched"] is None:
        return None
    if mode == "matched":
        return s["matched"]
    if mode == "with_gaps":
        return 1.0 if s["gaps"] else s["matched"]
    raise ValueError(mode)


def report(v: Views, scores: dict[str, dict[str, Any]], mode: str = "matched") -> dict[str, Any]:
    roles = {c.copy_id: role(c) for c in v.copies}
    pts = [(score_of(scores[c.copy_id], mode), "Tampered" if roles[c.copy_id] == "edit" else "Equivalent")
           for c in v.copies if roles[c.copy_id] in ("edit", "honest") and scores[c.copy_id]["matched"] is not None]
    res: dict[str, Any] = {"mode": mode, "auc": auc(pts), "no_narrative": sum(s["matched"] is None for s in scores.values()),
                           "by_capture_auc": {}}
    for cap in ("digital", "scan_sim", "photo_sim"):
        res["by_capture_auc"][cap] = auc([(score_of(scores[c.copy_id], mode), "Tampered" if roles[c.copy_id] == "edit"
                                           else "Equivalent") for c in v.copies if c.capture == cap
                                          and roles[c.copy_id] in ("edit", "honest") and scores[c.copy_id]["matched"] is not None])
    curve = sweep(pts)
    res["points"] = {}
    for name, p in (("balanced", choose_threshold(curve, "balanced")), ("capped", choose_threshold(curve, "capped", 0.05))):
        res["points"][name] = detail(v, scores, mode, p.threshold)
    return res


def detail(v: Views, scores: dict[str, dict[str, Any]], mode: str, t: float, use_negation: bool = True) -> dict[str, Any]:
    """Recall and false alarm at threshold t, alone and with the negation check, per capture and class."""
    out: dict[str, Any] = {"threshold": t}
    for label, neg, swap in (("hash", False, False), ("hash_plus_negation", True, False),
                             ("hash_plus_checks", True, True)):
        if neg and not use_negation:
            continue
        cells: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for c in v.copies:
            r = role(c)
            s = scores[c.copy_id]
            if r not in ("edit", "honest", "entity_only") or s["matched"] is None:
                continue
            flagged = score_of(s, mode) > t or (neg and s["negation"] > 0) or (swap and s.get("swaps", 0) > 0)
            for key in (f"{r}:all", f"{r}:{c.capture}", f"{r}:{c.tamper_class}" if r != "honest" else None):
                if key:
                    cells[key][0] += flagged
                    cells[key][1] += 1
        out[label] = {k: rate(*cells[k]) for k in sorted(cells)}
    return out


def checks_only(v: Views, scores: dict[str, dict[str, Any]]) -> dict[str, Any]:
    cells: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for c in v.copies:
        s = scores[c.copy_id]
        if s["matched"] is None:
            continue
        r = role(c)
        key = f"{r}:{c.tamper_class}" if r in ("edit", "entity_only") else f"{r}:all"
        cells[key][0] += s["negation"] > 0 or s.get("swaps", 0) > 0
        cells[key][1] += 1
    return {k: rate(*cells[k]) for k in sorted(cells)}


def dump(obj: Any, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8", newline="\n")
