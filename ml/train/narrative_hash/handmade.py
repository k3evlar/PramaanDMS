"""Score the hand-made test set with a narrative hash model (Phase 12 card test).

50 wording edits written by hand (tests/fixtures/narrative_handmade_edits.json) and 50 real OCR
reads of honest copies (tests/fixtures/narrative_noisy_reads.json). Each pair is one window: an
edit is caught when the Hamming distance is above the threshold; a noisy read is a false alarm
when it is. The threshold is the one chosen on the val sample (results of run_eval).

    .venv-eval/Scripts/python -m ml.train.narrative_hash.handmade --model data/models/narrative_hash/<run> --threshold <t>
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from app.legalhash.narrative import Sentence, hamming, load_lexicon, negation_counts, word_swaps
from app.legalhash.narrative_model import NarrativeModel

ROOT = Path(__file__).resolve().parents[3]
FIX = ROOT / "tests" / "fixtures"


def score(model: NarrativeModel, threshold: float) -> dict[str, Any]:
    edits = json.loads((FIX / "narrative_handmade_edits.json").read_text(encoding="utf-8"))["edits"]
    reads = json.loads((FIX / "narrative_noisy_reads.json").read_text(encoding="utf-8"))["reads"]
    texts = sorted({e[k] for e in edits for k in ("original", "edited")} | {r[k] for r in reads for k in ("clean", "ocr")})
    bits = dict(zip(texts, model.bits(texts), strict=True))
    lexicon = load_lexicon(model.vocab_file)

    def sents(t: str) -> list[Sentence]:
        return [Sentence(i, x, x) for i, x in enumerate(re.split(r"(?<=[.!?])\s+", t))]

    caught: Counter[str] = Counter()
    total: Counter[str] = Counter()
    rows = []
    for e in edits:
        d = hamming(bits[e["original"]], bits[e["edited"]])
        neg = negation_counts(e["original"]) != negation_counts(e["edited"])
        swap = bool(word_swaps(sents(e["original"]), sents(e["edited"]), lexicon))
        hit = d > threshold
        total[e["kind"]] += 1
        caught[e["kind"]] += hit
        rows.append({"kind": e["kind"], "distance": round(d, 4), "caught": hit, "negation_check": neg, "word_swap_check": swap})
    noisy = [hamming(bits[r["clean"]], bits[r["ocr"]]) for r in reads]
    noisy_checks = sum(1 for r in reads if negation_counts(r["clean"]) != negation_counts(r["ocr"])
                       or word_swaps(sents(r["clean"]), sents(r["ocr"]), lexicon))
    return {"threshold": threshold, "edits": len(edits), "edits_caught": sum(r["caught"] for r in rows),
            "edits_caught_with_negation_check": sum(r["caught"] or r["negation_check"] for r in rows),
            "edits_caught_with_both_checks": sum(r["caught"] or r["negation_check"] or r["word_swap_check"] for r in rows),
            "by_kind_with_both_checks": {k: f"{sum(1 for r in rows if r['kind'] == k and (r['caught'] or r['negation_check'] or r['word_swap_check']))} of {total[k]}" for k in sorted(total)},
            "by_kind": {k: f"{caught[k]} of {total[k]}" for k in sorted(total)},
            "noisy_reads": len(reads), "noisy_flagged": sum(d > threshold for d in noisy),
            "noisy_max_distance": round(max(noisy), 4), "noisy_flagged_by_checks": noisy_checks, "edit_rows": rows,
            "noisy_distances": [round(d, 4) for d in noisy]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--threshold", type=float, required=True)
    a = ap.parse_args(argv)
    out = score(NarrativeModel.load(a.model), a.threshold)
    path = ROOT / "analysis" / "narrative_hash" / "results" / "handmade.json"
    path.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in out.items() if k not in ("edit_rows", "noisy_distances")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
