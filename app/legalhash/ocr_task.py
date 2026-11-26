"""The OCR job body (worker side, Phase 6). Called by the `pramaan.ocr` Celery task.

Safe to run again: a finished job is left as it is, and the same input, engine and settings
give the same output. Before OCR the original's bytes are checked against the SHA-256 recorded
at upload; a mismatch means the stored evidence changed, and the job fails instead of reading
the wrong file. Cleaned page images go to the derived bucket under a key made from the version
and the job's input key, so a retry writes the same keys with the same bytes.

Errors stored on the job are short fixed messages; they never contain document content.

After OCR the same task builds the field map (Phase 7): fields and narrative entities,
normalized and fingerprinted with the field key. The full map goes to `field_maps`; its
content-free fingerprint part goes to `fingerprints` (kind "F") for verification in Phase 8.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Callable
from functools import lru_cache
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session, sessionmaker

from ..db import utcnow
from ..evidence.models import Document, DocumentVersion, Fingerprint, StorageObject
from ..evidence.storage import ObjectStore, StorageError
from .derived import DerivedStore
from .models import (DONE, FAILED, FINISHED, LOW_QUALITY_INPUT, QUEUED, RUNNING, FieldMap, OcrResult,
                     ProcessingJob)
from .ocr_config import LOW_QUALITY, PreprocessConfig

log = logging.getLogger("pramaan.ocr")
TRANSIENT = (StorageError, OperationalError)  # retried by the task; everything else fails the job


class JobFailed(Exception):
    """A permanent failure with a short, data-free message for the job record."""


def read_checked(store: ObjectStore, key: str, version: str, what: str) -> bytes:
    """Read a stored object; an encrypted object that fails its integrity check is a permanent
    failure named as such, not a storage outage to retry (Phase 18 review, finding 1)."""
    from ..crypto.envelope import IntegrityError_

    try:
        return store.read(key, version)
    except IntegrityError_:
        raise JobFailed(f"stored {what} failed its integrity check (changed or swapped in storage)") from None


@lru_cache(maxsize=4)
def engine_for(name: str) -> Any:
    """Each engine is built once per worker process (models load once, not once per job)."""
    from .ocr import make_engine
    return make_engine(name)


@lru_cache(maxsize=1)
def orientation_engine() -> Any:
    from .ocr import TesseractEngine
    return TesseractEngine()


def _set(sf: sessionmaker[Session], job_id: uuid.UUID, **values: Any) -> None:
    with sf() as s, s.begin():
        job = s.get(ProcessingJob, job_id)
        for k, v in values.items():
            setattr(job, k, v)


def run_job(job_id: uuid.UUID, sf: sessionmaker[Session], originals: ObjectStore, derived: DerivedStore,
            get_engine: Callable[[str], Any] = engine_for,
            get_orientation: Callable[[], Any] | None = orientation_engine,
            field_key: bytes | None = None, runtime: Any = None, record_secret: str | None = None) -> str:
    """Run one OCR job, then its field map (when a field key is given); returns the job status.
    Raises a TRANSIENT error to ask for a retry."""
    from .ocr import run_ocr
    from .preprocess import encode_png

    with sf() as s, s.begin():
        job = s.get(ProcessingJob, job_id)
        if job is None:
            raise JobFailed("job not found")
        finished = job.status if job.status in FINISHED else None
    if finished:
        if field_key is not None:
            build_field_map(job_id, sf, field_key, record_secret)  # a field map missing from an earlier run is made now
        return finished  # already done: the OCR is not run again
    with sf() as s, s.begin():
        job = s.get(ProcessingJob, job_id)
        if job.status in FINISHED:  # type: ignore[union-attr]
            return job.status  # type: ignore[union-attr]
        job.status, job.started_at, job.attempts = RUNNING, utcnow(), job.attempts + 1
        v = s.get(DocumentVersion, job.document_version_id)
        obj = s.get(StorageObject, v.storage_object_id)  # type: ignore[union-attr]
        version_id, key, sha, media, engine_name = v.id, obj.object_key, v.sha256, v.media_type, job.engine  # type: ignore[union-attr]
        storage_version, input_key = obj.version_id, job.input_key  # type: ignore[union-attr]

    try:
        data = read_checked(originals, key, storage_version, "original")
        if hashlib.sha256(data).hexdigest() != sha:
            raise JobFailed("stored original does not match its recorded SHA-256")
        prefix = f"ocr/{version_id}/{input_key[:16]}"
        derived_keys: list[str] = []

        def keep(page_no: int, gray: Any) -> str:
            k = f"{prefix}/page-{page_no:03d}.png"
            derived.put(k, encode_png(gray), "image/png")
            derived_keys.append(k)
            return k

        result = run_ocr(data, media, get_engine(engine_name), config=PreprocessConfig(),
                         orientation_engine=get_orientation() if get_orientation else None, on_clean_image=keep)
    except TRANSIENT:
        _set(sf, job_id, status=QUEUED, error="temporary storage or database error; will retry")
        raise
    except JobFailed as e:
        _set(sf, job_id, status=FAILED, error=str(e)[:500], finished_at=utcnow())
        return FAILED
    except Exception as e:  # noqa: BLE001 - any other failure ends the job with a safe message
        log.exception("ocr job failed", extra={"job_id": str(job_id)})
        _set(sf, job_id, status=FAILED, error=f"OCR failed ({type(e).__name__})", finished_at=utcnow())
        return FAILED

    status = LOW_QUALITY_INPUT if result["status"] == LOW_QUALITY else DONE
    with sf() as s, s.begin():
        s.add(OcrResult(job_id=job_id, document_version_id=version_id, engine=result["engine"]["name"],
                        engine_version=result["engine"]["version"][:200], schema_version=result["schema_version"],
                        status=result["status"], page_count=result["input"]["page_count"],
                        word_count=sum(len(p["words"]) for p in result["pages"]), derived_keys=derived_keys,
                        record=result))
        job = s.get(ProcessingJob, job_id)
        job.status, job.error, job.finished_at = status, None, utcnow()  # type: ignore[union-attr]
    if field_key is not None:
        if build_field_map(job_id, sf, field_key, record_secret) and record_secret:
            build_fingerprint_v2(job_id, sf, field_key, data, media, runtime, record_secret)
    return status


def build_fingerprint_v2(job_id: uuid.UUID, sf: sessionmaker[Session], key: bytes, data: bytes, media: str,
                         runtime: Any, secret: str) -> bool:
    """The signed fingerprint record v2 of an original (Phase 15): F, N codes and V regions.
    A failure is logged without document data and never undoes the OCR or the field map."""
    from .fields import extract, pages_from_ocr
    from .ocr import load_pages
    from .runtime import fingerprint_v2

    with sf() as s:
        res = s.scalar(select(OcrResult).where(OcrResult.job_id == job_id))
        if res is None:
            return False
        v = s.get(DocumentVersion, res.document_version_id)
        doc_type = s.get(Document, v.document_id).doc_type  # type: ignore[union-attr]
        version_id, sha, ocr = res.document_version_id, v.sha256, res.record  # type: ignore[union-attr]
    try:
        rec = extract(pages_from_ocr(ocr), key, doc_type)
        signed = fingerprint_v2(runtime, document_version_id=str(version_id), sha256=sha,
                                page_count=len(ocr["pages"]), f_record=rec, ocr=ocr, key=key, doc_type=doc_type,
                                images=[p[0] for p in load_pages(data, media)], secret=secret)
        with sf() as s, s.begin():
            s.add(Fingerprint(document_version_id=version_id, kind="LH2", record=signed))
    except Exception as e:  # noqa: BLE001 - the error carries no document data
        log.exception("fingerprint record v2 failed", extra={"job_id": str(job_id)})
        _set(sf, job_id, error=f"fingerprint record v2 failed ({type(e).__name__})")
        return False
    return True


def fingerprint_record(job_id: uuid.UUID, engine: str, rec: dict[str, Any]) -> dict[str, Any]:
    """The content-free F part of the Legal Hash record (LEGAL_HASH_SPEC.md sections 6 and 10):
    field and entity fingerprints with page and boxes, no values. Phase 8 verifies with it."""
    return {"part": "F", "job_id": str(job_id), "ocr_engine": engine,
            **{k: rec[k] for k in ("extractor_version", "rules_version", "fingerprint_version", "key_id", "doc_type")},
            "fields": [{k: f[k] for k in ("field", "index", "fp", "page", "boxes", "conf", "parsed")} for f in rec["fields"]],
            "entities": [{k: e[k] for k in ("type", "sentence", "fp", "page", "boxes", "conf", "parsed")}
                         for e in rec["entities"]],
            "name_index": rec["name_index"], "flags": rec["flags"]}


def build_field_map(job_id: uuid.UUID, sf: sessionmaker[Session], key: bytes, record_secret: str | None = None) -> bool:
    """Extract, normalize and fingerprint the fields of a finished OCR job (Phase 7).

    Runs right after OCR, and again when a finished job is run again but has no field map yet.
    A failure here never undoes the OCR result: it is logged with a data-free message and the
    job keeps its status. Returns True when a field map exists afterwards.
    Phase 19: with a record signing secret, the content-free fingerprint record (kind "F") is stored
    signed, in the same envelope as kind "LH2" ({"record", "signature", "public_key", "algorithm"}).
    """
    from .fields import extract, pages_from_ocr

    with sf() as s:
        if s.scalar(select(FieldMap.id).where(FieldMap.job_id == job_id)) is not None:
            return True
        res = s.scalar(select(OcrResult).where(OcrResult.job_id == job_id))
        if res is None:
            return False
        v = s.get(DocumentVersion, res.document_version_id)
        doc_type = s.get(Document, v.document_id).doc_type  # type: ignore[union-attr]
        version_id, engine, ocr = res.document_version_id, res.engine, res.record
    try:
        rec = extract(pages_from_ocr(ocr), key, doc_type)
    except Exception as e:  # noqa: BLE001 - the OCR result stays; the error carries no document data
        log.exception("field map failed", extra={"job_id": str(job_id)})
        _set(sf, job_id, error=f"field map failed ({type(e).__name__})")
        return False
    try:
        with sf() as s, s.begin():
            s.add(FieldMap(job_id=job_id, document_version_id=version_id, doc_type=rec["doc_type"],
                           extractor_version=rec["extractor_version"], rules_version=rec["rules_version"],
                           fingerprint_version=rec["fingerprint_version"], key_id=rec["key_id"],
                           field_count=len(rec["fields"]), entity_count=len(rec["entities"]), flags=rec["flags"],
                           record=rec))
            f_part = fingerprint_record(job_id, engine, rec)
            if record_secret:
                from .runtime import sign_record
                f_part = sign_record(f_part, record_secret)
            s.add(Fingerprint(document_version_id=version_id, kind="F", record=f_part))
    except IntegrityError:
        return True  # another run stored it first
    return True
