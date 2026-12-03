"""Make, store, list, download and check signed reports (Phase 26, D199 to D203).

Flow of a new report (copies the issue flow of QR-sealed copies, app/verify/copies.py):

1. Check the caller: a member of the case with a role that may make this kind of report (D200), and under the
   hourly limit. If the report exists already, return it (one per verification, one per version).
2. Live check of the stored original (hash and seal). If it fails, or cannot run, no report is made and the
   refusal is a custody event (D201).
3. Gather the facts, draw the PDF, sign the manifest with the Transit key `pramaan-seal`.
4. Store the PDF write-once (COMPLIANCE lock, encrypted when that is on) under `reports/<report id>.pdf`.
5. In one transaction: the storage row, the custody event `report.generated`, the reports row, the key-use row and
   an integrity checkpoint of kind `export`.

A download checks the stored PDF against its recorded SHA-256 and is a custody event `report.downloaded`.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import READ_ROLES, UPLOAD_ROLES, Actor
from ..cases.models import Case, CaseMember
from ..cases.service import require_member
from ..config import Settings
from ..crypto.envelope import IntegrityError_
from ..crypto.keys import SEAL_KEY_NAME, KeyError_, KeyService
from ..crypto.models import KeyUsage
from ..custody import holds
from ..custody.events import record
from ..custody.labels import label_for
from ..custody.models import CustodyEvent
from ..errors import ApiError
from ..evidence.models import Document, DocumentVersion, StorageObject, Verdict
from ..evidence.storage import ObjectExists, ObjectStore, StorageError, StoredObject, b64
from ..investigate import backdating, checkpoints
from ..ledger.models import LedgerLeaf
from ..seal.live import EQUIVALENT, INCONCLUSIVE, LiveResult, live_check
from ..seal.service import describe_seal
from ..verify.models import Candidate, CandidateFieldMap
from ..verify.values import change_values
from ..version import APP_VERSION
from . import render, sign
from .models import Report

log = logging.getLogger("pramaan.reports")
FORENSIC_ROLES = READ_ROLES  # IO, Supervisor, Court Clerk (D200)
SECTION63_ROLES = UPLOAD_ROLES  # IO and Supervisor only (D200)
RATE_MESSAGE = "You have made too many reports in the last hour. Try again later."
CUSTODY_LIMIT = 500


def _view(r: Report, *, full: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {"report_id": r.report_id, "kind": r.kind, "document_id": str(r.document_id),
                           "version_no": r.manifest["version_no"],
                           "verification_id": str(r.verification_id) if r.verification_id else None,
                           "pdf_sha256": r.pdf_sha256, "generated_by": r.generated_by, "generated_at": r.generated_at,
                           "key": {"name": r.key_name, "version": r.key_version}}
    if full:
        return {**out, "manifest": r.manifest, "signature": r.signature, "algorithm": "Ed25519",
                "signed_message_domain": sign.DOMAIN.decode().strip()}
    return out


def _roles_for(kind: str) -> frozenset[str]:
    return FORENSIC_ROLES if kind == "forensic" else SECTION63_ROLES


def _public_keys(ks: KeyService | None) -> dict[int, bytes]:
    if ks is None:
        raise ApiError(503, "sealing_not_configured", "Sealing is not turned on in this server.")
    try:
        return ks.public_keys(SEAL_KEY_NAME)
    except KeyError_:
        raise ApiError(503, "key_service_unavailable", "The key service could not be reached.") from None


# -- making a report ------------------------------------------------------------------------------------------

def _under_limit(s: Session, actor: Actor, settings: Settings, now: datetime) -> bool:
    n = s.scalar(select(func.count()).select_from(Report).where(Report.generated_by == actor.user_id,
                                                                 Report.generated_at > now - timedelta(hours=1)))
    return (n or 0) < settings.reports_per_hour


def _refuse_rate(sf: sessionmaker[Session], actor: Actor, case_id: uuid.UUID, doc_id: uuid.UUID, ip: str | None) -> None:
    try:
        with sf() as s, s.begin():
            record(s, "report.refused", actor, case_id=case_id, document_id=doc_id, client_ip=ip,
                   reason="the hourly limit was reached", details={"code": "rate_limited"})
    except Exception:  # noqa: BLE001 - the refusal itself must still reach the caller
        log.exception("could not record the refused report")
    raise ApiError(429, "rate_limited", RATE_MESSAGE)


def _refuse_live(sf: sessionmaker[Session], actor: Actor, case_id: uuid.UUID, doc_id: uuid.UUID, version_id: uuid.UUID,
                 live: LiveResult, ip: str | None) -> None:
    """A refused report is still a checkpoint: the stored original failed its check (or could not be checked)."""
    try:
        with sf() as s, s.begin():
            ev = record(s, "report.refused", actor, case_id=case_id, document_id=doc_id, version_id=version_id,
                        client_ip=ip, reason="the stored original did not pass its check",
                        details={"code": "original_check_failed", "original_check": live.result,
                                 "reasons": live.reasons[:4]})
            s.flush()
            checkpoints.record_live(s, kind="export", version_id=version_id, copy_id=None, live=live, event_id=ev.id)
    except Exception:  # noqa: BLE001
        log.exception("could not record the refused report")
    if live.result == INCONCLUSIVE:
        raise ApiError(503, "check_unavailable", "The stored original could not be checked just now, so no report was "
                       "made. Try again later.")
    raise ApiError(409, "original_check_failed", "The stored original did not pass its hash and seal check, so no "
                   "report was made. This is recorded.")


def _case_of(s: Session, case_id: uuid.UUID) -> Case:
    c = s.get(Case, case_id)
    assert c is not None
    return c


def _custody_for(s: Session, document_id: uuid.UUID) -> tuple[list[dict[str, Any]], bool]:
    rows = list(s.scalars(select(CustodyEvent).where(CustodyEvent.document_id == document_id)
                          .order_by(CustodyEvent.id).limit(CUSTODY_LIMIT + 1)))
    shown = rows[:CUSTODY_LIMIT]
    leaves = dict(s.execute(select(LedgerLeaf.custody_event_id, LedgerLeaf.leaf_index).where(
        LedgerLeaf.custody_event_id.in_([e.id for e in shown]))).all()) if shown else {}
    return ([{"id": e.id, "occurred_at": e.occurred_at, "label": label_for(e.event_type), "actor_id": e.actor_id,
              "actor_role": e.actor_role, "log_index": leaves.get(e.id)} for e in shown], len(rows) > CUSTODY_LIMIT)


def _manifest_and_signature(ks: KeyService, *, report_id: str, kind: str, document_id: uuid.UUID, version_no: int,
                            verification_id: uuid.UUID | None, pdf_sha256: str, generated_at: datetime, actor: Actor,
                            code_commit: str) -> tuple[dict[str, Any], str]:
    """Build and sign the manifest. The manifest names the key version, so the version is read first and signed with;
    if the key was rotated in between, the manifest is built again with the version that signed."""
    version = max(_public_keys(ks))
    for _ in range(3):
        manifest = sign.build_manifest(report_id=report_id, kind=kind, document_id=str(document_id),
                                       version_no=version_no, verification_id=str(verification_id) if verification_id else None,
                                       pdf_sha256=pdf_sha256, generated_at=generated_at.astimezone(timezone.utc).isoformat(),
                                       generated_by=actor.user_id, key_name=SEAL_KEY_NAME, key_version=version,
                                       code_commit=code_commit)
        try:
            sig, used = ks.sign(SEAL_KEY_NAME, sign.signed_message(manifest))
        except KeyError_:
            raise ApiError(503, "key_service_unavailable", "The key service could not be reached, so no report was "
                           "made.") from None
        if used == version:
            return manifest, sig
        version = used
    raise ApiError(503, "key_service_unavailable", "The signing key changed while signing. Try again.")


def _store_and_commit(sf: sessionmaker[Session], store: ObjectStore, settings: Settings, actor: Actor, *, kind: str,
                      subject: str, report_id: str, pdf: bytes, manifest: dict[str, Any], sig: str,
                      case_id: uuid.UUID, doc_id: uuid.UUID, version_id: uuid.UUID, verification_id: uuid.UUID | None,
                      live: LiveResult, generated_at: datetime, ip: str | None) -> dict[str, Any]:
    sha = manifest["pdf_sha256"]
    key = f"reports/{report_id}.pdf"
    retain = datetime.now(timezone.utc) + timedelta(days=settings.retention_days)
    try:
        obj = store.put_original(key, BytesIO(pdf), size=len(pdf), sha256=sha,
                                 md5_b64=b64(hashlib.md5(pdf, usedforsecurity=False).digest()),
                                 media_type="application/pdf", retain_until=retain)
    except ObjectExists:
        raise ApiError(409, "already_stored", "A stored file already uses this slot. Try again.") from None
    except StorageError:
        log.exception("storage write failed", extra={"key": key})
        raise ApiError(503, "storage_unavailable", "Storage is not available. No report was made.") from None
    try:
        with sf() as s, s.begin():
            if holds.lock_document(s, doc_id) is None:
                raise ApiError(404, "document_not_found", "No such document.")
            if s.scalar(select(Report.id).where(Report.subject == subject)) is not None:  # check again under the lock
                raise ApiError(409, "already_generated", "This report was made a moment ago. Open it from the list.")
            so = StorageObject(bucket=obj.bucket, object_key=obj.key, version_id=obj.version_id, sha256=obj.sha256,
                               size_bytes=obj.size, lock_mode=obj.lock_mode, retain_until=obj.retain_until)
            s.add(so)
            s.flush()
            ev = record(s, "report.generated", actor, case_id=case_id, document_id=doc_id, version_id=version_id,
                        client_ip=ip, details={"report_id": report_id, "kind": kind, "pdf_sha256": sha,
                                               "verification_id": str(verification_id) if verification_id else None,
                                               "key_version": manifest["key_version"], "original_check": live.result})
            s.flush()  # the event ID is needed before the row is written: the table is insert-only
            rep = Report(report_id=report_id, kind=kind, subject=subject, document_id=doc_id,
                         document_version_id=version_id, verification_id=verification_id, manifest=manifest,
                         manifest_sha256=sign.manifest_sha256(manifest), signature=sig, key_name=SEAL_KEY_NAME,
                         key_version=manifest["key_version"], storage_object_id=so.id, pdf_sha256=sha,
                         generated_by=actor.user_id, custody_event_id=ev.id, generated_at=generated_at)
            s.add(rep)
            s.add(KeyUsage(operation="sign", key_name=SEAL_KEY_NAME, key_version=manifest["key_version"],
                           bucket=obj.bucket, object_key=obj.key, purpose="report", actor=actor.user_id))
            checkpoints.record_live(s, kind="export", version_id=version_id, copy_id=None, live=live, event_id=ev.id)
            s.flush()
            return _view(rep, full=True)
    except Exception:
        _orphaned(sf, actor, obj, case_id, ip)
        raise


def _orphaned(sf: sessionmaker[Session], actor: Actor, obj: StoredObject, case_id: uuid.UUID, ip: str | None) -> None:
    log.error("stored report has no database row", extra={"key": obj.key, "version": obj.version_id})
    try:
        with sf() as s, s.begin():
            record(s, "storage.orphaned", actor, case_id=case_id, client_ip=ip,
                   details={"bucket": obj.bucket, "object_key": obj.key, "storage_version": obj.version_id,
                            "sha256": obj.sha256})
    except Exception:  # noqa: BLE001
        log.exception("could not record storage.orphaned", extra={"key": obj.key})


def _needs_sealing(ks: KeyService | None, settings: Settings) -> None:
    if ks is None or not settings.seal_at_intake:
        raise ApiError(503, "sealing_not_configured", "Sealing is not turned on in this server.")


def make_forensic(sf: sessionmaker[Session], store: ObjectStore, ks: KeyService | None, settings: Settings,
                  actor: Actor, verification_id: uuid.UUID, ip: str | None,
                  now: datetime | None = None) -> tuple[dict[str, Any], bool]:
    """(report, created). One per verification (FR-36): a second request returns the first."""
    _needs_sealing(ks, settings)
    assert ks is not None
    now = now or datetime.now(timezone.utc)
    subject = f"forensic:{verification_id}"
    with sf() as s:
        cand = s.get(Candidate, verification_id)
        if cand is None:
            raise ApiError(404, "verification_not_found", "No such verification.")
        v = s.get(DocumentVersion, cand.document_version_id)
        doc = s.get(Document, v.document_id)  # type: ignore[union-attr]
        require_member(s, actor, doc.case_id, FORENSIC_ROLES)  # type: ignore[union-attr]
        existing = s.scalar(select(Report).where(Report.subject == subject))
        if existing is not None:
            return _view(existing, full=True), False
        first = s.scalar(select(Verdict).where(Verdict.candidate_id == cand.id, Verdict.rerun_of.is_(None)))
        if first is None:
            raise ApiError(409, "not_finished", "This verification has no result yet, so there is nothing to report.")
        case_id, doc_id, version_id = doc.case_id, doc.id, v.id  # type: ignore[union-attr]
        if not _under_limit(s, actor, settings, now):
            limited = True
        else:
            limited = False
    if limited:
        _refuse_rate(sf, actor, case_id, doc_id, ip)
    live = live_check(sf, store, ks, settings, version_id)
    if live.result != EQUIVALENT:
        _refuse_live(sf, actor, case_id, doc_id, version_id, live, ip)
    facts = _forensic_facts(sf, ks, settings, actor, verification_id, now)
    report_id = sign.new_report_id()
    facts["report_id"] = report_id
    pdf = render.render_forensic(facts)
    sha = hashlib.sha256(pdf).hexdigest()
    manifest, sig = _manifest_and_signature(ks, report_id=report_id, kind="forensic", document_id=doc_id,
                                            version_no=facts["doc"]["version_no"], verification_id=verification_id,
                                            pdf_sha256=sha, generated_at=now, actor=actor, code_commit=settings.build_commit)
    view = _store_and_commit(sf, store, settings, actor, kind="forensic", subject=subject, report_id=report_id, pdf=pdf,
                             manifest=manifest, sig=sig, case_id=case_id, doc_id=doc_id, version_id=version_id,
                             verification_id=verification_id, live=live, generated_at=now, ip=ip)
    return view, True


def _forensic_facts(sf: sessionmaker[Session], ks: KeyService, settings: Settings, actor: Actor,
                    verification_id: uuid.UUID, now: datetime) -> dict[str, Any]:
    with sf() as s:
        cand = s.get(Candidate, verification_id)
        assert cand is not None
        v = s.get(DocumentVersion, cand.document_version_id)
        assert v is not None
        doc = s.get(Document, v.document_id)
        assert doc is not None
        case = _case_of(s, doc.case_id)
        first = s.scalar(select(Verdict).where(Verdict.candidate_id == cand.id, Verdict.rerun_of.is_(None)))
        assert first is not None
        values: dict[str, Any] = {}
        cmap = s.scalar(select(CandidateFieldMap).where(CandidateFieldMap.job_id == first.job_id)) \
            if first.job_id is not None else None
        fm_id = (first.record.get("original") or {}).get("field_map_id")
        if cmap is not None and fm_id:
            from ..legalhash.models import FieldMap

            omap = s.get(FieldMap, uuid.UUID(fm_id))
            if omap is not None:
                values = change_values(first.record, omap.record, cmap.record)
        custody, truncated = _custody_for(s, doc.id)
        seal = describe_seal(s, ks, settings, v)
        dates = backdating.backdating_for(s, doc, v, settings.backdating_max_days)
        return {"generated_at": now, "generated_by": actor.user_id, "code_commit": settings.build_commit,
                "app_version": APP_VERSION, "case_number": case.case_number, "case_title": case.title,
                "doc": {"id": str(doc.id), "type": doc.doc_type, "title": doc.title, "version_no": v.version_no,
                        "original_name": v.original_name, "page_count": v.page_count, "sha256": v.sha256},
                "verification": {"id": str(cand.id), "created_at": cand.created_at, "created_by": cand.created_by,
                                 "candidate_sha256": cand.sha256, "page_count": cand.page_count,
                                 "declared_redacted": cand.declared_redacted, "verdict": first.verdict,
                                 "severity": first.severity, "record": first.record, "values": values},
                "seal": seal, "custody": custody, "custody_truncated": truncated, "backdating": dates}


def make_section63(sf: sessionmaker[Session], store: ObjectStore, ks: KeyService | None, settings: Settings,
                   actor: Actor, document_id: uuid.UUID, version_no: int, ip: str | None,
                   now: datetime | None = None) -> tuple[dict[str, Any], bool]:
    """(report, created). One per document version (FR-37). IO and Supervisor members only."""
    _needs_sealing(ks, settings)
    assert ks is not None
    now = now or datetime.now(timezone.utc)
    with sf() as s:
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        require_member(s, actor, doc.case_id, SECTION63_ROLES)
        v = s.scalar(select(DocumentVersion).where(DocumentVersion.document_id == document_id,
                                                   DocumentVersion.version_no == version_no))
        if v is None:
            raise ApiError(404, "version_not_found", "No such version.")
        subject = f"section63:{v.id}"
        existing = s.scalar(select(Report).where(Report.subject == subject))
        if existing is not None:
            return _view(existing, full=True), False
        case_id, doc_id, version_id = doc.case_id, doc.id, v.id
        limited = not _under_limit(s, actor, settings, now)
    if limited:
        _refuse_rate(sf, actor, case_id, doc_id, ip)
    live = live_check(sf, store, ks, settings, version_id)
    if live.result != EQUIVALENT:
        _refuse_live(sf, actor, case_id, doc_id, version_id, live, ip)
    with sf() as s:
        v = s.get(DocumentVersion, version_id)
        doc = s.get(Document, doc_id)
        assert v is not None and doc is not None
        facts = {"generated_at": now, "generated_by": actor.user_id, "code_commit": settings.build_commit,
                 "app_version": APP_VERSION, "case_number": _case_of(s, case_id).case_number,
                 "doc": {"id": str(doc.id), "type": doc.doc_type, "title": doc.title},
                 "version": {"id": str(v.id), "no": v.version_no, "original_name": v.original_name,
                             "media_type": v.media_type, "size_bytes": v.size_bytes, "page_count": v.page_count,
                             "sha256": v.sha256, "uploaded_at": v.uploaded_at, "uploaded_by": v.uploaded_by},
                 "seal": describe_seal(s, ks, settings, v)}
    report_id = sign.new_report_id()
    facts["report_id"] = report_id
    pdf = render.render_section63(facts)
    sha = hashlib.sha256(pdf).hexdigest()
    manifest, sig = _manifest_and_signature(ks, report_id=report_id, kind="section63", document_id=doc_id,
                                            version_no=version_no, verification_id=None, pdf_sha256=sha,
                                            generated_at=now, actor=actor, code_commit=settings.build_commit)
    view = _store_and_commit(sf, store, settings, actor, kind="section63", subject=f"section63:{version_id}",
                             report_id=report_id, pdf=pdf, manifest=manifest, sig=sig, case_id=case_id, doc_id=doc_id,
                             version_id=version_id, verification_id=None, live=live, generated_at=now, ip=ip)
    return view, True


# -- reading --------------------------------------------------------------------------------------------------

def _report_for_reader(s: Session, actor: Actor, report_id: str) -> tuple[Report, Document]:
    if not sign.REPORT_ID_RE.match(report_id):
        raise ApiError(404, "report_not_found", "No such report.")
    r = s.scalar(select(Report).where(Report.report_id == report_id))
    if r is None:
        raise ApiError(404, "report_not_found", "No such report.")
    doc = s.get(Document, r.document_id)
    assert doc is not None
    require_member(s, actor, doc.case_id, _roles_for(r.kind))
    return r, doc


def get_report(sf: sessionmaker[Session], actor: Actor, report_id: str) -> dict[str, Any]:
    with sf() as s:
        r, _ = _report_for_reader(s, actor, report_id)
        return _view(r, full=True)


def list_for_document(sf: sessionmaker[Session], actor: Actor, document_id: uuid.UUID) -> list[dict[str, Any]]:
    """Reports of one document: forensic reports for any read role, Section 63 drafts only for IO and Supervisor."""
    with sf() as s:
        doc = s.get(Document, document_id)
        if doc is None:
            raise ApiError(404, "document_not_found", "No such document.")
        require_member(s, actor, doc.case_id, FORENSIC_ROLES)
        rows = s.scalars(select(Report).where(Report.document_id == document_id).order_by(Report.generated_at.desc()))
        return [_view(r) for r in rows if actor.role in _roles_for(r.kind)]


def list_mine(sf: sessionmaker[Session], actor: Actor, limit: int = 100) -> list[dict[str, Any]]:
    """Reports of every case the caller is a member of with the role they act as, newest first, with the document
    title and case number so a list can name them."""
    with sf() as s:
        q = (select(Report, Document.title, Document.doc_type, Case.case_number)
             .join(Document, Document.id == Report.document_id).join(Case, Case.id == Document.case_id)
             .join(CaseMember, (CaseMember.case_id == Case.id) & (CaseMember.user_id == actor.user_id)
                   & (CaseMember.role == actor.role))
             .order_by(Report.generated_at.desc()).limit(limit * 2))
        out = []
        for r, title, doc_type, number in s.execute(q).all():
            if actor.role in _roles_for(r.kind) and len(out) < limit:
                out.append({**_view(r), "document_title": title, "doc_type": doc_type, "case_number": number})
        return out


def _read_pdf(s: Session, store: ObjectStore, r: Report) -> bytes:
    so = s.get(StorageObject, r.storage_object_id)
    assert so is not None
    try:
        return store.read(so.object_key, so.version_id)
    except IntegrityError_:
        raise ApiError(409, "report_changed", "The stored report failed its integrity check (changed or swapped in "
                       "storage).") from None
    except StorageError:
        raise ApiError(503, "storage_unavailable", "Storage is not available.") from None


def download(sf: sessionmaker[Session], store: ObjectStore, actor: Actor, report_id: str,
             ip: str | None) -> tuple[bytes, str]:
    with sf() as s:
        r, doc = _report_for_reader(s, actor, report_id)
        data = _read_pdf(s, store, r)
        if hashlib.sha256(data).hexdigest() != r.pdf_sha256:
            raise ApiError(409, "report_changed", "The stored report does not match its recorded SHA-256.")
        case_id, doc_id, version_id, kind = doc.case_id, doc.id, r.document_version_id, r.kind
    with sf() as s, s.begin():
        record(s, "report.downloaded", actor, case_id=case_id, document_id=doc_id, version_id=version_id,
               client_ip=ip, details={"report_id": report_id, "kind": kind})
    return data, f"{'forensic-report' if kind == 'forensic' else 'section-63-draft'}-{report_id}.pdf"


def verify(sf: sessionmaker[Session], store: ObjectStore, ks: KeyService | None, actor: Actor,
           report_id: str) -> dict[str, Any]:
    """The server's own check: the PDF hash recomputed from storage, and the signature over the stored manifest."""
    keys = _public_keys(ks)
    with sf() as s:
        r, _ = _report_for_reader(s, actor, report_id)
        reasons: list[str] = []
        try:
            data: bytes | None = _read_pdf(s, store, r)
        except ApiError as e:
            data, reasons = None, [e.message]
        manifest, sig = r.manifest, r.signature
        ok_row = (manifest.get("pdf_sha256") == r.pdf_sha256 and manifest.get("report_id") == r.report_id
                  and manifest.get("kind") == r.kind)
        if not ok_row:
            reasons.append("the stored manifest does not match the report row")
        res = sign.check_report(manifest, data if data is not None else b"", sig, keys)
        if data is not None:
            reasons += res.reasons
        elif res.signature_ok is False:
            reasons += [x for x in res.reasons if "signature" in x or "key" in x]
        return {"report_id": r.report_id, "ok": bool(data is not None and res.ok and ok_row),
                "pdf_hash_ok": bool(data is not None and res.pdf_hash_ok), "signature_ok": res.signature_ok,
                "key": {"name": r.key_name, "version": r.key_version},
                "recomputed_pdf_sha256": hashlib.sha256(data).hexdigest() if data is not None else None,
                "reasons": reasons}


