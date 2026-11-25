"""Envelope encryption of one stored object (Phase 18).

Format of an encrypted object (all of it is what the storage holds):

    b"PRMENC1\\n" + header (one line of JSON) + b"\\n" + AES-256-GCM ciphertext with its 16-byte tag

The header holds the algorithm, the nonce, the KEK name and version, and the data key wrapped at the
time of writing (so a restored object can still be opened if the database row is lost; after a
rotation the database row holds the newer wrapping). The associated data binds the ciphertext to its
reference location (`pramaan-object:<bucket>/<key>`), so an object moved or swapped to another key
fails to decrypt. The cipher is the `cryptography` library's AESGCM; nothing here is a home-made cipher.
"""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"PRMENC1\n"
ALG = "AES-256-GCM"


class IntegrityError_(Exception):
    """The stored ciphertext does not open: changed, swapped or truncated. Deliberately not a
    StorageError: it is a sign of tampering, never retried as an outage (Phase 18 review, finding 1).
    Readers map it to the same answer as a SHA-256 mismatch."""


@dataclass(frozen=True)
class Header:
    alg: str
    nonce: bytes
    kek: str
    kek_version: int
    wrapped: str


def aad(bucket: str, ref_key: str) -> bytes:
    return f"pramaan-object:{bucket}/{ref_key}".encode()


def is_encrypted(blob: bytes) -> bool:
    return blob.startswith(MAGIC)


def seal(plaintext: bytes, dek: bytes, *, wrapped: str, kek: str, kek_version: int, assoc: bytes) -> bytes:
    nonce = os.urandom(12)
    header = json.dumps({"alg": ALG, "nonce": base64.b64encode(nonce).decode(), "kek": kek,
                         "kek_version": kek_version, "wrapped": wrapped}, sort_keys=True).encode()
    return MAGIC + header + b"\n" + AESGCM(dek).encrypt(nonce, plaintext, assoc)


def parse(blob: bytes) -> tuple[Header, bytes]:
    if not is_encrypted(blob):
        raise IntegrityError_("not an encrypted object")
    end = blob.find(b"\n", len(MAGIC))
    if end < 0:
        raise IntegrityError_("encrypted object has no header")
    try:
        h = json.loads(blob[len(MAGIC):end])
        header = Header(h["alg"], base64.b64decode(h["nonce"]), h["kek"], int(h["kek_version"]), h["wrapped"])
    except (ValueError, KeyError, TypeError) as e:
        raise IntegrityError_("encrypted object header is damaged") from e
    if header.alg != ALG or len(header.nonce) != 12:
        raise IntegrityError_("unsupported encryption header")
    return header, blob[end + 1:]


def open_blob(blob: bytes, dek: bytes, assoc: bytes) -> bytes:
    header, ct = parse(blob)
    try:
        return AESGCM(dek).decrypt(header.nonce, ct, assoc)
    except InvalidTag as e:
        raise IntegrityError_("stored object failed its integrity check (changed, swapped or truncated)") from e
