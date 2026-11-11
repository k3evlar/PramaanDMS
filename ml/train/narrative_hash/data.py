"""Training data for the narrative hash (Phase 12): chunk pools and triplet sampling.

Everything comes from the dataset_v3 train split (D119). Text is the masked narrative
(app/legalhash/narrative.py): entities are placeholders, so N sees only the wording.

Pools, per train base and per window of its clean narrative (3 sentences, stride 1):
- `clean`: the window from the generator's text of the untouched version (the anchor);
- `noisy`: the same window as read by OCR from untouched and format-only copies (digital, scan,
  photo, Phase 10 augmentations): the positives;
- `edited`: the window after a real wording edit from the dataset (negation, modal, sentence
  added or removed, word swap, reword), from the generator's edited text and from OCR of edited
  copies: hard negatives.
OCR windows are matched to clean windows by alignment (difflib character ratio).

Sampling (`TripletSampler`): anchor = a clean window, or its digital OCR read; positive = another
noisy read, or the anchor with synthetic OCR noise; negative = a real edit of that window when
there is one, otherwise a synthetic edit (negation, modal or quantifier, word swap, sentence
swap) of the anchor or of a noisy read. Comma changes are never used as negatives (OCR drops
commas all the time; N_PUNCT is measured, not trained).
"""

from __future__ import annotations

import difflib
import gzip
import hashlib
import json
import random
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.legalhash.fields import PERSON_FIELDS, pages_from_ocr
from app.legalhash.narrative import Chunk, align, mask_sentences, narrative_view, windows
from app.legalhash.normalize import normalize

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "dataset_v3"
OCR_DIR = ROOT / "data" / "narrative_hash" / "ocr"
OCR_RUN = "ppocrv5_mobile__clean__side2000"
KEY = b"phase12-training-key-not-a-secret!!"  # field fingerprints are not used here
WORDING_NEG = ("N_NEGATION", "N_MODAL", "N_SENTENCE_ADD", "N_SENTENCE_REMOVE", "N_SENTENCE_ADD_ENTITY",
               "N_SENTENCE_REMOVE_ENTITY", "N_WORD_SWAP", "N_REWORD")
MIN_RATIO = 0.6  # an OCR window must look at least this much like a clean window to count as its read


def names_of(variant_fields: dict[str, Any]) -> set[str]:
    out = set()
    for k in PERSON_FIELDS:
        vals = variant_fields.get(k)
        if vals is None:
            continue
        for v in vals if isinstance(vals, list) else [vals]:
            if isinstance(v, str) and v.strip():
                n = normalize(k, v)
                if n.parsed:
                    out.add(n.value)
    return out


def clean_windows(version: dict[str, Any]) -> list[Chunk]:
    v = version["variant"]
    return windows(mask_sentences(v["narrative"], names_of(v["fields"])))