# -- small read routes for the role dashboards (D204) -----------------------------------------------------------

def _member_case_ids(s: Session, actor: Actor, roles: frozenset[str]) -> list[uuid.UUID]:
    if actor.role not in roles:
        return []
    return list(s.scalars(select(CaseMember.case_id).where(CaseMember.user_id == actor.user_id,
                                                            CaseMember.role == actor.role)))


def recent_documents(sf: sessionmaker[Session], actor: Actor, limit: int) -> list[dict[str, Any]]:
    """Latest uploads in the cases the caller is a member of (metadata only)."""
    with sf() as s:
        ids = _member_case_ids(s, actor, READ_ROLES)
        if not ids:
            return []
        rows = s.execute(select(DocumentVersion, Document, Case.case_number)
                         .join(Document, Document.id == DocumentVersion.document_id)
                         .join(Case, Case.id == Document.case_id).where(Document.case_id.in_(ids))
                         .order_by(DocumentVersion.uploaded_at.desc()).limit(limit)).all()
        return [{"document_id": str(d.id), "case_id": str(d.case_id), "case_number": number, "title": d.title,
                 "doc_type": d.doc_type, "version_no": v.version_no, "uploaded_by": v.uploaded_by,
                 "uploaded_at": v.uploaded_at} for v, d, number in rows]


