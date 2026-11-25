"""Encrypt files stored before Phase 18 (task 7).

    docker compose exec api python -m app.crypto.migrate            encrypt what is not yet encrypted
    docker compose exec api python -m app.crypto.migrate --dry-run  only count

Originals are write-once (Object Lock, compliance mode), so an old plaintext object can be neither
overwritten nor deleted. For each one the tool:
1. reads it and checks its SHA-256 against the database (a mismatch is refused and reported: that
   file was changed in storage and must be investigated, not quietly encrypted);
2. writes an encrypted copy under `<key>.enc` (also write-once) and adds an `object_keys` row that
   points the old reference at the copy, so every reader gets the encrypted copy from then on.
The old plaintext object stays in storage until its retention ends; the tool lists how many remain.
Cleaned page images (derived bucket, not locked) are re-written encrypted in place.

It needs the API's token (encrypt) and storage access, so it runs inside the api container.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import sys
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..evidence.models import StorageObject
from ..evidence.storage import ObjectStore, b64
from . import envelope
from .store import UNVERSIONED, EncryptingObjectStore, latest_key_row


@dataclass
class Report:
    already: int = 0
    migrated: int = 0
    mismatched: list[str] = field(default_factory=list)
    derived_migrated: int = 0
    plaintext_left_in_storage: int = 0

    def lines(self) -> list[str]:
        return [f"originals already encrypted: {self.already}", f"originals encrypted now: {self.migrated}",
                f"refused (SHA-256 does not match the database): {len(self.mismatched)}",
                f"cleaned page images encrypted now: {self.derived_migrated}",
                f"old plaintext objects still in storage under their lock: {self.plaintext_left_in_storage}"]


def migrate_originals(sf: sessionmaker[Session], plain: ObjectStore, enc: EncryptingObjectStore, *,
                      dry_run: bool = False) -> Report:
    rep = Report()
    with sf() as s:
        objects = [(o.bucket, o.object_key, o.version_id, o.sha256, o.retain_until)
                   for o in s.scalars(select(StorageObject).order_by(StorageObject.created_at))]
    for bucket, key, version, sha, retain in objects:
        if bucket != plain.bucket:
            continue
        with sf() as s:
            row = latest_key_row(s, bucket, key, version)
        if row is not None:
            rep.already += 1
            if row.reason == "migrated":
                rep.plaintext_left_in_storage += 1
            continue
        data = plain.read(key, version)
        if envelope.is_encrypted(data):
            rep.already += 1
            continue
        if hashlib.sha256(data).hexdigest() != sha:
            rep.mismatched.append(f"{key}@{version}")
            continue
        if dry_run:
            rep.migrated += 1
            continue
        _copy_encrypted(enc, plain, key, version, data, retain)
        rep.migrated += 1
        rep.plaintext_left_in_storage += 1
    return rep


def _copy_encrypted(enc: EncryptingObjectStore, plain: ObjectStore, key: str, version: str, data: bytes,
                    retain: datetime) -> None:
    env = enc._env  # noqa: SLF001 - the migration is part of the encryption module
    blob, wrapped, kek_version = env.encrypt(data, plain.bucket, key, "migrate")
    copy = plain.put_original(f"{key}.enc", io.BytesIO(blob), size=len(blob), sha256=hashlib.sha256(blob).hexdigest(),
                              md5_b64=b64(hashlib.md5(blob, usedforsecurity=False).digest()),
                              media_type="application/octet-stream", retain_until=retain)
    env.record_key(bucket=plain.bucket, ref_key=key, version_id=version, stored_key=copy.key,
                   stored_version=copy.version_id, wrapped=wrapped, version=kek_version, blob=blob, reason="migrated")


def migrate_derived(sf: sessionmaker[Session], plain_derived, enc_derived, *, dry_run: bool = False) -> int:  # type: ignore[no-untyped-def]
    done = 0
    for key in plain_derived.keys():
        data = plain_derived.read(key)
        if envelope.is_encrypted(data):
            continue
        with sf() as s:
            if latest_key_row(s, plain_derived.bucket, key, UNVERSIONED) is not None:
                continue
        if not dry_run:
            enc_derived.put(key, data, "application/octet-stream")
        done += 1
    return done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.crypto.migrate", description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    from ..config import load_settings
    from ..db import get_engine, make_session_factory
    from ..evidence.storage import S3ObjectStore
    from ..legalhash.derived import S3DerivedStore
    from ..main import build_key_service
    from .store import EncryptingDerivedStore

    s = load_settings()
    sf = make_session_factory(get_engine(s))
    ks = build_key_service(s)
    plain, plain_d = S3ObjectStore.from_settings(s), S3DerivedStore.from_settings(s)
    rep = migrate_originals(sf, plain, EncryptingObjectStore(plain, ks, sf), dry_run=args.dry_run)
    rep.derived_migrated = migrate_derived(sf, plain_d, EncryptingDerivedStore(plain_d, ks, sf), dry_run=args.dry_run)
    print(("dry run: " if args.dry_run else "") + "; ".join(rep.lines()))
    for m in rep.mismatched:
        print(f"REFUSED, investigate: {m}", file=sys.stderr)
    return 1 if rep.mismatched else 0


if __name__ == "__main__":
    raise SystemExit(main())
