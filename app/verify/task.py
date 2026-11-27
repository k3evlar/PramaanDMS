"""The verify job body (worker side, Phase 8). Called by the `pramaan.verify` Celery task.

1. Load the job, its candidate, and the stored version's field map made with the current field
   key (the API never sees the key, D106).
2. Read every candidate file from write-once storage and check it against its recorded SHA-256.
3. OCR each file with the engine and settings used for the original; several page images are
   numbered in the order they were sent. Each cleaned page is also searched for redaction boxes.
4. A redaction box: Not supported (FR-21). Otherwise extract the candidate's fields with the same
   key and apply the verdict rules (rules.py). With the Legal Hash runtime (Phase 15), both field
   maps are made the same way (with the field tagger), and the narrative hash (N) and the stamp and
   signature check (V) run too; app/legalhash/verdict.py combines them with the thresholds of the
   signed registry. Without it (tests), the Phase 8 rules decide alone.
5. Store one verdict per job, and with it the candidate's field map for the change view (Phase 9;
   not for a redacted copy). A job that already finished is left as it is.

Errors stored on the job are short fixed messages; they never contain document content.
"""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from collections.abc import Callable
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import Actor
from ..custody.events import record
from ..db import utcnow
from ..evidence.models import Document, DocumentVersion, StorageObject, Verdict
from ..evidence.storage import ObjectStore
from ..legalhash.fingerprint import key_id
from ..legalhash.models import DONE, FAILED, FINISHED, QUEUED, RUNNING, FieldMap, OcrResult, ProcessingJob
from ..legalhash.ocr_config import PREPROCESS_VERSION, PreprocessConfig
from ..legalhash.ocr_task import TRANSIENT, JobFailed, _set, engine_for, orientation_engine, read_checked
from .models import Candidate, CandidateFieldMap
from .record import base_record
from .rules import MIN_CONF, VERIFY_RULES_VERSION, decide

log = logging.getLogger("pramaan.verify")
WORKER = Actor("worker", "SYSTEM")
SCRATCH = "scratch:"  # marks a file of a public check in the source list below (app/verify/scratch.py)


def _page_size(p: dict[str, Any]) -> dict[str, int]:
    return {"page": p["page"], "width": p["width"], "height": p["height"]}


def _to_original(box: list[int], to_original: list[list[float]]) -> list[float]:
    """A cleaned-image box in the page's original-image pixels (its bounding box)."""
    x0, y0, x1, y1 = box
    pts = np.array([[x0, y0, 1], [x1, y0, 1], [x1, y1, 1], [x0, y1, 1]], dtype=float) @ np.array(to_original).T
    pts = pts[:, :2] / pts[:, 2:]
    return [round(float(v), 1) for v in (*pts.min(axis=0), *pts.max(axis=0))]


def read_candidate(files: list[tuple[bytes, str]], engine: Any, orientation: Any | None) -> tuple[dict[str, Any], list[list[float]]]:
    """OCR every file in order; returns the merged OCR record and the redaction boxes
    ([page, x0, y0, x1, y1] in original-image pixels)."""
    from ..legalhash.ocr import run_ocr
    from .redaction import find_boxes

    pages: list[dict[str, Any]] = []
    boxes: list[list[float]] = []
    low: list[int] = []
    for data, media in files:
        found: dict[int, list[list[int]]] = {}

        def look(page_no: int, gray: Any) -> None:
            found[page_no] = find_boxes(gray)
            return None

        res = run_ocr(data, media, engine, config=PreprocessConfig(), orientation_engine=orientation,
                      on_clean_image=look)  # type: ignore[arg-type]
        offset = len(pages)
        for p in res["pages"]:
            local = p["page"]
            p["page"] = offset + local
            for w in p["words"]:
                w["page"] = p["page"]
            boxes += [[p["page"], *_to_original(b, p["preprocess"]["to_original"])] for b in found.get(local, [])]
            pages.append(p)
        low += [offset + n for n in res["low_quality_pages"]]
        engine_info = res["engine"]
    return {"pages": pages, "low_quality_pages": low, "engine": engine_info}, boxes


