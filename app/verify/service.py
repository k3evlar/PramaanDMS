"""Verify requests, results and re-runs (API side, Phase 8). Imports no image or OCR library.

A request checks the caller (a case member who may read documents: IO, Supervisor, Clerk), then
the candidate files (same type and size rules as uploads). Then:

- one file with the stored version's SHA-256: Identical at once (nothing stored; its bytes are
  the original's);
- otherwise the files are stored write-once (D113) and, unless the uploader said the copy is
  redacted (Not supported at once, FR-21), a verify job goes to the worker, which holds the
  field key (D106). The job id is queued only after the database commit.

Every request, refusal, re-run and result view writes a custody event (FR-32, threat T14).
So does every view of a copy's values or page images (Phase 9 change view).
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, Any, BinaryIO

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import READ_ROLES, Actor
from ..cases.service import require_member
from ..config import Settings
from ..custody.events import record
from ..errors import AccessDenied, ApiError
from ..evidence.filetypes import Limits, RejectedFile, inspect
from ..evidence.intake import Digest, digest
from ..evidence.models import Document, DocumentVersion, StorageObject, Verdict
from ..evidence.scan import Quarantine
from ..evidence.storage import ObjectExists, ObjectStore, StorageError, StoredObject
from ..legalhash.models import FAILED, FINISHED, QUEUED, FieldMap, ProcessingJob
from ..validation import clean_filename
from .models import Candidate, CandidateFieldMap
from .record import base_record, differing_keys, same_result
from .values import change_values

if TYPE_CHECKING:
    from ..evidence.pages import Preview

log = logging.getLogger("pramaan.verify")
Enqueue = Callable[[uuid.UUID], None]
IMAGE_TYPES = frozenset({"image/png", "image/jpeg", "image/tiff"})
NOT_SUPPORTED_MESSAGE = "Redacted copies are not supported in this version."


@dataclass(frozen=True)
class CandidateFile:
    fp: BinaryIO
    filename: str | None


@dataclass(frozen=True)
class _Checked:
    fp: BinaryIO
    digest: Digest
    media_type: str
    pages: int


def candidate_sha256(shas: list[str]) -> str:
    """One file: its own SHA-256. Several page images: SHA-256 of their SHA-256s in page order."""
    return shas[0] if len(shas) == 1 else hashlib.sha256("\n".join(shas).encode()).hexdigest()


def _original_part(v: DocumentVersion, fm: FieldMap | None) -> dict[str, Any]:
    return {"document_version_id": str(v.id), "version_no": v.version_no, "sha256": v.sha256,
            "page_count": v.page_count, "field_map_id": str(fm.id) if fm else None}


class VerifyService:
    def __init__(self, sf: sessionmaker[Session], store: ObjectStore, settings: Settings,
                 quarantine: Quarantine | None = None) -> None:
        self.sf, self.store, self.s = sf, store, settings
        self.quarantine = quarantine
        self.limits = Limits(settings.max_upload_bytes, settings.max_pages, settings.max_image_pixels,
                            settings.max_pdf_decoded_bytes, settings.max_pdf_page_pixels)

    def _reject(self, actor: Actor, code: str, client_ip: str | None, case_id: uuid.UUID | None = None,
                document_id: uuid.UUID | None = None) -> None:
        try:
            with self.sf() as s, s.begin():
                record(s, "verify.rejected", actor, case_id=case_id, document_id=document_id, client_ip=client_ip,
                       details={"code": code})
        except Exception:  # noqa: BLE001 - the refusal itself must still reach the caller
            log.exception("could not record verify.rejected", extra={"code": code})

    def _check_files(self, files: list[CandidateFile]) -> list[_Checked]:
        if not files:
            raise RejectedFile("no_file", "Choose the copy to check.", 422)
        if len(files) > self.limits.max_pages:
            raise RejectedFile("too_many_files", f"Send at most {self.limits.max_pages} page images.", 422)
        out = []
        for f in files:
            d = digest(f.fp, self.limits.max_bytes)
            info = inspect(f.fp, d.size, clean_filename(f.filename), self.limits)
            out.append(_Checked(f.fp, d, info.media_type, info.page_count))
        if len(out) > 1 and any(c.media_type not in IMAGE_TYPES or c.pages != 1 for c in out):
            raise RejectedFile("mixed_files", "Send one PDF, or one image per page.", 422)
        if sum(c.pages for c in out) > self.limits.max_pages:
            raise RejectedFile("too_many_pages", f"The copy has more than {self.limits.max_pages} pages.", 422)
        if sum(c.digest.size for c in out) > self.limits.max_bytes:
            raise RejectedFile("too_large", f"The files are larger than {self.limits.max_bytes // (1024 * 1024)} MB.", 413)
        return out

    def _store(self, candidate_id: uuid.UUID, files: list[_Checked]) -> list[StoredObject]:
        retain = datetime.now(timezone.utc) + timedelta(days=self.s.retention_days)
        stored = []
        for i, c in enumerate(files, start=1):
            key = f"candidates/{candidate_id}/{i}/{c.digest.sha256}"  # server-chosen, never the file name
            try:
                stored.append(self.store.put_original(key, c.fp, size=c.digest.size, sha256=c.digest.sha256,
                                                      md5_b64=c.digest.md5_b64, media_type=c.media_type,
                                                      retain_until=retain))
            except ObjectExists:
                raise ApiError(409, "already_stored", "A stored file already uses this slot. Try again.") from None
            except StorageError:
                log.exception("storage write failed", extra={"key": key})
                raise ApiError(503, "storage_unavailable", "Storage is not available. Nothing was checked.") from None
        return stored

    def request(self, actor: Actor, document_id: uuid.UUID, version_no: int, files: list[CandidateFile],
                declared_redacted: bool, enqueue: Enqueue, client_ip: str | None) -> uuid.UUID:
        """Start a verification; returns its id (the candidate id)."""
        with self.sf() as s:
            doc = s.get(Document, document_id)
            if doc is None:
                self._reject(actor, "document_not_found", client_ip)
                raise ApiError(404, "document_not_found", "No such document.")
            case_id = doc.case_id
            try:
                require_member(s, actor, case_id, READ_ROLES)
            except ApiError as e:
                self._reject(actor, e.code, client_ip, case_id, document_id)
                if isinstance(e, AccessDenied):
                    e.logged = True  # verify.rejected already records it
                raise
            v = s.scalar(select(DocumentVersion).where(DocumentVersion.document_id == document_id,
                                                       DocumentVersion.version_no == version_no))
            if v is None:
                self._reject(actor, "version_not_found", client_ip, case_id, document_id)
                raise ApiError(404, "version_not_found", "No such version.")
            version_id, version_sha = v.id, v.sha256
            fm = s.scalar(select(FieldMap).where(FieldMap.document_version_id == v.id)
                          .order_by(FieldMap.created_at.desc()).limit(1))
            ocr_engine = s.get(ProcessingJob, fm.job_id).engine if fm else None  # type: ignore[union-attr]
            original = _original_part(v, fm)
        try:
            checked = self._check_files(files)
        except RejectedFile as e:
            self._reject(actor, e.code, client_ip, case_id, document_id)
            raise ApiError(e.status, e.code, e.message) from None
        if self.quarantine is not None:  # copies are uploads too (Phase 22): scan each before anything is stored
            for c in checked:
                self.quarantine.check(c.fp, sha256=c.digest.sha256, size=c.digest.size, md5_b64=c.digest.md5_b64,
                                      media_type=c.media_type, source="verify", actor=actor, sf=self.sf,
                                      case_id=case_id, document_id=document_id, client_ip=client_ip)

        shas = [c.digest.sha256 for c in checked]
        sha = candidate_sha256(shas)
        pages = sum(c.pages for c in checked)
        candidate_id = uuid.uuid4()
        part = {"candidate_id": str(candidate_id), "sha256": sha, "files": len(checked), "page_count": pages}
        identical = len(checked) == 1 and sha == version_sha
        if not identical and not declared_redacted and fm is None:
            self._reject(actor, "original_not_read", client_ip, case_id, document_id)
            raise ApiError(409, "original_not_read",
                           "The stored original has not been read yet. Wait for its reading to finish and try again.")

        stored = [] if identical else self._store(candidate_id, checked)
        job_id = None
        try:
            with self.sf() as s, s.begin():
                rows = []
                for c, obj in zip(checked, stored):
                    so = StorageObject(bucket=obj.bucket, object_key=obj.key, version_id=obj.version_id,
                                       sha256=obj.sha256, size_bytes=obj.size, lock_mode=obj.lock_mode,
                                       retain_until=obj.retain_until)
                    s.add(so)
                    s.flush()
                    rows.append({"storage_object_id": str(so.id), "sha256": obj.sha256, "media_type": c.media_type,
                                 "page_count": c.pages, "size_bytes": obj.size})
                s.add(Candidate(id=candidate_id, document_version_id=version_id, sha256=sha, files=rows,
                                page_count=pages, declared_redacted=declared_redacted, created_by=actor.user_id))
                s.flush()
                if identical or declared_redacted:
                    verdict = "Identical" if identical else "Not supported"
                    rec = base_record(verdict=verdict, severity="None", original=original, candidate=part,
                                      build_commit=self.s.build_commit, declared_redacted=declared_redacted)
                    rec["rule"] = "sha256_match" if identical else "declared_redacted"
                    s.add(Verdict(document_version_id=version_id, candidate_sha256=sha, verdict=verdict,
                                  severity="None", record=rec, created_by=actor.user_id, candidate_id=candidate_id))
                else:
                    job = ProcessingJob(kind="verify", document_version_id=version_id, candidate_id=candidate_id,
                                        input_key=hashlib.sha256(f"verify:{candidate_id}:1".encode()).hexdigest(),
                                        engine=ocr_engine, status=QUEUED, attempts=0, created_by=actor.user_id)
                    s.add(job)
                    s.flush()
                    job_id = job.id
                ev = record(s, "verify.requested", actor, case_id=case_id, document_id=document_id, version_id=version_id,
                            client_ip=client_ip,
                            details={"version_no": version_no, "candidate_id": str(candidate_id), "candidate_sha256": sha,
                                     "files": len(checked), "page_count": pages, "declared_redacted": declared_redacted,
                                     "identical": identical, "job_id": str(job_id) if job_id else None})
                if identical or declared_redacted:  # settled now, so this is the check: a checkpoint (Phase 24)
                    from ..investigate import checkpoints

                    s.flush()
                    checkpoints.record_verdict(s, kind="staff_verify", version_id=version_id, candidate_id=candidate_id,
                                               verdict="Identical" if identical else "Not supported", severity="None",
                                               event_id=ev.id)
        except Exception:
            for obj in stored:  # locked objects cannot be removed: account for them (D83)
                self._orphaned(actor, obj, case_id, client_ip)
            raise
        if job_id is not None:
            enqueue(job_id)
        return candidate_id

    def _orphaned(self, actor: Actor, obj: StoredObject, case_id: uuid.UUID, client_ip: str | None) -> None:
        log.error("stored candidate has no database row", extra={"key": obj.key, "version": obj.version_id})
        try:
            with self.sf() as s, s.begin():
                record(s, "storage.orphaned", actor, case_id=case_id, client_ip=client_ip,
                       details={"bucket": obj.bucket, "object_key": obj.key, "storage_version": obj.version_id,
                                "sha256": obj.sha256})
        except Exception:  # noqa: BLE001 - the server log line above still holds the key
            log.exception("could not record storage.orphaned", extra={"key": obj.key})


# -- reading results ----------------------------------------------------------------------

def _candidate_for_reader(s: Session, actor: Actor, candidate_id: uuid.UUID) -> tuple[Candidate, Document]:
    c = s.get(Candidate, candidate_id)
    if c is None:
        raise ApiError(404, "verification_not_found", "No such verification.")
    v = s.get(DocumentVersion, c.document_version_id)
    doc = s.get(Document, v.document_id)  # type: ignore[union-attr]
    require_member(s, actor, doc.case_id, READ_ROLES)  # type: ignore[union-attr]
    return c, doc  # type: ignore[return-value]


def _verdict_view(v: Verdict, first: Verdict | None) -> dict[str, Any]:
    out = {"verdict_id": str(v.id), "verdict": v.verdict, "severity": v.severity, "created_at": v.created_at.isoformat(),
           "created_by": v.created_by, "rerun_of": str(v.rerun_of) if v.rerun_of else None, "record": v.record}
    if first is not None and v.rerun_of is not None:
        out["matches_first"] = same_result(first.record, v.record)
        out["differs_in"] = differing_keys(first.record, v.record)
    return out


def get_verification(sf: sessionmaker[Session], actor: Actor, candidate_id: uuid.UUID,
                     client_ip: str | None) -> dict[str, Any]:
    """Status, the first verdict and every re-run. Reading a result is logged (threat T14)."""
    with sf() as s, s.begin():
        c, doc = _candidate_for_reader(s, actor, candidate_id)
        v = s.get(DocumentVersion, c.document_version_id)
        verdicts = list(s.scalars(select(Verdict).where(Verdict.candidate_id == c.id).order_by(Verdict.created_at)))
        jobs = list(s.scalars(select(ProcessingJob).where(ProcessingJob.candidate_id == c.id)
                              .order_by(ProcessingJob.created_at)))
        first = next((x for x in verdicts if x.rerun_of is None), None)
        pending = [j for j in jobs if j.status not in FINISHED and j.status != FAILED]
        failed = [j for j in jobs if j.status == FAILED]
        if pending:  # the first run or a re-run is still on its way
            status = "running" if any(j.status != QUEUED for j in pending) else "queued"
        else:
            status = "done" if first else "failed"
        record(s, "verdict.viewed", actor, case_id=doc.case_id, document_id=doc.id, version_id=v.id,  # type: ignore[union-attr]
               client_ip=client_ip, details={"candidate_id": str(c.id), "verdicts": len(verdicts)})
        return {"verification_id": str(c.id), "document_id": str(doc.id), "version_no": v.version_no,  # type: ignore[union-attr]
                "status": status, "candidate_sha256": c.sha256, "page_count": c.page_count, "files": len(c.files),
                "declared_redacted": c.declared_redacted, "created_by": c.created_by,
                "created_at": c.created_at.isoformat(),
                "errors": [j.error for j in failed if j.error],
                "message": NOT_SUPPORTED_MESSAGE if first is not None and first.verdict == "Not supported" else None,
                "verdict": _verdict_view(first, None) if first else None,
                "reruns": [_verdict_view(x, first) for x in verdicts if x.rerun_of is not None]}


def list_verifications(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID) -> list[dict[str, Any]]:
    """The verifications of every version of a document, newest first, without their records."""
    with sf() as s:
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        require_member(s, actor, doc.case_id, READ_ROLES)
        rows = s.execute(select(Candidate, DocumentVersion.version_no)
                         .join(DocumentVersion, DocumentVersion.id == Candidate.document_version_id)
                         .where(DocumentVersion.document_id == document_id)
                         .order_by(Candidate.created_at.desc())).all()
        out = []
        for c, n in rows:
            first = s.scalar(select(Verdict).where(Verdict.candidate_id == c.id, Verdict.rerun_of.is_(None)))
            out.append({"verification_id": str(c.id), "version_no": n, "created_at": c.created_at.isoformat(),
                        "created_by": c.created_by, "verdict": first.verdict if first else None,
                        "severity": first.severity if first else None})
        return out


def rerun(sf: sessionmaker[Session], actor: Actor, candidate_id: uuid.UUID, enqueue: Enqueue,
          build_commit: str, client_ip: str | None) -> uuid.UUID | None:
    """Run a finished verification again (FR-23). Identical and declared-redacted results are
    re-checked here; the others go to the worker. Returns the new job id, or None if done now."""
    with sf() as s, s.begin():
        c, doc = _candidate_for_reader(s, actor, candidate_id)
        first = s.scalar(select(Verdict).where(Verdict.candidate_id == c.id, Verdict.rerun_of.is_(None)))
        jobs = list(s.scalars(select(ProcessingJob).where(ProcessingJob.candidate_id == c.id)))
        if first is None and not (jobs and all(j.status == FAILED for j in jobs)):
            raise ApiError(409, "not_finished", "This verification has no result yet.")
        v = s.get(DocumentVersion, c.document_version_id)
        job_id = None
        if first is not None and first.job_id is None:
            identical = not c.files and c.sha256 == v.sha256  # type: ignore[union-attr]
            verdict = "Identical" if identical else "Not supported"
            rec = base_record(verdict=verdict, severity="None", original=first.record["original"],
                              candidate=first.record["candidate"], build_commit=build_commit,
                              declared_redacted=c.declared_redacted)
            rec["rule"] = "sha256_match" if identical else "declared_redacted"
            s.add(Verdict(document_version_id=c.document_version_id, candidate_sha256=c.sha256, verdict=verdict,
                          severity="None", record=rec, created_by=actor.user_id, candidate_id=c.id, rerun_of=first.id))
        else:
            engine = jobs[0].engine  # a failed first run is tried again; a finished one is re-run
            job = ProcessingJob(kind="verify", document_version_id=c.document_version_id, candidate_id=c.id,
                                input_key=hashlib.sha256(f"verify:{c.id}:rerun:{uuid.uuid4()}".encode()).hexdigest(),
                                engine=engine, status=QUEUED, attempts=0, created_by=actor.user_id)
            s.add(job)
            s.flush()
            job_id = job.id
        record(s, "verify.rerun_requested", actor, case_id=doc.case_id, document_id=doc.id, version_id=v.id,  # type: ignore[union-attr]
               client_ip=client_ip, details={"candidate_id": str(c.id),
                                             "first_verdict_id": str(first.id) if first else None,
                                             "job_id": str(job_id) if job_id else None})
    if job_id is not None:
        enqueue(job_id)
    return job_id


def get_values(sf: sessionmaker[Session], actor: Actor, candidate_id: uuid.UUID,
               client_ip: str | None) -> dict[str, Any]:
    """Old and new text behind the first verdict's changes (Phase 9 change view). Same readers as
    the original's field map. `available` is false when the copy was not compared (Identical,
    Not supported, not finished) or was compared before copies' field maps were kept."""
    with sf() as s, s.begin():
        c, doc = _candidate_for_reader(s, actor, candidate_id)
        first = s.scalar(select(Verdict).where(Verdict.candidate_id == c.id, Verdict.rerun_of.is_(None)))
        cmap = s.scalar(select(CandidateFieldMap).where(CandidateFieldMap.job_id == first.job_id))             if first is not None and first.job_id is not None else None
        fm_id = (first.record.get("original") or {}).get("field_map_id") if first is not None else None
        omap = s.get(FieldMap, uuid.UUID(fm_id)) if cmap is not None and fm_id else None
        if cmap is None or omap is None:
            return {"verification_id": str(c.id), "available": False, "changes": [], "could_not_verify": []}
        record(s, "verdict.values_viewed", actor, case_id=doc.case_id, document_id=doc.id,
               version_id=c.document_version_id, client_ip=client_ip,
               details={"candidate_id": str(c.id), "verdict_id": str(first.id)})  # type: ignore[union-attr]
        out = change_values(first.record, omap.record, cmap.record)  # type: ignore[union-attr]
        return {"verification_id": str(c.id), "available": True, **out}


