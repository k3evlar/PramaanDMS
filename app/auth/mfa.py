"""Second factor: TOTP codes, backup codes and the stored secret (Phase 16, ASVS V6.5).

TOTP: RFC 6238 (pyotp), 30-second steps, 6 digits, SHA-1 (what authenticator apps support), one
step of clock drift either way. Each code works once: the step of the last accepted code is
stored, and a code from that step or an earlier one is refused (no replay).

Backup codes: ten random codes of 10 characters (about 50 bits each), shown once, stored as
SHA-256 hashes, each usable once.

The TOTP secret is stored encrypted with AES-256-GCM under a key derived from the server secret
PRAMAAN_AUTH_SECRET_KEY (moves to OpenBao in Phase 18).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime

import pyotp

STEP_SECONDS = 30
DRIFT_STEPS = 1
BACKUP_CODES = 10
ISSUER = "Pramaan DMS"
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0, 1, i, l, o: easy to type
_CODE_RE = re.compile(r"^\d{6}$")


def new_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, username: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=ISSUER)


def qr_svg(uri: str) -> str:
    """The provisioning URI as an inline SVG QR code (segno, D61)."""
    import segno

    return str(segno.make(uri, error="m").svg_inline(scale=5, border=2))


def step_of(now: datetime) -> int:
    return int(now.timestamp()) // STEP_SECONDS


def check_totp(secret: str, code: str, last_step: int | None, now: datetime) -> int | None:
    """The time step the code belongs to, or None when the code is wrong, too old or already used."""
    code = code.strip().replace(" ", "")
    if not _CODE_RE.match(code):
        return None
    totp = pyotp.TOTP(secret)
    now_step = step_of(now)
    for step in range(now_step - DRIFT_STEPS, now_step + DRIFT_STEPS + 1):
        if last_step is not None and step <= last_step:
            continue  # this code (or an earlier one) was used already
        if hmac.compare_digest(totp.at(step * STEP_SECONDS), code):
            return step
    return None


def new_backup_codes(n: int = BACKUP_CODES) -> list[str]:
    def one() -> str:
        raw = "".join(secrets.choice(_ALPHABET) for _ in range(10))
        return f"{raw[:5]}-{raw[5:]}"
    return [one() for _ in range(n)]


def normalize_backup_code(code: str) -> str:
    return re.sub(r"[^a-z0-9]", "", code.casefold())


def hash_backup_code(code: str) -> str:
    return hashlib.sha256(("pramaan-backup:" + normalize_backup_code(code)).encode()).hexdigest()


def looks_like_backup_code(code: str) -> bool:
    return len(normalize_backup_code(code)) == 10


# The stored TOTP secret (AES-256-GCM)

def _key(server_secret: str) -> bytes:
    return hashlib.sha256(("pramaan-totp-secret:" + server_secret).encode()).digest()


def seal_secret(secret: str, server_secret: str) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    ct = AESGCM(_key(server_secret)).encrypt(nonce, secret.encode(), b"totp")
    return base64.b64encode(nonce + ct).decode()


def open_secret(sealed: str, server_secret: str) -> str:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    raw = base64.b64decode(sealed)
    return AESGCM(_key(server_secret)).decrypt(raw[:12], raw[12:], b"totp").decode()
