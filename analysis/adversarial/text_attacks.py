"""Phase 27 adversarial tests on the text: homoglyph swaps and zero-width characters in critical fields.

Run once: python analysis/adversarial/text_attacks.py

Input: the stored OCR (Phase 6 engine) of the digital original of the 6 val sample documents. For each, up to
5 critical fields are picked. In each case ONE word of the field value is edited in the OCR word list, then the
full text pipeline compares the original with the edited copy exactly as the worker does: F (fields) with the
field tagger, and N (narrative wording). V (page images) does not apply to a text edit.
  homoglyph: one Latin letter or digit of the word becomes a look-alike letter of another script (Cyrillic or Greek)
  zero_width: a zero-width space (U+200B) is put inside the word
Reported per case: the verdict, and whether the field map carries the flag `homoglyph` or `zero_width_removed`.
caught = Tampered. flagged = not Tampered, but Inconclusive or a flag on the copy. missed = Equivalent, no flag.
These are text-level edits on the OCR output: what a reader of the page image sees is not changed. They test
the normalization rules (LEGAL_HASH_SPEC.md section 3), not the OCR engine.
"""
from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.legalhash.fields import extract, pages_from_ocr  # noqa: E402
from app.legalhash.narrative import load_lexicon, narrative_view  # noqa: E402
from app.legalhash.narrative_model import NarrativeModel  # noqa: E402
from app.legalhash.tagger import FieldTagger  # noqa: E402
from app.legalhash.verdict import combine, narrative_changes  # noqa: E402
from app.verify.rules import decide  # noqa: E402
from ml.eval.baselines.data import load_ocr, load_set  # noqa: E402

MODELS = ROOT / "data" / "models"
KEY = b"phase27-adversarial-key-not-a-secret"
SETTINGS = {"min_prob": 0.3, "conf_mode": "min"}
CRITICAL = ("fir_number", "date_of_report", "date_of_incident", "property_value", "district", "police_station",
            "complainant_name", "accused_names", "officer_id", "age_of_accused", "charge_sheet_number", "sections",
            "vehicle_numbers", "phone_numbers", "date_of_statement", "officer_name")
LOOK = {"a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "x": "х", "y": "у",
        "A": "А", "B": "В", "C": "С", "E": "Е", "H": "Н", "K": "К", "M": "М",
        "O": "О", "P": "Р", "T": "Т", "X": "Х", "I": "Ι", "0": "О", "1": "Ӏ"}


def edit_word(word: str, kind: str) -> str | None:
    if kind == "zero_width":
        return word[: len(word) // 2] + "​" + word[len(word) // 2:] if len(word) >= 2 else None
    for i, ch in enumerate(word):
        if ch in LOOK:
            return word[:i] + LOOK[ch] + word[i + 1:]
    return None


def main() -> int:
    copies, originals = load_set("val_sample")
    ocr = load_ocr("val")
    tagger = FieldTagger.load(MODELS / "field_tagger" / "muril_v1")
    nm = NarrativeModel.load(MODELS / "narrative_hash" / "muril_v1")
    lex = load_lexicon(MODELS / "narrative_hash" / "muril_v1" / "vocab.txt")

    def run(o_pages, c_pages, doc_type, n_pages):
        fo = extract(pages_from_ocr({"pages": o_pages}), KEY, doc_type, tagger, SETTINGS)
        fc = extract(pages_from_ocr({"pages": c_pages}), KEY, doc_type, tagger, SETTINGS)
        out = decide(fo, fc, original_pages=n_pages, candidate_pages=n_pages, min_conf=0.7)
        a = narrative_view(pages_from_ocr({"pages": o_pages}), KEY, doc_type)
        b = narrative_view(pages_from_ocr({"pages": c_pages}), KEY, doc_type)
        n_ch, n_un, _ = narrative_changes(a, b, nm.bits, 0.05078125, lex)
        r = combine(out.changes, out.could_not_verify, n_changes=n_ch, n_unsure=n_un)
        return r, fo, fc

    cases = []
    for base, o in sorted(originals.items()):
        pages = ocr[o.copy_id]
        fo = extract(pages_from_ocr({"pages": pages}), KEY, o.doc_type, tagger, SETTINGS)
        r0, _, _ = run(pages, pages, o.doc_type, o.pages)
        picked = 0
        for f in fo["fields"]:
            if picked == 5:
                break
            if f["field"] not in CRITICAL or not f["boxes"]:
                continue
            added = 0
            for kind in ("homoglyph", "zero_width"):
                # the words of this field: those whose display box is one of the field's boxes
                targets = [(pi, wi) for pi, p in enumerate(pages) for wi, w in enumerate(p["words"])
                           if any(int(b[0]) == p["page"] and abs(w["x"] - b[1]) < 1.0 and abs(w["y"] - b[2]) < 1.0
                                  for b in f["boxes"]) and edit_word(w["text"], kind)]
                if not targets:
                    continue
                pi, wi = targets[0]
                edited = copy.deepcopy(pages)
                before = edited[pi]["words"][wi]["text"]
                edited[pi]["words"][wi]["text"] = edit_word(before, kind)
                r, _, fc = run(pages, edited, o.doc_type, o.pages)
                flags = [x for x in ("homoglyph", "zero_width_removed") if x in fc["flags"]]
                outcome = ("caught" if r.verdict == "Tampered" else
                           "flagged" if (r.verdict == "Inconclusive" or flags) else "missed")
                cases.append({"doc": base, "field": f["field"], "kind": kind, "word": before.encode("unicode_escape").decode(),
                              "edited": edited[pi]["words"][wi]["text"].encode("unicode_escape").decode(),
                              "verdict": r.verdict, "flags": flags, "outcome": outcome,
                              "control_verdict": r0.verdict})
                added += 1
            picked += bool(added)
    summary = {k: dict(Counter(c["outcome"] for c in cases if c["kind"] == k)) for k in ("homoglyph", "zero_width")}
    n = {k: sum(1 for c in cases if c["kind"] == k) for k in ("homoglyph", "zero_width")}
    ctrl = Counter(c["control_verdict"] for c in cases)
    out = {"cases": n, "summary": summary, "control_verdict_unedited_pair": dict(ctrl),
           "verdicts": {k: dict(Counter(c["verdict"] for c in cases if c["kind"] == k)) for k in n}, "detail": cases}
    d = ROOT / "analysis" / "adversarial"
    (d / "results_text.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("cases", "summary", "control_verdict_unedited_pair", "verdicts")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
