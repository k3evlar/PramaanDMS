"""The OCR job body (worker side, Phase 6). Called by the `pramaan.ocr` Celery task.

Safe to run again: a finished job is left as it is, and the same input, engine and settings
give the same output. Before OCR the original's bytes are checked against the SHA-256 recorded
at upload; a mismatch means the stored evidence changed, and the job fails instead of reading
the wrong file. Cleaned page images go to the derived bucket under a key made from the version
and the job's input key, so a retry writes the same keys with the same bytes.

Errors stored on the job are short fixed messages; they never contain document content.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Callable
from functools import lru_cache
from typing import Any

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from ..db import utcnow
from ..evidence.models import DocumentVersion, StorageObject
from ..evidence.storage import ObjectStore, StorageError
from .derived import DerivedStore
from .models import DONE, FAILED, FINISHED, LOW_QUALITY_INPUT, QUEUED, RUNNING, OcrResult, ProcessingJob
from .ocr_config import LOW_QUALITY, PreprocessConfig

log = logging.getLogger("pramaan.ocr")
TRANSIENT = (StorageError, OperationalError)  # retried by the task; everything else fails the job


class JobFailed(Exception):
    """A permanent failure with a short, data-free message for the job record."""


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
            get_orientation: Callable[[], Any] | None = orientation_engine) -> str:
    """Run one OCR job; returns its final status. Raises a TRANSIENT error to ask for a retry."""
    from .ocr import run_ocr
    from .preprocess import encode_png

    with sf() as s, s.begin():
        job = s.get(ProcessingJob, job_id)
        if job is None:
            raise JobFailed("job not found")
        if job.status in FINISHED:
            return job.status  # already done: running again changes nothing
        job.status, job.started_at, job.attempts = RUNNING, utcnow(), job.attempts + 1
        v = s.get(DocumentVersion, job.document_version_id)
        obj = s.get(StorageObject, v.storage_object_id)  # type: ignore[union-attr]
        version_id, key, sha, media, engine_name = v.id, obj.object_key, v.sha256, v.media_type, job.engine  # type: ignore[union-attr]
        storage_version, input_key = obj.version_id, job.input_key  # type: ignore[union-attr]

    try:
        data = originals.read(key, storage_version)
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
    return status