def run_verify(job_id: uuid.UUID, sf: sessionmaker[Session], originals: ObjectStore, field_key: bytes,
               build_commit: str = "unknown", get_engine: Callable[[str], Any] = engine_for,
               get_orientation: Callable[[], Any] | None = orientation_engine, runtime: Any = None,
               scratch: Any = None) -> str:
    """Run one verify job; returns the job status. Raises a TRANSIENT error to ask for a retry."""
    from ..legalhash.fields import extract, pages_from_ocr

    t0 = time.perf_counter()
    with sf() as s, s.begin():
        job = s.get(ProcessingJob, job_id)
        if job is None or job.kind != "verify":
            raise JobFailed("verify job not found")
        if job.status in FINISHED or job.status == FAILED:
            return job.status
        job.status, job.started_at, job.attempts = RUNNING, utcnow(), job.attempts + 1
        cand = s.get(Candidate, job.candidate_id)
        v = s.get(DocumentVersion, job.document_version_id)
        doc_row = s.get(Document, v.document_id)
        doc_type, case_id, document_id = doc_row.doc_type, doc_row.case_id, doc_row.id  # type: ignore[union-attr]
        fm = s.scalar(select(FieldMap).where(FieldMap.document_version_id == v.id,  # type: ignore[union-attr]
                                             FieldMap.key_id == key_id(field_key))
                      .order_by(FieldMap.created_at.desc()).limit(1))
        ores = s.scalar(select(OcrResult).where(OcrResult.job_id == fm.job_id)) if fm else None
        sources = []
        for f in cand.files:  # type: ignore[union-attr]
            if "scratch_key" in f:  # a public check (Phase 23): the file is in short-lived storage, not in evidence
                sources.append((SCRATCH + f["scratch_key"], "", f["sha256"], f["media_type"]))
                continue
            so = s.get(StorageObject, uuid.UUID(f["storage_object_id"]))
            sources.append((so.object_key, so.version_id, f["sha256"], f["media_type"]))  # type: ignore[union-attr]
        first = s.scalar(select(Verdict.id).where(Verdict.candidate_id == cand.id,  # type: ignore[union-attr]
                                                  Verdict.rerun_of.is_(None)))
        engine_name, cand_id, cand_sha, declared = job.engine, cand.id, cand.sha256, cand.declared_redacted  # type: ignore[union-attr]
        requested_by = job.created_by
        version_id = v.id  # type: ignore[union-attr]
        orig_obj = s.get(StorageObject, v.storage_object_id)  # type: ignore[union-attr]
        orig_src = (orig_obj.object_key, orig_obj.version_id, v.sha256, v.media_type)  # type: ignore[union-attr]
        original = {"document_version_id": str(v.id), "version_no": v.version_no, "sha256": v.sha256,  # type: ignore[union-attr]
                    "page_count": ores.page_count if ores else v.page_count,  # type: ignore[union-attr]
                    "field_map_id": str(fm.id) if fm else None, "ocr_job_id": str(fm.job_id) if fm else None}
        if fm is not None and ores is not None:
            original["pages"] = [_page_size(p) for p in ores.record["pages"]]
            orig_map, orig_low = fm.record, frozenset(ores.record.get("low_quality_pages", []))
            ores_record = ores.record
    try:
        if fm is None or ores is None:
            raise JobFailed("the original has no field map made with the current field key")
        files = []
        for key, storage_version, sha, media in sources:
            if key.startswith(SCRATCH):
                data = scratch.get(key[len(SCRATCH):]) if scratch is not None else None
                if data is None:
                    raise JobFailed("the file of a public check is not kept after the check, so it cannot be run again")
            else:
                data = read_checked(originals, key, storage_version, "candidate")
            if hashlib.sha256(data).hexdigest() != sha:
                raise JobFailed("stored candidate does not match its recorded SHA-256")
            files.append((data, media))
        ocr, boxes = read_candidate(files, get_engine(engine_name), get_orientation() if get_orientation else None)
        candidate = {"candidate_id": str(cand_id), "sha256": cand_sha, "files": len(files),
                     "page_count": len(ocr["pages"]), "pages": [_page_size(p) for p in ocr["pages"]],
                     "low_quality_pages": ocr["low_quality_pages"]}
        cand_map: dict[str, Any] | None = None
        if boxes:
            from .redaction import describe
            rec = base_record(verdict="Not supported", severity="None", original=original, candidate=candidate,
                              build_commit=build_commit, declared_redacted=declared)
            rec["rule"] = "redaction_detected"
            rec["redaction"]["boxes"] = boxes
            rec["redaction"]["detector"] = describe()
        else:
            min_conf = MIN_CONF if runtime is None else runtime.config["f"]["min_conf"]
            if runtime is None:
                cand_map = extract(pages_from_ocr(ocr), field_key, doc_type)
                f_orig = orig_map
            else:
                from ..legalhash.runtime import field_maps

                f_orig, cand_map = field_maps(runtime, ores_record, ocr, field_key, doc_type)
            out = decide(f_orig, cand_map, original_pages=original["page_count"],
                         candidate_pages=candidate["page_count"], min_conf=min_conf, original_low_pages=orig_low,
                         candidate_low_pages=frozenset(ocr["low_quality_pages"]))
            candidate.update({"doc_type": cand_map["doc_type"], "flags": cand_map["flags"],
                              "fields": len(cand_map["fields"]), "entities": len(cand_map["entities"])})
            verdict, severity, changes, unsure, warnings, summary = (out.verdict, out.severity, out.changes,
                                                                     out.could_not_verify, [], None)
            if runtime is not None:
                from ..legalhash.ocr import load_pages
                from ..legalhash.runtime import compare

                okey, over, osha, omedia = orig_src
                odata = read_checked(originals, okey, over, "original")
                if hashlib.sha256(odata).hexdigest() != osha:
                    raise JobFailed("stored original does not match its recorded SHA-256")
                o_imgs = [p[0] for p in load_pages(odata, omedia)]
                c_imgs = [p[0] for data, media in files for p in load_pages(data, media)]
                comb, summary = compare(runtime, f_changes=out.changes, f_unsure=out.could_not_verify,
                                        original_ocr=ores_record, candidate_ocr=ocr, original_map=f_orig,
                                        key=field_key, doc_type=doc_type, original_images=o_imgs,
                                        candidate_images=c_imgs,
                                        photo=all(m.startswith("image/") for _, m in files))
                verdict, severity, changes, unsure, warnings = (comb.verdict, comb.severity, comb.changes,
                                                                comb.could_not_verify, comb.warnings)
            rec = base_record(verdict=verdict, severity=severity, original=original, candidate=candidate,
                              build_commit=build_commit, declared_redacted=declared)
            rec.update({"rule": "fields_v1" if runtime is None else "legal_hash_v1", "changes": changes,
                        "could_not_verify": unsure})
            if runtime is not None:
                rec.update({"warnings": warnings, "legal_hash": summary})
            rec["versions"].update({"extractor": cand_map["extractor_version"],
                                    "normalize_rules": cand_map["rules_version"],
                                    "fingerprint": cand_map["fingerprint_version"], "key_id": cand_map["key_id"],
                                    "original_extractor": orig_map["extractor_version"],
                                    "original_normalize_rules": orig_map["rules_version"]})
        rec["thresholds"] = {"min_conf": MIN_CONF} if runtime is None else {
            "min_conf": runtime.config["f"]["min_conf"], **{k: runtime.config[k] for k in ("f", "n", "v")}}
        if runtime is not None:
            rec["versions"]["legal_hash"] = runtime.versions()
        rec["versions"].update({"verify_rules": VERIFY_RULES_VERSION, "ocr_engine": ocr["engine"]["name"],
                                "ocr_engine_version": ocr["engine"]["version"], "preprocess": PREPROCESS_VERSION,
                                "original_ocr_engine_version": ores.engine_version})
        rec["ms"] = round((time.perf_counter() - t0) * 1000, 1)
    except TRANSIENT:
        _set(sf, job_id, status=QUEUED, error="temporary storage or database error; will retry")
        raise
    except JobFailed as e:
        _set(sf, job_id, status=FAILED, error=str(e)[:500], finished_at=utcnow())
        return FAILED
    except Exception as e:  # noqa: BLE001 - any other failure ends the job with a safe message
        log.exception("verify job failed", extra={"job_id": str(job_id)})
        _set(sf, job_id, status=FAILED, error=f"verify failed ({type(e).__name__})", finished_at=utcnow())
        return FAILED

    try:
        with sf() as s, s.begin():
            s.add(Verdict(document_version_id=version_id, candidate_sha256=cand_sha, verdict=rec["verdict"],
                          severity=rec["severity"], record=rec, created_by=requested_by, candidate_id=cand_id,
                          job_id=job_id, rerun_of=first))
            if cand_map is not None:
                s.add(CandidateFieldMap(job_id=job_id, candidate_id=cand_id, key_id=cand_map["key_id"],
                                        record=cand_map))
            job = s.get(ProcessingJob, job_id)
            job.status, job.error, job.finished_at = DONE, None, utcnow()  # type: ignore[union-attr]
            if requested_by != "public":  # a staff check (a public check writes its own event and checkpoint)
                from ..investigate import checkpoints

                ev = record(s, "verify.completed", WORKER, case_id=case_id, document_id=document_id, version_id=version_id,
                            details={"candidate_id": str(cand_id), "verdict": rec["verdict"], "severity": rec["severity"],
                                     "job_id": str(job_id)})
                s.flush()
                checkpoints.record_verdict(s, kind="staff_verify", version_id=version_id, verdict=rec["verdict"],
                                           severity=rec["severity"], candidate_id=cand_id, event_id=ev.id)
    except IntegrityError:
        return DONE  # another run of the same job stored its verdict first
    return DONE
