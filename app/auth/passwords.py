"""Password hashing and rules (Phase 16, ASVS V6.2).

Hashing: Argon2id with the argon2-cffi defaults (time cost 3, 64 MiB memory, parallelism 4, the
RFC 9106 second recommended setting); a hash made with older settings is replaced at the next
successful sign-in. Rules: 12 to 128 characters, any characters (spaces and Unicode allowed, no
composition rules), not containing the user name or the system name (`CONTEXT_WORDS`), and not one of the 10,000 most common passwords
(`common_passwords.txt`: SecLists, Passwords/Common-Credentials/10k-most-common.txt, MIT licence,
fetched on 2026-11-12, SHA-256 68782d6a...0fdcce). The check is offline: the API has no
internet route, so an online breached-password service is not used (owner choice).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Words a guesser tries first for this system (ASVS V6.2.11). The user name is checked as well.
CONTEXT_WORDS = ("pramaan", "bmsit")
MIN_LENGTH = 12
MAX_LENGTH = 128
COMMON_FILE = Path(__file__).resolve().parent / "common_passwords.txt"

_hasher = PasswordHasher()


@lru_cache(maxsize=1)
def common_passwords() -> frozenset[str]:
    return frozenset(w.strip().casefold() for w in COMMON_FILE.read_text(encoding="utf-8").splitlines() if w.strip())


def problems(password: str, username: str = "") -> list[str]:
    """Plain-English reasons a new password is refused (empty when it is accepted)."""
    out = []
    if len(password) < MIN_LENGTH:
        out.append(f"Use at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        out.append(f"Use at most {MAX_LENGTH} characters.")
    folded = password.casefold()
    if username and username.casefold() in folded:
        out.append("Do not use your user name in the password.")
    if any(w in folded for w in CONTEXT_WORDS):
        out.append("Do not use the name of this system in the password.")
    if password.casefold() in common_passwords():
        out.append("This password is too common. Choose another.")
    return out


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify(stored_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    return _hasher.check_needs_rehash(stored_hash)


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    """A hash to check against when the user name is unknown, so the answer takes as long as for
    a real account (no user enumeration through timing)."""
    return _hasher.hash("not-a-real-account-password")
