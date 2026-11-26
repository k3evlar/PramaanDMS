"""Phase 20: the Merkle tree (RFC 6962 section 2.1) against a brute-force recomputation from the
definition, and against the separately written verifier in tools/verify_ledger.py.

No published test vectors are used: only values this repo can recompute (hashlib) are asserted."""

from __future__ import annotations

import hashlib
import importlib.util
from itertools import product
from pathlib import Path
from typing import Any

import pytest

from app.ledger.merkle import (EMPTY_ROOT, MerkleTree, leaf_hash, node_hash, split_point, verify_consistency,
                               verify_inclusion)

ROOT = Path(__file__).resolve().parents[2]


def _load_verifier() -> Any:
    spec = importlib.util.spec_from_file_location("verify_ledger_tool", ROOT / "tools" / "verify_ledger.py")
    mod = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


V = _load_verifier()


def leaves(n: int) -> list[bytes]:
    return [leaf_hash(f"leaf-{i}".encode()) for i in range(n)]


def reference_mth(hs: list[bytes]) -> bytes:
    """MTH written from the RFC text with plain recursion and no memory."""
    if not hs:
        return hashlib.sha256(b"").digest()
    if len(hs) == 1:
        return hs[0]
    k = 1
    while k * 2 < len(hs):
        k *= 2
    return hashlib.sha256(b"\x01" + reference_mth(hs[:k]) + reference_mth(hs[k:])).digest()


def test_hash_prefixes_are_the_rfc_ones() -> None:
    assert leaf_hash(b"") == hashlib.sha256(b"\x00").digest()
    assert leaf_hash(b"abc") == hashlib.sha256(b"\x00abc").digest()
    a, b = leaf_hash(b"a"), leaf_hash(b"b")
    assert node_hash(a, b) == hashlib.sha256(b"\x01" + a + b).digest()
    assert EMPTY_ROOT == hashlib.sha256(b"").digest()
    assert leaf_hash(b"x") != node_hash(b"", b"")  # the prefixes keep leaves and nodes apart


def test_split_point() -> None:
    assert [split_point(n) for n in (2, 3, 4, 5, 8, 9, 16, 17)] == [1, 2, 2, 4, 4, 8, 8, 16]
    with pytest.raises(ValueError):
        split_point(1)


def test_roots_for_every_size_match_the_definition() -> None:
    hs = leaves(70)
    tree = MerkleTree(hs)
    for n in range(0, 71):
        assert tree.root(n) == reference_mth(hs[:n]), n
        assert V.mth(hs[:n]) == reference_mth(hs[:n]), n


def test_inclusion_proofs_verify_for_every_index_and_size() -> None:
    hs = leaves(40)
    tree = MerkleTree(hs)
    for size in range(1, 41):
        root = reference_mth(hs[:size])
        for i in range(size):
            proof = tree.inclusion_proof(i, size)
            assert verify_inclusion(hs[i], i, size, proof, root), (i, size)
            p = V._Proof(list(proof))
            assert V.root_from_inclusion(i, size, hs[i], p) == root and p.done(), (i, size)


def test_inclusion_proof_lengths_are_logarithmic() -> None:
    tree = MerkleTree(leaves(1000))
    assert max(len(tree.inclusion_proof(i, 1000)) for i in (0, 1, 499, 999)) <= 10
    assert tree.inclusion_proof(0, 1) == []


def test_a_changed_inclusion_proof_fails() -> None:
    hs = leaves(13)
    tree = MerkleTree(hs)
    root, proof = tree.root(), tree.inclusion_proof(5, 13)
    assert verify_inclusion(hs[5], 5, 13, proof, root)
    for j in range(len(proof)):
        bad = list(proof)
        bad[j] = bytes([bad[j][0] ^ 1]) + bad[j][1:]
        assert not verify_inclusion(hs[5], 5, 13, bad, root)
    assert not verify_inclusion(hs[5], 5, 13, proof[:-1], root)
    assert not verify_inclusion(hs[5], 5, 13, proof + [proof[0]], root)
    assert not verify_inclusion(hs[6], 5, 13, proof, root)  # wrong leaf
    assert not verify_inclusion(hs[5], 4, 13, proof, root)  # wrong index
    # (a wrong size can give the same shape of path: the size is bound by the signed tree head, not by the root)
    assert not verify_inclusion(hs[5], 5, 13, proof, bytes(32))  # wrong root
    assert not verify_inclusion(hs[5], 13, 13, proof, root)  # index out of range
    assert not verify_inclusion(hs[5], 5, 13, [b"short"], root)


def test_consistency_proofs_verify_for_every_pair() -> None:
    hs = leaves(36)
    tree = MerkleTree(hs)
    for first, second in product(range(1, 37), repeat=2):
        if first > second:
            continue
        r1, r2 = reference_mth(hs[:first]), reference_mth(hs[:second])
        proof = tree.consistency_proof(first, second)
        assert verify_consistency(first, second, r1, r2, proof), (first, second)
        p = V._Proof(list(proof))
        old, new = V.roots_from_consistency(first, second, r1, p)
        assert (old, new) == (r1, r2) and p.done(), (first, second)
        if first == second:
            assert proof == []


def test_a_changed_consistency_proof_fails() -> None:
    hs = leaves(21)
    tree = MerkleTree(hs)
    r1, r2 = tree.root(6), tree.root(21)
    proof = tree.consistency_proof(6, 21)
    assert verify_consistency(6, 21, r1, r2, proof)
    for j in range(len(proof)):
        bad = list(proof)
        bad[j] = bytes([bad[j][0] ^ 1]) + bad[j][1:]
        assert not verify_consistency(6, 21, r1, r2, bad)
    assert not verify_consistency(6, 21, r1, r2, proof[:-1])
    assert not verify_consistency(6, 21, r1, r2, proof + [proof[0]])
    assert not verify_consistency(6, 21, bytes(32), r2, proof)
    assert not verify_consistency(6, 21, r1, bytes(32), proof)
    assert not verify_consistency(7, 21, r1, r2, proof)
    assert not verify_consistency(0, 21, r1, r2, proof)


def test_a_rewritten_history_is_not_consistent() -> None:
    """Two logs that differ in an old leaf: the newer root does not extend the older head."""
    a = [leaf_hash(f"e{i}".encode()) for i in range(10)]
    b = list(a)
    b[2] = leaf_hash(b"forged")
    old_head = MerkleTree(a).root(8)
    forged = MerkleTree(b)
    proof = forged.consistency_proof(8, 10)
    assert not verify_consistency(8, 10, old_head, forged.root(10), proof)


def test_tree_rejects_bad_input() -> None:
    with pytest.raises(ValueError):
        MerkleTree([b"short"])
    t = MerkleTree(leaves(3))
    for call in (lambda: t.root(4), lambda: t.inclusion_proof(3, 3), lambda: t.inclusion_proof(0, 4),
                 lambda: t.consistency_proof(0, 3), lambda: t.consistency_proof(2, 4), lambda: t.consistency_proof(3, 2)):
        with pytest.raises(ValueError):
            call()


def test_the_memory_keeps_roots_correct_when_asked_out_of_order() -> None:
    hs = leaves(50)
    tree = MerkleTree(hs)
    for n in (50, 7, 33, 1, 32, 49, 2):
        assert tree.root(n) == reference_mth(hs[:n])
