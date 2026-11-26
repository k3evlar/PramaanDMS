"""KEK rotation with re-wrap of every data key (Phase 18, task 5).

Runs only from an approved two-person request (`key.rotate`, app/access/approvals.py). Steps:
1. Transit makes a new version of `pramaan-kek`; new files use it from now on.
2. Every object's latest wrapped data key is re-wrapped under the new version by Transit's rewrap
   endpoint (the data key never leaves OpenBao), and a new `object_keys` row is added. Old rows stay.
3. Old KEK versions are kept for decryption only (Transit's default), so nothing becomes unreadable;
   the files themselves are not rewritten (originals are write-once).
Each step is recorded in `key_usage`. Running it again after a failure re-wraps whatever is still on
an older version, so it is safe to repeat.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .keys import KeyService
from .models import KeyUsage, ObjectKey


def latest_rows(s: Session) -> list[ObjectKey]:
    """The current key row of every encrypted object."""
    newest = (select(ObjectKey.bucket, ObjectKey.object_key, ObjectKey.version_id,
                     func.max(ObjectKey.created_at).label("at"))
              .group_by(ObjectKey.bucket, ObjectKey.object_key, ObjectKey.version_id).subquery())
    rows = s.scalars(select(ObjectKey).join(newest, (ObjectKey.bucket == newest.c.bucket)
                                            & (ObjectKey.object_key == newest.c.object_key)
                                            & (ObjectKey.version_id == newest.c.version_id)
                                            & (ObjectKey.created_at == newest.c.at)))
    best: dict[tuple[str, str, str], ObjectKey] = {}
    for r in rows:  # two rows with the same time: keep the higher KEK version
        k = (r.bucket, r.object_key, r.version_id)
        if k not in best or r.kek_version > best[k].kek_version:
            best[k] = r
    return list(best.values())


def rotate_kek(s: Session, ks: KeyService, *, actor: str) -> dict[str, Any]:
    """Rotate the KEK and re-wrap every data key in session `s` (the caller commits)."""
    old = ks.latest_version()
    new = ks.rotate()
    s.add(KeyUsage(operation="rotate", key_name=ks.kek_name, key_version=new, purpose="rotate", actor=actor))
    rewrapped = 0
    for row in latest_rows(s):
        if row.kek_version >= new:
            continue
        wrapped, version = ks.rewrap(row.wrapped_key)
        s.add(ObjectKey(bucket=row.bucket, object_key=row.object_key, version_id=row.version_id,
                        stored_key=row.stored_key, stored_version=row.stored_version, wrapped_key=wrapped,
                        kek_name=row.kek_name, kek_version=version, alg=row.alg,
                        ciphertext_sha256=row.ciphertext_sha256, ciphertext_size=row.ciphertext_size,
                        reason="rotated"))
        s.add(KeyUsage(operation="rewrap", key_name=ks.kek_name, key_version=version, purpose="rotate",
                       bucket=row.bucket, object_key=row.object_key, actor=actor))
        rewrapped += 1
    return {"key": ks.kek_name, "previous_version": old, "new_version": new, "data_keys_rewrapped": rewrapped,
            "note": "Old versions are kept for decryption only; new files use the new version."}


def rotate_signing_key(s: Session, ks: KeyService, key_name: str, *, actor: str) -> dict[str, Any]:
    """Rotate a signing key such as `pramaan-seal` (Phase 19). A new version signs new seals; old versions
    stay in the key service, so every seal signed earlier still verifies (it names its key version).
    Phase 20: the same for `pramaan-ledger`; old tree heads and log entries still verify the same way."""
    old = max(ks.public_keys(key_name))
    new = ks.rotate_key(key_name)
    s.add(KeyUsage(operation="rotate", key_name=key_name, key_version=new, purpose="rotate", actor=actor))
    return {"key": key_name, "previous_version": old, "new_version": new,
            "note": "Signatures made with older versions still verify; new signatures use the new version."}
