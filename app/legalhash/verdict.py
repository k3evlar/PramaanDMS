"""The Legal Hash verdict: F, N and V together (Phase 15, LEGAL_HASH_SPEC.md section 9).

    changes    = clear field and entity changes (F, app/verify/rules.py) + narrative changes (N)
                 + seal and signature changes (V)
    unreadable = what F could not verify + a narrative that could not be read + pages V could
                 not align
    Tampered (Major if any change is Major, else Minor) when there are changes; Inconclusive
    when there are none but something was unreadable; Equivalent otherwise.

Identical (same bytes) and Not supported (redaction) are decided before this, as in Phase 8.

N (narrative): both narratives as masked sentences, in 3-sentence windows, each window coded by
the narrative hash; windows aligned in order. A window pair more than `t_n` apart is a wording
change; a window on one side only is a sentence added or removed; the negation check and the
word-swap check run on aligned sentences. Severity by the locked rules: a negation flip is
Major (D42); every other wording change is Minor (E10 to E12, E16).

V (visual): change list entries from app/legalhash/visual.py. Seals and signatures are Major.
With `v_photo_mode` "warning", a visual change on a photo copy (a camera image, where V has its
highest false alarm, D131) is reported as a warning and does not by itself make the copy
Tampered.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from .narrative import Sentence, align, hamming, negation_flips, windows, word_swaps

VERDICT_LOGIC_VERSION = "1"
GAP = 0.5


@dataclass
class Combined:
    verdict: str
    severity: str
    changes: list[dict[str, Any]] = field(default_factory=list)
    could_not_verify: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)


def line_boxes(boxes: Sequence[Sequence[float]]) -> list[list[float]]:
    """Word boxes ([page, x0, y0, x1, y1]) joined into one box per printed line: words on the same
    page whose vertical middles are within half a word height of the line are one line."""
    lines: list[list[float]] = []
    for b in sorted(boxes, key=lambda b: (b[0], (b[2] + b[4]) / 2, b[1])):
        mid, h = (b[2] + b[4]) / 2, max(1.0, b[4] - b[2])
        last = lines[-1] if lines else None
        if last and last[0] == b[0] and abs((last[2] + last[4]) / 2 - mid) <= h / 2:
            last[1], last[2], last[3], last[4] = min(last[1], b[1]), min(last[2], b[2]), max(last[3], b[3]), max(last[4], b[4])
        else:
            lines.append([float(b[0]), float(b[1]), float(b[2]), float(b[3]), float(b[4])])
    return [[int(x[0]), *[round(v, 1) for v in x[1:]]] for x in lines]


def _where(sents: Sequence[Sentence], idx: Sequence[int]) -> list[dict[str, Any]]:
    out = []
    for i in idx:
        s = sents[i]
        if s.boxes:
            out.append({"page": s.page, "boxes": line_boxes(s.boxes), "conf": s.conf, "parsed": True, "flags": []})
    return out


def narrative_changes(original: list[Sentence] | None, candidate: list[Sentence] | None,
                      bits: Callable[[list[str]], list[str]], t_n: float,
                      lexicon: frozenset[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """(changes, could_not_verify, summary) for the narrative. `bits` codes window texts."""
    if original is None or candidate is None:
        side = "original" if original is None else "copy"
        return [], [{"kind": "narrative_unreadable", "key": "narrative", "major": False,
                     "detail": f"narrative not found on the {side}", "original": [], "candidate": []}], {"read": False}
    wa, wb = windows(original), windows(candidate)
    texts = sorted({w.text for w in wa + wb})
    code = dict(zip(texts, bits(texts), strict=True)) if texts else {}
    pairs = align(wa, wb, lambda x, y: hamming(code[x.text], code[y.text]), gap=GAP)
    changes: list[dict[str, Any]] = []
    worst = 0.0
    for p in pairs:
        if p.a is not None and p.b is not None:
            d = hamming(code[wa[p.a].text], code[wb[p.b].text])
            worst = max(worst, d)
            if d > t_n:
                changes.append({"kind": "narrative_wording_changed", "key": "narrative", "major": False,
                                "detail": "wording differs in these sentences", "distance": round(d, 4),
                                "original": _where(original, wa[p.a].sentences),
                                "candidate": _where(candidate, wb[p.b].sentences)})
        elif p.a is not None:
            changes.append({"kind": "narrative_sentence_removed", "key": "narrative", "major": False,
                            "detail": "sentences of the original are not in the copy",
                            "original": _where(original, wa[p.a].sentences), "candidate": []})
        else:
            assert p.b is not None
            changes.append({"kind": "narrative_sentence_added", "key": "narrative", "major": False,
                            "detail": "the copy has sentences the original does not",
                            "original": [], "candidate": _where(candidate, wb[p.b].sentences)})
    for f in negation_flips(original, candidate):
        changes.append({"kind": "negation_flipped", "key": "narrative", "major": True,
                        "detail": "a negation was added or removed",
                        "original": _where(original, [f.original_sentence]),
                        "candidate": _where(candidate, [f.candidate_sentence])})
    for s in word_swaps(original, candidate, lexicon):
        changes.append({"kind": "narrative_word_swapped", "key": "narrative", "major": False,
                        "detail": "a word was replaced by another word",
                        "original": _where(original, [s.original_sentence]),
                        "candidate": _where(candidate, [s.candidate_sentence])})
    return changes, [], {"read": True, "windows": [len(wa), len(wb)], "largest_distance": round(worst, 4)}


def combine(f_changes: list[dict[str, Any]], f_unsure: list[dict[str, Any]], *,
            n_changes: list[dict[str, Any]] | None = None, n_unsure: list[dict[str, Any]] | None = None,
            v_changes: list[dict[str, Any]] | None = None, v_unsure: list[dict[str, Any]] | None = None,
            photo: bool = False, v_photo_mode: str = "tampered") -> Combined:
    changes = list(f_changes) + list(n_changes or [])
    warnings: list[dict[str, Any]] = []
    if photo and v_photo_mode == "warning":
        warnings += list(v_changes or [])
    else:
        changes += list(v_changes or [])
    unsure = list(f_unsure) + list(n_unsure or []) + list(v_unsure or [])
    if changes:
        return Combined("Tampered", "Major" if any(c["major"] for c in changes) else "Minor", changes, unsure, warnings)
    if unsure:
        return Combined("Inconclusive", "None", [], unsure, warnings)
    return Combined("Equivalent", "None", [], [], warnings)


def visual_unsure(results: list[Any]) -> list[dict[str, Any]]:
    """Pages with seals or signatures that V could not align: could not verify them there."""
    return [{"kind": "visual_unreadable", "key": "seals", "major": False,
             "detail": f"page {r.page} could not be lined up with the original", "original": [], "candidate": []}
            for r in results if not r.aligned and r.regions > 0]
