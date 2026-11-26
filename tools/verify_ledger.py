#!/usr/bin/env python
"""Standalone checker for the Pramaan transparency log (Phase 20).

This file does not import anything from `app/`. It is a second, separately written implementation
of the RFC 6962 section 2.1 tree and of the signed messages, so a mistake in the server code would
not be repeated here. It needs Python 3.11+ and the `cryptography` package for Ed25519 only.

Each command reads JSON files saved from the API (or an exported tree head file) and prints
`OK ...` or `FAIL: <reason>`. Exit code 0 for OK, 1 for FAIL, 2 for a usage or file error.

    verify_ledger.py head        --head H.json --pubkey K.json
    verify_ledger.py export      --file sth_2026-11-27.json --pubkey K.json [--kept KEPT]
    verify_ledger.py inclusion   --proof P.json --pubkey K.json
    verify_ledger.py consistency --proof C.json --pubkey K.json [--kept KEPT]
    verify_ledger.py leaves      --entries E.json [E2.json ...] --head H.json --pubkey K.json

Trust (M4 review fix). A check is only as good as what it is pinned to:
- `--pubkey K.json` is the public key file you trust: one you saved when the log started, or got from a
  channel other than the server. `--keys` is the old name; it is still accepted and prints a warning,
  because a key file fetched from the server being checked proves nothing about that server.
  `export` and `consistency` need `--pubkey`. The key inside an export file is used only with the explicit
  flag `--use-embedded-key`, with a warning (the file under test would vouch for itself).
- `--kept KEPT` is a tree head the Auditor kept earlier: an export file `sth_*.json`, a tree head file, or
  `heads.jsonl` (the last line, or the line of `--kept-size N`). With `consistency`, the first size and
  root come from this file, not from the server's answer: a log that was rewritten and signed again gives
  a proof that is consistent with itself, but not with the head you kept. With `export`, a head of the same
  size must have the same root.

Inputs
- H.json: GET /ledger/tree-head (or an object with "tree_head"), or the tree head itself.
- K.json: GET /ledger/public-keys, or an exported file's "public_keys" (any object that has a
  "versions" list of {"version", "public_key_base64"} somewhere inside it).
- P.json: the response of GET /ledger/proof/inclusion or /ledger/proof/consistency.
- E.json: responses of GET /ledger/entries (together they must cover index 0 up to the head's size).

Formats (docs/TRANSPARENCY_LOG.md):
  leaf hash = SHA-256(0x00 || leaf data bytes); node hash = SHA-256(0x01 || left || right).
  entry message = "pramaan-ledger-entry-v1\\nleaf_index=I\\nleaf_hash=<hex>\\n"
  head message  = "pramaan-ledger-sth-v1\\ntree_size=N\\nroot_hash=<hex>\\ntimestamp=<ISO>\\n"
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
from typing import Any


class Fail(Exception):
    pass


# -- hashing and the tree, written from RFC 6962 section 2.1 ----------------------------------------

def _h(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def leaf_hash(data: bytes) -> bytes:
    return _h(b"\x00" + data)


def node(left: bytes, right: bytes) -> bytes:
    return _h(b"\x01" + left + right)


def _k(n: int) -> int:
    """Largest power of two strictly below n."""
    k = 1
    while k * 2 < n:
        k *= 2
    return k


def mth(leaves: list[bytes]) -> bytes:
    """Merkle Tree Hash of already hashed leaves, straight from the definition."""
    n = len(leaves)
    if n == 0:
        return _h(b"")
    if n == 1:
        return leaves[0]
    k = _k(n)
    return node(mth(leaves[:k]), mth(leaves[k:]))


class _Proof:
    """Consumes proof hashes from the front, in the order the server lists them."""

    def __init__(self, items: list[bytes]) -> None:
        self.items, self.pos = items, 0

    def take(self) -> bytes:
        if self.pos >= len(self.items):
            raise Fail("the proof is too short")
        v = self.items[self.pos]
        self.pos += 1
        return v

    def done(self) -> bool:
        return self.pos == len(self.items)


def root_from_inclusion(index: int, size: int, leaf: bytes, p: _Proof) -> bytes:
    """Rebuild the root of a tree of `size` leaves from the leaf at `index` and its audit path."""
    if size == 1:
        return leaf
    k = _k(size)
    if index < k:
        left = root_from_inclusion(index, k, leaf, p)
        return node(left, p.take())
    right = root_from_inclusion(index - k, size - k, leaf, p)
    return node(p.take(), right)


def roots_from_consistency(m: int, n: int, first_root: bytes, p: _Proof, whole: bool = True) -> tuple[bytes, bytes]:
    """Rebuild (old root, new root) for the first m leaves and all n leaves from a consistency proof."""
    if m == n:
        if whole:
            return first_root, first_root
        h = p.take()
        return h, h
    k = _k(n)
    if m <= k:
        old, new = roots_from_consistency(m, k, first_root, p, whole)
        return old, node(new, p.take())
    old, new = roots_from_consistency(m - k, n - k, first_root, p, False)
    sib = p.take()
    return node(sib, old), node(sib, new)


# -- signatures ------------------------------------------------------------------------------------

def _hex32(value: Any, what: str) -> bytes:
    try:
        b = bytes.fromhex(value)
    except (TypeError, ValueError):
        raise Fail(f"{what} is not hexadecimal") from None
    if len(b) != 32:
        raise Fail(f"{what} is not 32 bytes")
    return b


def find_keys(obj: Any) -> dict[int, bytes]:
    """Public keys by version, from any JSON object that holds a "versions" list."""
    found: dict[int, bytes] = {}

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            vs = o.get("versions")
            if isinstance(vs, list):
                for v in vs:
                    if isinstance(v, dict) and "version" in v and "public_key_base64" in v:
                        found[int(v["version"])] = base64.b64decode(v["public_key_base64"])
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)

    walk(obj)
    if not found:
        raise Fail("no public keys found in the keys file")
    return found


def _check_sig(keys: dict[int, bytes], version: int, signature_b64: str, message: bytes, what: str) -> None:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    raw = keys.get(version)
    if raw is None:
        raise Fail(f"{what}: no public key for key version {version}")
    try:
        Ed25519PublicKey.from_public_bytes(raw).verify(base64.b64decode(signature_b64, validate=True), message)
    except (InvalidSignature, ValueError):
        raise Fail(f"{what}: the signature does not verify") from None


def as_head(obj: Any) -> dict[str, Any]:
    head = obj.get("tree_head", obj) if isinstance(obj, dict) else None
    if not isinstance(head, dict) or "tree_size" not in head or "root_hash" not in head:
        raise Fail("not a tree head")
    return head


def check_head(head: dict[str, Any], keys: dict[int, bytes]) -> bytes:
    """Verify the signature of a tree head. Returns its root hash."""
    root = _hex32(head["root_hash"], "root_hash")
    msg = (f"pramaan-ledger-sth-v1\ntree_size={int(head['tree_size'])}\nroot_hash={head['root_hash']}\n"
           f"timestamp={head['timestamp']}\n").encode("ascii")
    _check_sig(keys, int(head["key_version"]), head["signature"], msg, f"tree head of size {head['tree_size']}")
    return root


# -- commands --------------------------------------------------------------------------------------

class Usage(Exception):
    pass


def trusted_keys(a: argparse.Namespace, embedded: Any = None) -> dict[int, bytes]:
    """The public keys to check with: the trusted file, or (with a warning) the old --keys, or (only with the
    explicit flag, and with a warning) the keys inside the file under test."""
    if a.pubkey:
        return find_keys(_load(a.pubkey))
    if a.keys:
        print("WARNING: --keys was used. A key file taken from the server being checked proves nothing about it; "
              "use --pubkey with a file from a trusted source.", file=sys.stderr)
        return find_keys(_load(a.keys))
    if embedded is not None and a.use_embedded_key:
        print("WARNING: the public key inside the file under test was used, so the file vouches for itself. "
              "Use --pubkey with a file from a trusted source.", file=sys.stderr)
        return find_keys(embedded)
    raise Usage("give --pubkey FILE: a public key file from a trusted source")


def load_kept(a: argparse.Namespace, keys: dict[int, bytes]) -> dict[str, Any]:
    """The head the Auditor kept: an export file, a tree head file, or heads.jsonl. Its signature is checked."""
    try:
        with open(a.kept, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        print(f"cannot read {a.kept}: {type(e).__name__}", file=sys.stderr)
        raise SystemExit(2) from None
    try:
        head = as_head(json.loads(text))
    except ValueError:
        heads = []
        for line in text.splitlines():
            if line.strip():
                try:
                    heads.append(as_head(json.loads(line)))
                except (ValueError, Fail):
                    raise Fail("the kept file has a line that is not a tree head") from None
        if a.kept_size is not None:
            heads = [h for h in heads if int(h["tree_size"]) == a.kept_size]
        if not heads:
            raise Fail("the kept file has no tree head" + (f" of size {a.kept_size}" if a.kept_size else ""))
        head = heads[-1]
    if int(head["tree_size"]) < 1:
        raise Fail("the kept tree head is empty")
    check_head(head, keys)
    return head


def cmd_head(a: argparse.Namespace) -> str:
    head, keys = as_head(_load(a.head)), trusted_keys(a)
    check_head(head, keys)
    return f"tree head of size {head['tree_size']} has a valid signature (key version {head['key_version']})"


def cmd_export(a: argparse.Namespace) -> str:
    doc = _load(a.file)
    if doc.get("format") != "pramaan-sth-export-v1":
        raise Fail("not a Pramaan tree head export file")
    head = as_head(doc)
    keys = trusted_keys(a, doc.get("public_keys"))
    check_head(head, keys)
    note = ""
    if a.kept:
        kept = load_kept(a, keys)
        ks, es = int(kept["tree_size"]), int(head["tree_size"])
        if ks == es:
            if kept["root_hash"] != head["root_hash"]:
                raise Fail(f"the kept head and this export are both of size {es} but have different roots: "
                           "two different histories were signed")
            note = f"; same size and root as the kept head of size {ks}"
        elif es < ks and head["timestamp"] > kept["timestamp"]:
            raise Fail(f"this export is newer than the kept head but smaller ({es} against {ks}): the log shrank")
        else:
            note = (f"; the kept head is of size {ks}: run `consistency --kept` with a proof between the two "
                    "sizes to connect them")
    return (f"export of {doc['exported_at']}: tree head of size {head['tree_size']}, root {head['root_hash']}, "
            f"signature valid{note}")


def cmd_inclusion(a: argparse.Namespace) -> str:
    proof, keys = _load(a.proof), trusted_keys(a)
    head = as_head(proof)
    size, index = int(proof["tree_size"]), int(proof["index"])
    if int(head["tree_size"]) != size:
        raise Fail("the tree head is not of the size the proof is for")
    root = check_head(head, keys)
    if not 0 <= index < size:
        raise Fail("index out of range")
    try:
        data = proof["leaf_data"].encode("ascii")
    except UnicodeEncodeError:
        raise Fail("leaf data is not ASCII") from None
    leaf = leaf_hash(data)
    if leaf.hex() != proof["leaf_hash"]:
        raise Fail("the leaf data does not hash to the leaf hash")
    try:
        leaf_doc = json.loads(data)
    except ValueError:
        raise Fail("leaf data is not JSON") from None
    if leaf_doc.get("index") != index:
        raise Fail("the leaf data names a different index")
    p = _Proof([_hex32(x, "a proof hash") for x in proof["proof"]])
    if root_from_inclusion(index, size, leaf, p) != root or not p.done():
        raise Fail("the proof does not lead to the signed root")
    return f"entry {index} is in the tree of size {size}; root {head['root_hash']} is signed"


def cmd_consistency(a: argparse.Namespace) -> str:
    proof, keys = _load(a.proof), trusted_keys(a)
    m, n = int(proof["first"]), int(proof["second"])
    h1, h2 = proof["first_head"], proof["second_head"]
    if int(h1["tree_size"]) != m or int(h2["tree_size"]) != n or not 1 <= m <= n:
        raise Fail("the tree heads are not of the sizes the proof is for")
    r1, r2 = check_head(h1, keys), check_head(h2, keys)
    pinned = ""
    if a.kept:
        # The first size and root come from the head the Auditor kept, not from the server's answer.
        kept = load_kept(a, keys)
        if int(kept["tree_size"]) != m:
            raise Fail(f"the proof starts at size {m} but the kept head is of size {kept['tree_size']}")
        r1 = _hex32(kept["root_hash"], "the kept root_hash")
        pinned = f" (the first root is the kept one, {kept['root_hash']})"
    p = _Proof([_hex32(x, "a proof hash") for x in proof["proof"]])
    old, new = roots_from_consistency(m, n, r1, p)
    if not p.done():
        raise Fail("the proof is too long")
    if old != r1 or new != r2:
        raise Fail("the proof does not connect the two signed roots")
    return f"the tree of size {n} extends the tree of size {m}; both roots are signed{pinned}"


def cmd_leaves(a: argparse.Namespace) -> str:
    head, keys = as_head(_load(a.head)), trusted_keys(a)
    size = int(head["tree_size"])
    root = check_head(head, keys)
    entries: dict[int, dict[str, Any]] = {}
    for path in a.entries:
        for e in _load(path)["entries"]:
            entries[int(e["index"])] = e
    hashes: list[bytes] = []
    for i in range(size):
        e = entries.get(i)
        if e is None:
            raise Fail(f"entry {i} is missing from the files")
        data = e["leaf_data"].encode("ascii")
        lh = leaf_hash(data)
        if lh.hex() != e["leaf_hash"]:
            raise Fail(f"entry {i}: the leaf data does not hash to the leaf hash")
        if json.loads(data).get("index") != i:
            raise Fail(f"entry {i}: the leaf data names a different index")
        msg = f"pramaan-ledger-entry-v1\nleaf_index={i}\nleaf_hash={e['leaf_hash']}\n".encode("ascii")
        _check_sig(keys, int(e["key_version"]), e["signature"], msg, f"entry {i}")
        hashes.append(lh)
    if mth(hashes) != root:
        raise Fail("the root computed from the leaves is not the signed root")
    return f"all {size} entries are valid and give the signed root {head['root_hash']}"


def _load(path: str) -> Any:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print(f"cannot read {path}: {type(e).__name__}", file=sys.stderr)
        raise SystemExit(2) from None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Check the Pramaan transparency log without the server code.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn, opts, kept in (("head", cmd_head, ("head",), False), ("export", cmd_export, ("file",), True),
                                 ("inclusion", cmd_inclusion, ("proof",), False),
                                 ("consistency", cmd_consistency, ("proof",), True),
                                 ("leaves", cmd_leaves, ("entries", "head"), False)):
        p = sub.add_parser(name)
        for o in opts:
            p.add_argument(f"--{o}", required=True, nargs="+" if o == "entries" else None)
        p.add_argument("--pubkey", help="public key file you trust")
        p.add_argument("--keys", help="old name of --pubkey (prints a warning)")
        if name == "export":
            p.add_argument("--use-embedded-key", action="store_true",
                           help="trust the key inside the export file itself (prints a warning)")
        else:
            p.set_defaults(use_embedded_key=False)
        if kept:
            p.add_argument("--kept", help="a tree head you kept: export file, tree head file or heads.jsonl")
            p.add_argument("--kept-size", type=int, help="with heads.jsonl: use the line of this tree size")
        else:
            p.set_defaults(kept=None, kept_size=None)
        p.set_defaults(fn=fn)
    args = ap.parse_args(argv)
    try:
        print("OK " + args.fn(args))
        return 0
    except Usage as e:
        print(f"usage error: {e}", file=sys.stderr)
        return 2
    except Fail as e:
        print(f"FAIL: {e}")
        return 1
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        print(f"FAIL: the input is not in the expected format ({type(e).__name__})")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
