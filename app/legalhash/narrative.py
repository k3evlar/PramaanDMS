"""Narrative view for the narrative hash N (Phase 12, LEGAL_HASH_SPEC.md section 7).

N looks at the narrative text after its entities (dates, times, amounts, vehicle and section
numbers, other numbers, and names of persons in the fields) are replaced by typed placeholders,
because F already compares every entity exactly. What is left is the wording.

- `narrative_view` reads the narrative of a document from OCR pages: one `Sentence` per sentence,
  with the masked text, the raw text, its page, word boxes and lowest OCR confidence.
- `mask_sentences` does the same for plain text (the generator's clean narrative), used to
  build training data.
- `windows` groups sentences into overlapping chunks (3 sentences, stride 1).
- `align` lines up two chunk sequences in order (a sentence added or removed leaves a gap).
- `negation_counts` and `negation_flips`: the deterministic negation check. A different count of
  negation cues in an aligned sentence pair is a negation flip (Major, D42), whatever the
  learned model says.

No model here: the model that turns a chunk into bits is in `app/legalhash/narrative_model.py`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, TypeVar

from .fields import Page, Span, entity_spans, parse, person_names, sentence_ends

NARRATIVE_VERSION = "1"
PLACEHOLDER = {"date": "<DATE>", "time": "<TIME>", "amount": "<AMOUNT>", "vehicle": "<VEHICLE>",
               "section": "<SECTION>", "number": "<NUMBER>", "name": "<NAME>"}
WINDOW = 3
STRIDE = 1


@dataclass(frozen=True)
class Sentence:
    index: int
    masked: str
    raw: str
    page: int | None = None
    boxes: tuple[tuple[float, ...], ...] = ()
    conf: float | None = None


def mask(text: str, spans: Sequence[tuple[int, int, str]]) -> str:
    """`text` with each entity span replaced by its placeholder, spaces collapsed."""
    out, at = [], 0
    for a, b, etype in sorted(spans):
        out.append(text[at:a])
        out.append(PLACEHOLDER[etype])
        at = b
    out.append(text[at:])
    return re.sub(r"\s+", " ", "".join(out)).strip()


def _split(text: str) -> list[tuple[int, int]]:
    """(start, end) of each sentence: up to and including each sentence end, plus a last part."""
    cuts, start = [], 0
    for e in sentence_ends(text):
        cuts.append((start, e))
        start = e
    if text[start:].strip():
        cuts.append((start, len(text)))
    return [(a, b) for a, b in cuts if text[a:b].strip()]


def mask_sentences(sentences: Sequence[str], names: set[str]) -> list[Sentence]:
    """Clean text (one string per sentence) to masked sentences. `names` are normalized,
    case-folded person names, as in fields.person_names."""
    out = []
    for i, s in enumerate(sentences):
        out.append(Sentence(i, mask(s, entity_spans(s, names)), s.strip()))
    return out


def narrative_view(pages: list[Page], key: bytes, doc_type: str | None = None,
                   names: set[str] | None = None) -> list[Sentence] | None:
    """The narrative of an OCR'd document as masked sentences, or None when no narrative block
    was found (the label was not read). `names` adds person names to the ones read from the
    fields (training reads only the narrative page, so it passes the document's names)."""
    p = parse(pages, key, doc_type)
    if p.narrative is None:
        return None
    narr: Span = p.narrative
    text = narr.text
    spans = entity_spans(text, person_names(p.out.fields) | (names or set()))
    out = []
    for i, (a, b) in enumerate(_split(text)):
        inside = [(x - a, y - a, t) for x, y, t in spans if x >= a and y <= b]
        sub = narr.sub(a, b)
        ws = sub.words()
        out.append(Sentence(i, mask(text[a:b], inside), text[a:b].strip(),
                            page=min((pg for pg, _ in ws), default=None),
                            boxes=tuple((pg, *(round(c, 1) for c in w.display)) for pg, w in ws),
                            conf=round(min((w.conf for _, w in ws), default=1.0), 4)))
    return out


@dataclass(frozen=True)
class Chunk:
    index: int
    sentences: tuple[int, ...]
    text: str
    conf: float | None = None


def windows(sentences: Sequence[Sentence], size: int = WINDOW, stride: int = STRIDE) -> list[Chunk]:
    """Overlapping chunks of `size` sentences. A narrative shorter than `size` is one chunk."""
    if size < 1 or stride < 1:
        raise ValueError("size and stride must be at least 1")
    if not sentences:
        return []
    starts = list(range(0, max(1, len(sentences) - size + 1), stride))
    out = []
    for k, i in enumerate(starts):
        part = sentences[i:i + size]
        confs = [s.conf for s in part if s.conf is not None]
        out.append(Chunk(k, tuple(s.index for s in part), " ".join(s.masked for s in part),
                         min(confs) if confs else None))
    return out


T = TypeVar("T")
U = TypeVar("U")


@dataclass(frozen=True)
class Pair:
    a: int | None
    b: int | None
    cost: float


def align(a: Sequence[T], b: Sequence[U], cost: Callable[[T, U], float], gap: float = 0.5) -> list[Pair]:
    """Global alignment in order (Needleman-Wunsch, minimum total cost). A pair costs `cost`;
    an item left on one side costs `gap`. Ties prefer a match, then a gap in `b`."""
    n, m = len(a), len(b)
    INF = float("inf")
    d = [[INF] * (m + 1) for _ in range(n + 1)]
    back: list[list[str]] = [[""] * (m + 1) for _ in range(n + 1)]
    d[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            if i and j:
                c = d[i - 1][j - 1] + cost(a[i - 1], b[j - 1])
                if c < d[i][j]:
                    d[i][j], back[i][j] = c, "m"
            if i and d[i - 1][j] + gap < d[i][j]:
                d[i][j], back[i][j] = d[i - 1][j] + gap, "a"
            if j and d[i][j - 1] + gap < d[i][j]:
                d[i][j], back[i][j] = d[i][j - 1] + gap, "b"
    out: list[Pair] = []
    i, j = n, m
    while i or j:
        step = back[i][j]
        if step == "m":
            out.append(Pair(i - 1, j - 1, cost(a[i - 1], b[j - 1])))
            i, j = i - 1, j - 1
        elif step == "a":
            out.append(Pair(i - 1, None, gap))
            i -= 1
        else:
            out.append(Pair(None, j - 1, gap))
            j -= 1
    return out[::-1]


# Deterministic negation check (LEGAL_HASH_SPEC.md section 7, D42)

NEGATION_WORDS = ("not", "no", "never", "nor", "neither", "none", "nothing", "without", "cannot")
# "n't" contractions, also when OCR drops the apostrophe ("didnt"). Only real English
# contractions, so words such as "want" or "isn" are never counted.
_CONTRACTED = ("do", "does", "did", "is", "are", "was", "were", "has", "have", "had", "could", "would", "should",
               "must", "need", "might", "ca", "wo", "sha", "ai")
_NEG_RE = re.compile(r"\b(?:" + "|".join(NEGATION_WORDS) + r")\b|\b(?:" + "|".join(_CONTRACTED) + r")n['’`´]?t\b")


def negation_counts(text: str) -> int:
    """Number of negation cues in `text` (case-folded; curly and missing apostrophes allowed)."""
    return len(_NEG_RE.findall(text.casefold()))


@dataclass(frozen=True)
class NegationFlip:
    original_sentence: int
    candidate_sentence: int
    original_count: int
    candidate_count: int


def negation_flips(original: Sequence[Sentence], candidate: Sequence[Sentence],
                   similarity_gap: float = 0.6) -> list[NegationFlip]:
    """Aligned sentence pairs whose negation counts differ. Sentences are aligned by word
    overlap; a sentence that matches nothing (added or removed) is not a flip here."""
    def cost(x: Sentence, y: Sentence) -> float:
        return 1.0 - _word_overlap(x.masked, y.masked)

    flips = []
    for p in align(original, candidate, cost, gap=similarity_gap):
        if p.a is None or p.b is None:
            continue
        ca, cb = negation_counts(original[p.a].masked), negation_counts(candidate[p.b].masked)
        if ca != cb:
            flips.append(NegationFlip(original[p.a].index, candidate[p.b].index, ca, cb))
    return flips


# Deterministic word-swap check (Phase 12, D127). The learned hash tolerates single-word changes,
# because OCR misreads change single words too. But a misread almost always gives a non-word
# ("retuming"), while a real swap puts one real word in place of another ("brick" -> "knife").
# In an aligned sentence pair, a swap is a lexicon word on each side that has no close match
# (similarity below MATCH_RATIO) on the other side. Short words and function words are ignored.

MIN_WORD = 3
MATCH_RATIO = 0.75
STOPWORDS = frozenset(
    "the and was were had has have his her him she they them their this that these those with from into onto for "
    "but are been being did does done its our out who whom whose which what when where while then than there here "
    "also very just about after before over under upon some any all each both few more most other such only own "
    "same too can will would could should may might must shall not nor yet you your yours mine name".split())


def load_lexicon(vocab_file: Any) -> frozenset[str]:
    """Whole English words of a WordPiece vocabulary (no "##" pieces), case-folded."""
    from pathlib import Path

    words = Path(vocab_file).read_text(encoding="utf-8").split("\n")
    return frozenset(w.casefold() for w in words if w.isascii() and w.isalpha() and len(w) >= MIN_WORD)


def _content_words(text: str) -> list[str]:
    text = re.sub(r"<[A-Z]+>", " ", text)
    return [w for w in re.findall(r"[A-Za-z]+", text.casefold()) if len(w) >= MIN_WORD and w not in STOPWORDS]


def _unmatched(a: list[str], b: list[str]) -> list[str]:
    import difflib

    return [x for x in a if not any(x == y or difflib.SequenceMatcher(None, x, y).ratio() >= MATCH_RATIO for y in b)]


@dataclass(frozen=True)
class WordSwap:
    original_sentence: int
    candidate_sentence: int
    removed: tuple[str, ...]
    added: tuple[str, ...]


def word_swaps(original: Sequence[Sentence], candidate: Sequence[Sentence], lexicon: frozenset[str],
               similarity_gap: float = 0.6) -> list[WordSwap]:
    """Aligned sentence pairs where a real word was replaced by another real word."""
    def cost(x: Sentence, y: Sentence) -> float:
        return 1.0 - _word_overlap(x.masked, y.masked)

    out = []
    for p in align(original, candidate, cost, gap=similarity_gap):
        if p.a is None or p.b is None:
            continue
        wa, wb = _content_words(original[p.a].masked), _content_words(candidate[p.b].masked)
        removed = tuple(w for w in _unmatched(wa, wb) if w in lexicon)
        added = tuple(w for w in _unmatched(wb, wa) if w in lexicon)
        if removed and added:
            out.append(WordSwap(original[p.a].index, candidate[p.b].index, removed, added))
    return out


def _word_overlap(a: str, b: str) -> float:
    wa, wb = set(re.findall(r"\w+", a.casefold())), set(re.findall(r"\w+", b.casefold()))
    if not wa and not wb:
        return 1.0
    return len(wa & wb) / len(wa | wb)


def hamming(a: str, b: str) -> float:
    """Normalized Hamming distance of two bit strings of the same length (narrative hash codes)."""
    if len(a) != len(b):
        raise ValueError("codes differ in length")
    return sum(x != y for x, y in zip(a, b, strict=True)) / len(a)


def to_record(sentences: Sequence[Sentence]) -> list[dict[str, Any]]:
    return [{"index": s.index, "masked": s.masked, "page": s.page, "conf": s.conf} for s in sentences]
