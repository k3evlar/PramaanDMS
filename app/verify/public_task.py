"""The public check job (worker side, Phase 23). Called by the `pramaan.public_check` Celery task.

1. Read the uploaded files from short-lived storage and look for a QR on every page (OpenCV).
2. No Pramaan QR: outcome `no_qr`. A Pramaan QR that is malformed, signed by an unknown key version, has a bad
   signature, names a copy this server did not issue, or does not match that copy's stored record (document,
   version, record hash, key version, signature) or the version's current seal: outcome `qr_invalid`.
3. A valid QR: the upload becomes a candidate of the version the copy was issued for. The normal verify job
   (app/verify/task.py, the Legal Hash) compares the photographed content with the stored field map of that
   version, not only the QR. A good QR copied onto another document therefore gives a critical change.
4. The verdict becomes one public outcome (app/verify/public.py). The result row, the custody event
   `public.verified` and the integrity checkpoint are written in one transaction.
5. The files are deleted from short-lived storage when the job ends, whatever the result.

The candidate row and the verdict are the same rows a staff check makes, so a member of the case sees the full
change list on the verification screen. The photo itself is not kept (D189).
"""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..crypto.keys import KeyError_
from ..custody.events import record
from ..evidence.models import Document, DocumentVersion, Verdict
from ..evidence.storage import ObjectStore
from ..legalhash.models import QUEUED, FieldMap, ProcessingJob
from ..legalhash.ocr_task import TRANSIENT, engine_for, orientation_engine
from ..seal.models import Seal
from . import qr
from .copies_models import PublicCheck, PublicCheckResult, QrCopy
from .models import Candidate
from .public import PUBLIC, file_key, manifest_key, outcome_for
from .service import candidate_sha256
from .task import run_verify

log = logging.getLogger("pramaan.public")
PUBLIC_USER = "public"  # created_by of a public candidate and its verdict


def _find_qr(images: list[Any], read: Callable[[Any], list[str]]) -> tuple[str, bool]:
    """("", False) when no QR was found at all; otherwise the first Pramaan QR text and True. A QR that is
    not ours (a web address, a capture tag) is the same as no QR."""
    for img in images:
        for text in read(img):
            if text.strip().startswith(qr.MAGIC):
                return text, True
    return "", False


def _check_qr(sf: sessionmaker[Session], text: str, public_keys: dict[int, bytes]) -> tuple[QrCopy | None, uuid.UUID | None]:
    """The issued copy this QR names, if the QR is valid in every part; otherwise (None, None)."""
    p = qr.parse(text)
    if p is None or not qr.check_signature(p, public_keys):
        return None, None
    with sf() as s:
        copy = s.scalar(select(QrCopy).where(QrCopy.copy_id == p.copy_id))
        if copy is None:
            return None, None
        v = s.get(DocumentVersion, copy.document_version_id)
        seal = s.scalar(select(Seal).where(Seal.document_version_id == copy.document_version_id))
        same = (v is not None and seal is not None and v.document_id == p.document_id and v.version_no == p.version_no
                and copy.key_version == p.key_version and copy.payload == p.text()
                and qr.short_hash(copy.record_sha256) == p.hash_b32 and seal.record_sha256 == copy.record_sha256)
        s.expunge(copy)
        return (copy, copy.document_version_id) if same else (None, None)


def _finish(sf: sessionmaker[Session], check_id: uuid.UUID, outcome: str, copy: QrCopy | None,
            candidate_id: uuid.UUID | None, printed_copy_id: str | None = None) -> None:
    """The result row, the custody event and the checkpoint, together."""
    from ..investigate import checkpoints

    with sf() as s, s.begin():
        if s.scalar(select(PublicCheckResult.id).where(PublicCheckResult.check_id == check_id)) is not None:
            return  # an earlier run of this job already finished it
        chk = s.get(PublicCheck, check_id)
        s.add(PublicCheckResult(check_id=check_id, outcome=outcome, copy_ref=copy.id if copy else None,
                                candidate_id=candidate_id))
        case_id = doc_id = version_id = None
        if copy is not None:
            v = s.get(DocumentVersion, copy.document_version_id)
            case_id = s.get(Document, v.document_id).case_id  # type: ignore[union-attr]
            doc_id, version_id = v.document_id, v.id  # type: ignore[union-attr]
        details: dict[str, Any] = {"outcome": outcome, "ip_tag": chk.ip_tag}  # type: ignore[union-attr]
        if copy is not None:
            details["copy_id"] = copy.copy_id
        if candidate_id is not None:
            details["verification_id"] = str(candidate_id)
        ev = record(s, "public.verified", PUBLIC, case_id=case_id, document_id=doc_id, version_id=version_id,
                    details=details)
        s.flush()
        if copy is not None and candidate_id is not None:
            checkpoints.record_public(s, version_id=copy.document_version_id, copy_id=copy.copy_id,
                                      candidate_id=candidate_id, event_id=ev.id)


