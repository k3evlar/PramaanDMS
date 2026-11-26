"""Merkle tree hash, inclusion proofs and consistency proofs, as in RFC 6962 section 2.1 (Phase 20).

    leaf hash   = SHA-256(0x00 || leaf bytes)
    node hash   = SHA-256(0x01 || left || right)
    MTH({})     = SHA-256("")                        (the empty tree)
    MTH(D[n])   = node(MTH(D[0:k]), MTH(D[k:n]))     k = the largest power of two smaller than n

The tree works for any size, not only powers of two. This is a data structure over SHA-256; no
cipher is implemented here. `tools/verify_ledger.py` is a second, separately written
implementation (it imports nothing from `app/`); tests/app/test_ledger_merkle.py checks both
against a brute-force recomputation from the definition.

Proofs:
- inclusion proof (audit path) of leaf `index` in the tree of `size` leaves: RFC 6962 2.1.1.
- consistency proof between an older tree of `first` leaves and a newer one of `second` leaves:
  RFC 6962 2.1.2. Checking both follows the algorithms of RFC 9162 section 2.1.3.2 and 2.1.4.2.

Hashes here are raw bytes; the API and the files show them as lowercase hex.
"""

from __future__ import annotations

import hashlib

HASH_LEN = 32


def sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def leaf_hash(data: bytes) -> bytes:
    return sha256(b"\x00" + data)


def node_hash(left: bytes, right: bytes) -> bytes:
    return sha256(b"\x01" + left + right)


EMPTY_ROOT = sha256(b"")


def split_point(n: int) -> int:
    """The largest power of two strictly smaller than n (n >= 2)."""
    if n < 2:
        raise ValueError("a split needs at least two leaves")
    return 1 << ((n - 1).bit_length() - 1)


class MerkleTree:
    """A tree over a list of leaf hashes. Subtree hashes are remembered, so asking for the root of
    many sizes (every tree head) costs about log(n) new hashes each."""

    def __init__(self, leaf_hashes: list[bytes]) -> None:
        for h in leaf_hashes:
            if len(h) != HASH_LEN:
                raise ValueError("a leaf hash must be 32 bytes")
        self.leaves = leaf_hashes
        self._memo: dict[tuple[int, int], bytes] = {}

    @property
    def size(self) -> int:
        return len(self.leaves)

    def _mth(self, start: int, end: int) -> bytes:
        """MTH(D[start:end])."""
        n = end - start
        if n == 0:
            return EMPTY_ROOT
        if n == 1:
            return self.leaves[start]
        key = (start, end)
        hit = self._memo.get(key)
        if hit is None:
            k = split_point(n)
            hit = node_hash(self._mth(start, start + k), self._mth(start + k, end))
            self._memo[key] = hit
        return hit

    def root(self, size: int | None = None) -> bytes:
        size = self.size if size is None else size
        if not 0 <= size <= self.size:
            raise ValueError("tree size out of range")
        return self._mth(0, size)

    def inclusion_proof(self, index: int, size: int) -> list[bytes]:
        """PATH(index, D[size]) of RFC 6962 2.1.1."""
        if not 0 <= index < size <= self.size:
            raise ValueError("index or size out of range")

        def path(m: int, start: int, end: int) -> list[bytes]:
            n = end - start
            if n == 1:
                return []
            k = split_point(n)
            if m < k:
                return path(m, start, start + k) + [self._mth(start + k, end)]
            return path(m - k, start + k, end) + [self._mth(start, start + k)]

        return path(index, 0, size)

    def consistency_proof(self, first: int, second: int) -> list[bytes]:
        """PROOF(first, D[second]) of RFC 6962 2.1.2."""
        if not 1 <= first <= second <= self.size:
            raise ValueError("sizes out of range")

        def sub(m: int, start: int, end: int, complete: bool) -> list[bytes]:
            n = end - start
            if m == n:
                return [] if complete else [self._mth(start, end)]
            k = split_point(n)
            if m <= k:
                return sub(m, start, start + k, complete) + [self._mth(start + k, end)]
            return sub(m - k, start + k, end, False) + [self._mth(start, start + k)]

        return sub(first, 0, second, True)


def verify_inclusion(leaf: bytes, index: int, size: int, proof: list[bytes], root: bytes) -> bool:
    """RFC 9162 2.1.3.2. `leaf` is the leaf hash. True only if the proof leads to `root`."""
    if not 0 <= index < size or any(len(p) != HASH_LEN for p in proof) or len(leaf) != HASH_LEN:
        return False
    fn, sn = index, size - 1
    r = leaf
    for p in proof:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            r = node_hash(p, r)
            if not fn & 1:
                while not fn & 1 and fn != 0:
                    fn >>= 1
                    sn >>= 1
        else:
            r = node_hash(r, p)
        fn >>= 1
        sn >>= 1
    return sn == 0 and r == root


def verify_consistency(first: int, second: int, first_root: bytes, second_root: bytes,
                       proof: list[bytes]) -> bool:
    """RFC 9162 2.1.4.2: the tree of `second` leaves with root `second_root` extends the tree of
    `first` leaves with root `first_root`."""
    if not 1 <= first <= second or any(len(p) != HASH_LEN for p in proof):
        return False
    if first == second:
        return not proof and first_root == second_root
    path = list(proof)
    if first & (first - 1) == 0:  # the old tree is a complete subtree: its root starts the path
        path.insert(0, first_root)
    if not path:
        return False
    fn, sn = first - 1, second - 1
    while fn & 1:
        fn >>= 1
        sn >>= 1
    fr = sr = path[0]
    for c in path[1:]:
        if sn == 0:
            return False
        if fn & 1 or fn == sn:
            fr = node_hash(c, fr)
            sr = node_hash(c, sr)
            if not fn & 1:
                while not fn & 1 and fn != 0:
                    fn >>= 1
                    sn >>= 1
        else:
            sr = node_hash(sr, c)
        fn >>= 1
        sn >>= 1
    return sn == 0 and fr == first_root and sr == second_root