def recent_verifications(sf: sessionmaker[Session], actor: Actor, verdict: str | None,
                         limit: int) -> list[dict[str, Any]]:
    """Latest checks in the cases the caller is a member of, optionally only one verdict (metadata only)."""
    with sf() as s:
        ids = _member_case_ids(s, actor, READ_ROLES)
        if not ids:
            return []
        q = (select(Candidate, Verdict, Document, DocumentVersion.version_no, Case.case_number)
             .join(DocumentVersion, DocumentVersion.id == Candidate.document_version_id)
             .join(Document, Document.id == DocumentVersion.document_id).join(Case, Case.id == Document.case_id)
             .outerjoin(Verdict, (Verdict.candidate_id == Candidate.id) & Verdict.rerun_of.is_(None))
             .where(Document.case_id.in_(ids)))
        if verdict:
            q = q.where(Verdict.verdict == verdict)
        rows = s.execute(q.order_by(Candidate.created_at.desc()).limit(limit)).all()
        return [{"verification_id": str(c.id), "document_id": str(d.id), "case_id": str(d.case_id),
                 "case_number": number, "title": d.title, "version_no": n, "created_by": c.created_by,
                 "created_at": c.created_at.isoformat(), "verdict": vd.verdict if vd else None,
                 "severity": vd.severity if vd else None} for c, vd, d, n, number in rows]