def run_public_check(check_id: uuid.UUID, sf: sessionmaker[Session], originals: ObjectStore, scratch: Any,
                     public_keys: Callable[[], dict[int, bytes]], field_key: bytes | None, build_commit: str = "unknown",
                     get_engine: Callable[[str], Any] = engine_for,
                     get_orientation: Callable[[], Any] | None = orientation_engine, runtime: Any = None,
                     read_qr: Callable[[Any], list[str]] | None = None) -> str:
    """Run one public check; returns its outcome code. Raises a TRANSIENT error to ask for a retry."""
    with sf() as s:
        if s.scalar(select(PublicCheckResult.outcome).where(PublicCheckResult.check_id == check_id)) is not None:
            return s.scalar(select(PublicCheckResult.outcome).where(PublicCheckResult.check_id == check_id))  # type: ignore[return-value]
        if s.get(PublicCheck, check_id) is None:
            return "unavailable"
    raw = scratch.get(manifest_key(check_id))
    keys = [file_key(check_id, i) for i in range(len(json.loads(raw)))] if raw else []
    try:
        return _run(check_id, sf, originals, scratch, public_keys, field_key, build_commit, get_engine,
                    get_orientation, runtime, read_qr or qr.read_qr_texts, raw, keys)
    except TRANSIENT:
        raise
    except Exception:  # noqa: BLE001 - any other failure ends the check with a fixed message, never a trace
        log.exception("public check failed", extra={"check_id": str(check_id)})
        _finish(sf, check_id, "unreadable", None, None)
        return "unreadable"
    finally:
        # Deleted whatever happened, except when the task will be retried (the next run needs the files).
        if not _will_retry(sf, check_id):
            for k in [*keys, manifest_key(check_id)]:
                scratch.delete(k)


def _will_retry(sf: sessionmaker[Session], check_id: uuid.UUID) -> bool:
    with sf() as s:
        return s.scalar(select(PublicCheckResult.id).where(PublicCheckResult.check_id == check_id)) is None


def _run(check_id: uuid.UUID, sf: sessionmaker[Session], originals: ObjectStore, scratch: Any,
         public_keys: Callable[[], dict[int, bytes]], field_key: bytes | None, build_commit: str,
         get_engine: Callable[[str], Any], get_orientation: Callable[[], Any] | None, runtime: Any,
         read_qr: Callable[[Any], list[str]], raw_manifest: bytes | None, keys: list[str]) -> str:
    if raw_manifest is None:
        _finish(sf, check_id, "unavailable", None, None)  # the files expired before the worker got to them
        return "unavailable"
    manifest = json.loads(raw_manifest)
    blobs = [scratch.get(k) for k in keys]
    if any(b is None for b in blobs):
        _finish(sf, check_id, "unavailable", None, None)
        return "unavailable"
    images: list[Any] = []
    for blob, m in zip(blobs, manifest):
        if hashlib.sha256(blob).hexdigest() != m["sha256"]:  # type: ignore[arg-type]
            _finish(sf, check_id, "unreadable", None, None)
            return "unreadable"
        try:
            images += qr.images_from_upload(blob, m["media_type"])  # type: ignore[arg-type]
        except Exception:  # noqa: BLE001 - a page that cannot be drawn is an unreadable photo
            _finish(sf, check_id, "unreadable", None, None)
            return "unreadable"
    text, found = _find_qr(images, read_qr)
    if not found:
        _finish(sf, check_id, "no_qr", None, None)
        return "no_qr"
    try:
        copy, version_id = _check_qr(sf, text, public_keys())
    except KeyError_:
        _finish(sf, check_id, "unavailable", None, None)
        return "unavailable"
    if copy is None or version_id is None:
        _finish(sf, check_id, "qr_invalid", None, None)
        return "qr_invalid"
    if field_key is None:
        _finish(sf, check_id, "unavailable", copy, None)
        return "unavailable"

    with sf() as s, s.begin():
        cand = s.get(Candidate, check_id)  # the candidate has the check's ID, so a retry finds it
        fm = s.scalar(select(FieldMap).where(FieldMap.document_version_id == version_id)
                      .order_by(FieldMap.created_at.desc()).limit(1))
        if cand is None:
            if fm is None:
                job_engine = None
            else:
                job_engine = s.get(ProcessingJob, fm.job_id).engine  # type: ignore[union-attr]
            if job_engine is None:
                cand_missing_map = True
            else:
                cand_missing_map = False
                shas = [m["sha256"] for m in manifest]
                s.add(Candidate(id=check_id, document_version_id=version_id, sha256=candidate_sha256(shas),
                                files=[{"scratch_key": k, "sha256": m["sha256"], "media_type": m["media_type"],
                                        "page_count": m["page_count"], "size_bytes": m["size_bytes"]}
                                       for k, m in zip(keys, manifest)],
                                page_count=sum(m["page_count"] for m in manifest), declared_redacted=False,
                                created_by=PUBLIC_USER))
                s.flush()
                s.add(ProcessingJob(kind="verify", document_version_id=version_id, candidate_id=check_id,
                                    input_key=hashlib.sha256(f"public:{check_id}".encode()).hexdigest(),
                                    engine=job_engine, status=QUEUED, attempts=0, created_by=PUBLIC_USER))
        else:
            cand_missing_map = False
    if cand_missing_map:
        _finish(sf, check_id, "unavailable", copy, None)  # the original has not been read yet
        return "unavailable"
    with sf() as s:
        job_id = s.scalar(select(ProcessingJob.id).where(ProcessingJob.candidate_id == check_id,
                                                          ProcessingJob.kind == "verify"))
    status = run_verify(job_id, sf, originals, field_key, build_commit, get_engine=get_engine,  # type: ignore[arg-type]
                        get_orientation=get_orientation, runtime=runtime, scratch=scratch)
    with sf() as s:
        verdict = s.scalar(select(Verdict).where(Verdict.candidate_id == check_id, Verdict.rerun_of.is_(None)))
        verdict_name, severity = (verdict.verdict, verdict.severity) if verdict else (None, None)
    if status != "done" or verdict_name is None:
        _finish(sf, check_id, "unreadable", copy, check_id)
        return "unreadable"
    outcome = outcome_for(verdict_name, severity)  # type: ignore[arg-type]
    _finish(sf, check_id, outcome, copy, check_id)
    return outcome

