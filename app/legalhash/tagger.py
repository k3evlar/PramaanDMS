"""Field tagger (Phase 13): finds field values the label rules miss, and flags disagreements.

A token-classification model (MuRIL, trained in ml/train/field_tagger, run here as ONNX) tags
every OCR word of a page with B-<field>, I-<field> or O. `merge` combines its runs with what the
rules found (`fields.parse`), rules first:

- a field the rules did not find at all: the tagger's value is added, flagged "tagger";
- a list field (several items): a tagger item that shares no word with a rule item is added,
  flagged "tagger"; one that shares words with a rule item but reads differently is a conflict;
- a single field the rules found with another value: a conflict.
A conflict never replaces the rule value silently: the rule value stays, is flagged
"tagger_conflict" and its confidence is capped at CONFLICT_CONF, so verify reports the field as
"could not verify" (min_conf 0.80, D114) instead of picking one. Only tagger runs whose lowest
word probability is at least MIN_PROB are used, and an added value's confidence is the lower of
its OCR confidence and that probability (CONF_MODE), so a doubtful one is "could not verify" too.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .narrative_model import ModelIntegrityError, sha256_file
from .wordpiece import WordPiece

FIELDS = ("accused_ages", "accused_names", "accused_relative_names", "charge_sheet_date", "charge_sheet_number",
          "complainant_address", "complainant_name", "complainant_relative_name", "court_name", "custody_dates",
          "custody_holders", "date_of_incident", "date_of_report", "date_of_statement", "district", "exhibit_ids",
          "fir_number", "law_sections", "officer_id", "officer_name", "officer_rank", "phone_numbers",
          "place_of_incident", "police_station", "property_items", "property_value", "seizure_date",
          "time_of_incident", "time_of_report", "vehicle_numbers", "victim_names", "witness_names")
TAGS = ["O"] + [f"{p}-{f}" for f in FIELDS for p in ("B", "I")]
LIST_FIELDS = frozenset({"phone_numbers", "victim_names", "vehicle_numbers", "witness_names", "accused_names",
                         "accused_relative_names", "accused_ages", "property_items", "exhibit_ids", "custody_holders",
                         "custody_dates"})
MAX_LEN = 256
STRIDE = 192
MIN_PROB = 0.3  # tagger runs below this are not used (chosen on val, ml/train/field_tagger/evaluate.py)
CONF_MODE = "min"  # "min": an added value's confidence is min(OCR, tagger); "ocr": OCR only
CONFLICT_CONF = 0.5
TAGGER_VERSION = "1"


def windows(wp: WordPiece, words: list[str], tags: list[str] | None, max_len: int = MAX_LEN,
            stride: int = STRIDE) -> list[dict[str, Any]]:
    """Windows of word pieces: ids, the tag id of each word's first piece (-100 elsewhere), and
    the word index of each first piece (-1 elsewhere)."""
    pieces: list[int] = []
    first: list[int] = []
    for i, w in enumerate(words):
        ids = wp.ids(w) or [wp.unk]
        pieces += ids
        first += [i] + [-1] * (len(ids) - 1)
    body = max_len - 2
    out = []
    start = 0
    while True:
        end = min(len(pieces), start + body)
        ids = [wp.cls, *pieces[start:end], wp.sep]
        word_of = [-1, *first[start:end], -1]
        labels = [-100] * len(ids)
        if tags is not None:
            for k, wi in enumerate(word_of):
                if wi >= 0:
                    labels[k] = TAGS.index(tags[wi])
        out.append({"ids": ids, "labels": labels, "word_of": word_of})
        if end >= len(pieces):
            break
        start += stride
    return out


def pick(window_probs: list[tuple[dict[str, Any], np.ndarray]], n_words: int) -> tuple[list[str], list[float]]:
    """Tag and probability per word; a word seen in two windows takes the window where it sits
    furthest from an edge."""
    best: dict[int, tuple[int, int, float]] = {}
    for w, probs in window_probs:
        n = len(w["ids"])
        for k, wi in enumerate(w["word_of"]):
            if wi < 0:
                continue
            margin = min(k, n - 1 - k)
            if wi not in best or margin > best[wi][0]:
                t = int(probs[k].argmax())
                best[wi] = (margin, t, float(probs[k, t]))
    return [TAGS[best[i][1]] for i in range(n_words)], [best[i][2] for i in range(n_words)]


@dataclass(frozen=True)
class Run:
    field: str
    start: int
    end: int  # exclusive
    prob: float


def runs(tags: list[str], probs: list[float]) -> list[Run]:
    """Word runs of one field: a B tag starts a run, I tags of the same field continue it (an I
    without a B before it starts one too)."""
    out: list[Run] = []
    cur: list[Any] | None = None
    for i, (t, p) in enumerate(zip(tags, probs, strict=True)):
        if t == "O":
            if cur:
                out.append(Run(cur[0], cur[1], i, cur[2]))
            cur = None
            continue
        kind, field = t.split("-", 1)
        if cur and kind == "I" and field == cur[0]:
            cur[2] = min(cur[2], p)
            continue
        if cur:
            out.append(Run(cur[0], cur[1], i, cur[2]))
        cur = [field, i, p]
    if cur:
        out.append(Run(cur[0], cur[1], len(tags), cur[2]))
    return out


class FieldTagger:
    def __init__(self, session: Any, wordpiece: WordPiece, meta: dict[str, Any]) -> None:
        self.session = session
        self.wordpiece = wordpiece
        self.meta = meta

    @classmethod
    def load(cls, folder: Path, expected: dict[str, str] | None = None, verify: bool = True,
             threads: int = 2) -> FieldTagger:
        import onnxruntime as ort

        meta = json.loads((folder / "export.json").read_text(encoding="utf-8"))
        onnx_file, vocab = folder / meta["onnx"]["fp32"]["file"], folder / meta["vocab"]["file"]
        if verify:
            want = expected if expected is not None else {onnx_file.name: meta["onnx"]["fp32"]["sha256"],
                                                          vocab.name: meta["vocab"]["sha256"]}
            for p in (onnx_file, vocab):
                if want.get(p.name) != sha256_file(p):
                    raise ModelIntegrityError(f"{p.name} does not match its expected SHA-256; the tagger is not loaded")
        if hasattr(ort, "disable_telemetry_events"):
            ort.disable_telemetry_events()  # evidence software sends nothing out (as the OCR engine, ocr.py)
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        return cls(ort.InferenceSession(str(onnx_file), so, providers=["CPUExecutionProvider"]), WordPiece(vocab), meta)

    def tag(self, words: list[str]) -> tuple[list[str], list[float]]:
        if not words:
            return [], []
        out = []
        for w in windows(self.wordpiece, words, None):
            ids = np.array([w["ids"]], dtype=np.int64)
            mask = np.ones_like(ids)
            logits = self.session.run(["logits"], {"input_ids": ids, "attention_mask": mask})[0][0]
            e = np.exp(logits - logits.max(-1, keepdims=True))
            out.append((w, e / e.sum(-1, keepdims=True)))
        return pick(out, len(words))