def open_qr_requests(sf: sessionmaker[Session], actor: Actor, limit: int) -> list[dict[str, Any]]:
    """Requests for QR-sealed copies still waiting for a Supervisor, in the caller's cases."""
    from ..verify.copies_models import QrCopyDecision, QrCopyRequest

    with sf() as s:
        ids = _member_case_ids(s, actor, frozenset({"IO", "SUPERVISOR"}))
        if not ids:
            return []
        rows = s.execute(select(QrCopyRequest, Document, DocumentVersion.version_no, Case.case_number)
                         .join(DocumentVersion, DocumentVersion.id == QrCopyRequest.document_version_id)
                         .join(Document, Document.id == DocumentVersion.document_id)
                         .join(Case, Case.id == Document.case_id)
                         .outerjoin(QrCopyDecision, QrCopyDecision.request_id == QrCopyRequest.id)
                         .where(Document.case_id.in_(ids), QrCopyDecision.id.is_(None))
                         .order_by(QrCopyRequest.requested_at.desc()).limit(limit)).all()
        return [{"id": str(rq.id), "document_id": str(d.id), "case_number": number, "title": d.title,
                 "version_no": n, "requested_by": rq.requested_by, "reason": rq.reason,
                 "requested_at": rq.requested_at, "status": "open"} for rq, d, n, number in rows]
