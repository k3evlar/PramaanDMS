"""BERT WordPiece tokenizer in plain Python, for the narrative hash in the worker (Phase 12).

The worker runs the narrative hash with ONNX Runtime and has no `transformers`, so it tokenizes
here. This follows the BERT tokenizer that MuRIL uses (cased: no lower-casing and no accent
removal): clean the text (drop control characters, turn whitespace into spaces), put spaces
around CJK characters, split on whitespace and punctuation, then greedy longest-match WordPiece
with the "##" prefix; a word longer than 100 characters or with no match is [UNK]. A test checks
that it gives the same ids as the Hugging Face tokenizer on every text used in training and
evaluation (tests/ml/test_narrative_hash.py).
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

MAX_WORD = 100


def _is_whitespace(ch: str) -> bool:
    return ch in (" ", "\t", "\n", "\r") or unicodedata.category(ch) == "Zs"


def _is_control(ch: str) -> bool:
    if ch in ("\t", "\n", "\r"):
        return False
    return unicodedata.category(ch) in ("Cc", "Cf")


def _is_punctuation(ch: str) -> bool:
    cp = ord(ch)
    if 33 <= cp <= 47 or 58 <= cp <= 64 or 91 <= cp <= 96 or 123 <= cp <= 126:
        return True
    return unicodedata.category(ch).startswith("P")


def _is_cjk(cp: int) -> bool:
    return (0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF or 0x20000 <= cp <= 0x2A6DF or 0x2A700 <= cp <= 0x2B73F
            or 0x2B740 <= cp <= 0x2B81F or 0x2B820 <= cp <= 0x2CEAF or 0xF900 <= cp <= 0xFAFF
            or 0x2F800 <= cp <= 0x2FA1F)


class WordPiece:
    def __init__(self, vocab_file: Path) -> None:
        tokens = vocab_file.read_text(encoding="utf-8").split("\n")
        if tokens and tokens[-1] == "":
            tokens = tokens[:-1]
        self.vocab = {t: i for i, t in enumerate(tokens)}
        self.unk = self.vocab["[UNK]"]
        self.cls = self.vocab["[CLS]"]
        self.sep = self.vocab["[SEP]"]
        self.pad = self.vocab["[PAD]"]

    def basic(self, text: str) -> list[str]:
        out: list[str] = []
        for ch in text:
            cp = ord(ch)
            if cp == 0 or cp == 0xFFFD or _is_control(ch):
                continue
            if _is_whitespace(ch):
                out.append(" ")
            elif _is_cjk(cp):
                out.extend((" ", ch, " "))
            else:
                out.append(ch)
        words: list[str] = []
        for tok in "".join(out).split():
            cur = ""
            for ch in tok:
                if _is_punctuation(ch):
                    if cur:
                        words.append(cur)
                        cur = ""
                    words.append(ch)
                else:
                    cur += ch
            if cur:
                words.append(cur)
        return words

    def word_ids(self, word: str) -> list[int]:
        if len(word) > MAX_WORD:
            return [self.unk]
        ids, start = [], 0
        while start < len(word):
            end, found = len(word), None
            while start < end:
                piece = word[start:end] if start == 0 else "##" + word[start:end]
                if piece in self.vocab:
                    found = self.vocab[piece]
                    break
                end -= 1
            if found is None:
                return [self.unk]
            ids.append(found)
            start = end
        return ids

    def ids(self, text: str) -> list[int]:
        """Token ids without [CLS] and [SEP]."""
        return [i for w in self.basic(text) for i in self.word_ids(w)]

    def encode(self, text: str, max_len: int) -> list[int]:
        """[CLS] ids [SEP], cut to max_len in total (as truncation=True does)."""
        return [self.cls, *self.ids(text)[:max_len - 2], self.sep]