def ratio(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def match_windows(ref: list[Chunk], got: list[Chunk], min_ratio: float = MIN_RATIO) -> list[tuple[int, Chunk]]:
    """(index in ref, chunk of got) for every aligned pair that is similar enough."""
    pairs = align(ref, got, lambda x, y: 1.0 - ratio(x.text, y.text), gap=0.5)
    return [(p.a, got[p.b]) for p in pairs if p.a is not None and p.b is not None
            and ratio(ref[p.a].text, got[p.b].text) >= min_ratio]


def load_ocr(ocr_dir: Path = OCR_DIR, partial: bool = False) -> dict[str, list[dict[str, Any]]]:
    """Stored OCR of the selected train pages. A group is used only when its run finished (its
    summary file exists), unless `partial` (quick checks while OCR still runs)."""
    pages: dict[str, dict[int, dict[str, Any]]] = defaultdict(dict)
    files = sorted(ocr_dir.glob(f"*/{OCR_RUN}.jsonl.gz"))
    if not files:
        raise FileNotFoundError(f"no OCR under {ocr_dir}; run ml.train.narrative_hash.select and the OCR first")
    for f in files:
        if not partial and not (f.parent / f"{OCR_RUN}.summary.json").exists():
            raise RuntimeError(f"OCR group {f.parent.name} has not finished")
        lines = gzip.open(f, "rt", encoding="utf-8")
        for line in _complete(lines):
            r = json.loads(line)
            if "meta" not in r and r["ok"]:
                pages[r["sample_id"]][r["page"]] = r["result"]
    return {k: [v[p] for p in sorted(v)] for k, v in pages.items()}


@dataclass
class Pools:
    clean: dict[tuple[str, int], str] = field(default_factory=dict)
    noisy: dict[tuple[str, int], list[str]] = field(default_factory=lambda: defaultdict(list))
    digital: dict[tuple[str, int], str] = field(default_factory=dict)
    edited: dict[tuple[str, int], list[tuple[str, str]]] = field(default_factory=lambda: defaultdict(list))
    sentences: list[str] = field(default_factory=list)  # every clean masked sentence, for sentence swaps
    stats: dict[str, int] = field(default_factory=lambda: defaultdict(int))

    def digest(self) -> str:
        """SHA-256 of the pools, so a trained model names the exact data it saw."""
        h = hashlib.sha256()
        for name in ("clean", "noisy", "digital", "edited"):
            d = getattr(self, name)
            for k in sorted(d):
                h.update(json.dumps([name, list(k), d[k]], ensure_ascii=False).encode())
        return h.hexdigest()


def _complete(lines: Iterable[str]) -> Iterable[str]:
    """Lines of a gzip file that may still be written: stop at the end that is there."""
    try:
        for line in lines:
            if line.endswith("\n"):
                yield line
    except EOFError:
        return


def build_pools(data: Path = DATA, ocr: dict[str, list[dict[str, Any]]] | None = None) -> Pools:
    versions = json.loads((data / "labels.json").read_text(encoding="utf-8"))["versions"]
    train = [v for v in versions if v["split"] == "train"]
    by_id = {v["version_id"]: v for v in train}
    untouched = {v["original_id"]: v for v in train if v["tamper_class"] == "NONE"}
    ocr = load_ocr() if ocr is None else ocr
    pools = Pools()
    ref: dict[str, list[Chunk]] = {}
    for base, v in sorted(untouched.items()):
        ref[base] = clean_windows(v)
        for c in ref[base]:
            pools.clean[(base, c.index)] = c.text
        pools.sentences += [s.masked for s in mask_sentences(v["variant"]["narrative"], names_of(v["variant"]["fields"]))]
    # OCR reads: positives from untouched and format copies, noisy negatives from wording copies.
    for sid, pages in sorted(ocr.items()):
        vid, cap = sid.rsplit("-", 1)
        v = by_id.get(vid)
        if v is None:
            raise ValueError(f"{sid}: not a train version (D119)")
        view = narrative_view(pages_from_ocr({"pages": pages}), KEY, v["doc_type"], names_of(v["variant"]["fields"]))
        if view is None:
            pools.stats["ocr_no_narrative"] += 1
            continue
        got = windows(view)
        base = v["original_id"]
        if v["tamper_class"] == "NONE" or v["group"] == "format":
            for i, ch in match_windows(ref[base], got):
                if v["tamper_class"] == "NONE" and cap == "digital":
                    pools.digital[(base, i)] = ch.text
                else:
                    pools.noisy[(base, i)].append(ch.text)
                pools.stats["noisy_windows"] += 1
        elif v["tamper_class"] in WORDING_NEG:
            for i, ch in _changed(ref[base], clean_windows(v), got):
                pools.edited[(base, i)].append((f"{v['tamper_class']}:{cap}", ch))
                pools.stats["edited_ocr_windows"] += 1
    # Clean edited text from the generator, for every wording version of the train split.
    for v in train:
        if v["tamper_class"] in WORDING_NEG:
            for i, text in _changed(ref[v["original_id"]], clean_windows(v), None):
                pools.edited[(v["original_id"], i)].append((f"{v['tamper_class']}:clean", text))
                pools.stats["edited_clean_windows"] += 1
    pools.stats["anchors"] = len(pools.clean)
    pools.stats["anchors_with_real_edit"] = sum(1 for k in pools.clean if pools.edited.get(k))
    return pools


def _changed(ref: list[Chunk], edited: list[Chunk], got: list[Chunk] | None) -> list[tuple[int, str]]:
    """Windows of the edited text that differ from the original window they align with, as
    (original window index, text). With `got` (an OCR read of the edited copy), the OCR window
    that aligns with each changed edited window is returned instead."""
    pairs = align(ref, edited, lambda x, y: 1.0 - ratio(x.text, y.text), gap=0.5)
    changed = {p.b: p.a for p in pairs if p.a is not None and p.b is not None
               and ref[p.a].text != edited[p.b].text}
    if got is None:
        return [(a, edited[b].text) for b, a in sorted(changed.items())]
    out = []
    for b, ch in match_windows(edited, got):
        if b in changed:
            out.append((changed[b], ch.text))
    return out


# Synthetic OCR noise (positives) and synthetic wording edits (negatives)

_CONFUSE = [("l", "1"), ("1", "l"), ("O", "0"), ("o", "0"), ("rn", "m"), ("m", "rn"), ("cl", "d"), ("e", "c"),
            ("i", "l"), ("S", "5"), ("B", "8"), ("a", "o"), ("u", "v"), ("h", "b"), ("t", "f")]


def ocr_noise(text: str, rng: random.Random, ops: int | None = None) -> str:
    """Character noise like an OCR misread: confusions, a dropped or doubled space, a lost full
    stop or comma, a case flip. Never adds or removes a negation word on purpose."""
    s = text
    for _ in range(ops if ops is not None else rng.randint(1, 4)):
        kind = rng.random()
        if kind < 0.5:
            a, b = rng.choice(_CONFUSE)
            idx = [m.start() for m in re.finditer(re.escape(a), s)]
            if idx:
                i = rng.choice(idx)
                s = s[:i] + b + s[i + len(a):]
        elif kind < 0.65:
            idx = [m.start() for m in re.finditer(" ", s)]
            if idx:
                i = rng.choice(idx)
                s = s[:i] + ("" if rng.random() < 0.5 else "  ") + s[i + 1:]
        elif kind < 0.8:
            idx = [m.start() for m in re.finditer(r"[,.;:]", s)]
            if idx:
                i = rng.choice(idx)
                s = s[:i] + s[i + 1:]
        else:
            idx = [m.start() for m in re.finditer(r"[A-Za-z]", s)]
            if idx:
                i = rng.choice(idx)
                s = s[:i] + s[i].swapcase() + s[i + 1:]
    s2 = re.sub(r"\s+", " ", s).strip()
    if _neg_count(s2) != _neg_count(text):  # noise must not flip a negation by accident
        return text
    return s2


def _neg_count(s: str) -> int:
    from app.legalhash.narrative import negation_counts

    return negation_counts(s)


_AUX = r"\b(was|were|is|are|had|has|have|did|does|do|could|would|should|will|can)\b"
_MODALS = ["may", "might", "must", "will", "would", "should", "could", "can"]
_QUANT = ["all", "some", "most", "many", "few", "several", "both", "each"]
_SWAPS = [("before", "after"), ("left", "right"), ("inside", "outside"), ("opened", "closed"), ("front", "back"),
          ("morning", "evening"), ("day", "night"), ("near", "far from"), ("first", "second"), ("older", "younger"),
          ("black", "blue"), ("red", "white"), ("two", "three"), ("three", "four"), ("one", "two"), ("his", "her"),
          ("he", "she"), ("stole", "found"), ("ran", "walked"), ("above", "below"), ("up", "down"), ("in", "out"),
          ("with", "without"), ("always", "sometimes"), ("seen", "heard"), ("entered", "left"), ("gave", "took")]


def synthetic_edit(text: str, rng: random.Random, sentences: list[str]) -> tuple[str, str] | None:
    """One wording edit of `text`, as (kind, edited text), or None when no edit applies."""
    kinds = ["negation", "modal", "swap", "sentence"]
    rng.shuffle(kinds)
    for kind in kinds:
        out = _edit(kind, text, rng, sentences)
        if out is not None and out != text:
            return kind, out
    return None


def _edit(kind: str, text: str, rng: random.Random, sentences: list[str]) -> str | None:
    if kind == "negation":
        neg = list(re.finditer(r"\b(not|never|no)\s+", text))
        if neg and rng.random() < 0.5:
            m = rng.choice(neg)
            return text[:m.start()] + text[m.end():]
        aux = list(re.finditer(_AUX, text))
        if aux:
            m = rng.choice(aux)
            return text[:m.end()] + " not" + text[m.end():]
        return None
    if kind == "modal":
        pool = _MODALS if rng.random() < 0.5 else _QUANT
        hits = [m for m in re.finditer(r"\b(" + "|".join(pool) + r")\b", text)]
        if not hits:
            m = re.search(r"\b(had|was|were)\b", text)
            if m is None:
                return None
            repl = {"had": "might have", "was": "may have been", "were": "may have been"}[m.group(1)]
            return text[:m.start()] + repl + text[m.end():]
        m = rng.choice(hits)
        other = rng.choice([w for w in pool if w != m.group(1)])
        return text[:m.start()] + other + text[m.end():]
    if kind == "swap":
        options = [(a, b) for a, b in _SWAPS if re.search(rf"\b{a}\b", text)]
        options += [(b, a) for a, b in _SWAPS if re.search(rf"\b{b}\b", text)]
        if not options:
            return None
        a, b = rng.choice(options)
        hits = list(re.finditer(rf"\b{a}\b", text))
        m = rng.choice(hits)
        return text[:m.start()] + b + text[m.end():]
    if kind == "sentence":
        parts = re.split(r"(?<=[.!?])\s+", text)
        if len(parts) < 2 or not sentences:
            return None
        i = rng.randrange(len(parts))
        if rng.random() < 0.5:
            parts[i] = rng.choice(sentences)  # a sentence replaced by one from another narrative
        else:
            del parts[i]  # a sentence removed
        return " ".join(parts)
    raise ValueError(kind)


@dataclass(frozen=True)
class Triplet:
    anchor: str
    positive: str
    negative: str
    negative_kind: str


class TripletSampler:
    def __init__(self, pools: Pools, seed: int, real_edit_share: float = 0.5) -> None:
        self.p = pools
        self.rng = random.Random(seed)
        self.keys = sorted(pools.clean)
        self.with_edit = [k for k in self.keys if pools.edited.get(k)]
        self.real_edit_share = real_edit_share

    def sample(self) -> Triplet:
        rng = self.rng
        use_real = self.with_edit and rng.random() < self.real_edit_share
        key = rng.choice(self.with_edit if use_real else self.keys)
        clean = self.p.clean[key]
        anchor = self.p.digital.get(key, clean) if rng.random() < 0.5 else clean
        noisy = self.p.noisy.get(key) or []
        positive = rng.choice(noisy) if noisy and rng.random() < 0.8 else ocr_noise(anchor, rng)
        if use_real:
            kind, negative = rng.choice(self.p.edited[key])
            kind = "real:" + kind
        else:
            base = rng.choice(noisy) if noisy and rng.random() < 0.5 else clean
            got = synthetic_edit(base, rng, self.p.sentences)
            if got is None:
                return self.sample()
            kind, negative = "synthetic:" + got[0], got[1]
            if rng.random() < 0.3:
                negative = ocr_noise(negative, rng)
        return Triplet(anchor, positive, negative, kind)

    def batch(self, n: int) -> list[Triplet]:
        return [self.sample() for _ in range(n)]


def summarize(pools: Pools) -> dict[str, Any]:
    return {"digest": pools.digest(), **dict(pools.stats), "noisy_keys": len(pools.noisy),
            "digital_keys": len(pools.digital), "edited_keys": len(pools.edited),
            "sentences": len(pools.sentences)}


def iter_texts(pools: Pools) -> Iterable[str]:
    yield from pools.clean.values()
    for v in pools.noisy.values():
        yield from v
