"""The live check of a stored original: its hash and its seal (Phase 23 and 24).

It reads the stored original, checks its SHA-256 against the one recorded at upload, and checks the seal's
signature and that the signed record still matches the stored version (`signature_check`). It is the check
shown on the seal screen, run on the bytes. The QR-sealed copy issue uses it before it builds a copy, and
every checkpoint of an issue, a download or a periodic re-check records its result (Phase 24).

Result names follow the verdict names: `equivalent` (hash and seal are good), `tampered` (the stored bytes or
the seal do not match), `inconclusive` (it could not be checked: storage or the key service did not answer, or
the version has no seal). A temporary failure is never reported as `tampered`.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..config import Settings
from ..crypto.envelope import IntegrityError_
from ..crypto.keys import KeyService
from ..evidence.models import DocumentVersion, StorageObject
from ..evidence.storage import ObjectStore, StorageError
from .models import Seal
from .service import signature_check

EQUIVALENT, TAMPERED, INCONCLUSIVE = "equivalent", "tampered", "inconclusive"


@dataclass
class LiveResult:
    result: str
    reasons: list[str] = field(default_factory=list)
    original: bytes | None = None  # the verified bytes, when the caller asked for them


def live_check(sf: sessionmaker[Session], store: ObjectStore, ks: KeyService | None, settings: Settings,
               version_id: uuid.UUID, keep_bytes: bool = False) -> LiveResult:
    with sf() as s:
        v = s.get(DocumentVersion, version_id)
        if v is None:
            return LiveResult(INCONCLUSIVE, ["no such version"])
        so = s.get(StorageObject, v.storage_object_id)
        assert so is not None
        key, storage_version, sha = so.object_key, so.version_id, v.sha256
        seal = s.scalar(select(Seal).where(Seal.document_version_id == v.id))
        if seal is not None:
            seal_ok, seal_reasons = signature_check(s, ks, v, seal)
        else:
            seal_ok, seal_reasons = False, ["the version has no seal"]
    try:
        data = store.read(key, storage_version)
    except IntegrityError_:
        return LiveResult(TAMPERED, ["the stored original failed its integrity check (changed or swapped in storage)"])
    except StorageError:
        return LiveResult(INCONCLUSIVE, ["storage did not answer, so the stored original was not checked"])
    except Exception:  # noqa: BLE001 - a key service outage while decrypting is not a finding about the file
        return LiveResult(INCONCLUSIVE, ["the stored original could not be read, so it was not checked"])
    reasons: list[str] = []
    result = EQUIVALENT
    if hashlib.sha256(data).hexdigest() != sha:
        result = TAMPERED
        reasons.append("the stored original does not match its recorded SHA-256")
    if seal is None:
        if result == EQUIVALENT:
            result = INCONCLUSIVE
        reasons += seal_reasons
    elif not seal_ok:
        temporary = any("key service" in r for r in seal_reasons)
        if result == EQUIVALENT:
            result = INCONCLUSIVE if temporary else TAMPERED
        reasons += seal_reasons
    return LiveResult(result, reasons, data if keep_bytes and result == EQUIVALENT else None)