def render_candidate_page(sf: sessionmaker[Session], store: ObjectStore, actor: Actor, candidate_id: uuid.UUID,
                          page_no: int, client_ip: str | None) -> Preview:
    """One page of a stored copy as a preview PNG, checked against its recorded SHA-256 first.
    Pages are numbered as the worker numbers them: through the files in the order sent."""
    from ..evidence.pages import to_png  # image libraries load only when a page is asked for

    with sf() as s, s.begin():
        c, doc = _candidate_for_reader(s, actor, candidate_id)
        if not c.files:  # an exact copy: nothing was stored
            raise ApiError(404, "page_not_found", "This copy was identical to the original; open the original.")
        if any("scratch_key" in f for f in c.files):  # a public check: the photo is deleted when the check ends
            raise ApiError(404, "page_not_found", "The photo of a public check is not kept after the check.")
        if not 1 <= page_no <= c.page_count:
            raise ApiError(404, "page_not_found", f"This copy has {c.page_count} page(s).")
        local = page_no
        for f in c.files:
            if local <= f["page_count"]:
                break
            local -= f["page_count"]
        so = s.get(StorageObject, uuid.UUID(f["storage_object_id"]))
        record(s, "candidate.page_viewed", actor, case_id=doc.case_id, document_id=doc.id,
               version_id=c.document_version_id, client_ip=client_ip,
               details={"candidate_id": str(c.id), "page": page_no})
        key, storage_version, sha, media = so.object_key, so.version_id, f["sha256"], f["media_type"]  # type: ignore[union-attr]

    from ..crypto.envelope import IntegrityError_

    try:
        data = store.read(key, storage_version)
    except IntegrityError_:
        raise ApiError(409, "candidate_changed", "The stored copy failed its integrity check (changed or swapped in storage).") from None
    if hashlib.sha256(data).hexdigest() != sha:
        raise ApiError(409, "candidate_changed", "The stored copy does not match its recorded SHA-256.")
    return to_png(data, media, local)
