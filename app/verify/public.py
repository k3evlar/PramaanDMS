"""The public check page, API side (Phase 23, D51, threats T29 to T34).

Anyone can send a photo or a PDF of a QR-sealed copy, without signing in. The API only guards and queues:
it checks the file the way every other upload is checked (type, size, page and pixel limits, the PDF guard and the
virus scan), puts it in short-lived storage (app/verify/scratch.py, not evidence storage), writes a `public_checks`
row and sends the worker a task. The worker reads the QR, checks its signature and the copy, runs the normal
Legal Hash check against that version, and writes the one result (app/verify/public_task.py).

What a visitor gets back is ONE fixed message from the closed list `MESSAGES`. The outcome names follow the staff
verdicts. No response and no error from the public routes holds a field name, a value, a location, a page number, a
title, a case number, OCR text, a score or the document ID. The copy ID printed on the paper may be shown.
`tests/app/test_public_check.py` walks every route and every outcome and fails if any of that shows up.

Staff with access to the case see the full change list: the check is stored as a verification (a candidate and a
verdict) linked to the copy, the document and the version, and shows on the document page.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import Actor
from ..config import Settings
from ..custody.events import record
from ..db import utcnow
from ..errors import ApiError
from ..evidence.filetypes import Limits, RejectedFile
from ..evidence.scan import Quarantine
from .copies_models import PublicCheck, PublicCheckResult, QrCopy
from .scratch import ScratchStore
from .service import CandidateFile, VerifyService

log = logging.getLogger("pramaan.public")
PUBLIC = Actor("public", "PUBLIC")  # the actor of every public event: no account, no role in any case

# The closed list. Keys are the outcome codes stored in `public_check_results`; the text is all a visitor sees.
MESSAGES: dict[str, str] = {
    "match": "This copy matches the sealed record.",
    "critical_change": "A critical field was changed.",
    "minor_change": "A minor change was found compared with the sealed record.",
    "unreadable": "We could not check this copy. Please take a clearer photo of the whole page.",
    "qr_invalid": "This QR code is not valid.",
    "no_qr": "No QR code was found on this page.",
    "unavailable": "The check is not available just now. Please try again later.",
}
# Answers to a request that never became a check. Also fixed text.
REFUSALS: dict[str, tuple[int, str]] = {
    "file_not_accepted": (422, "This file could not be accepted. Send one photo, or one PDF, of the page."),
    "rate_limited": (429, "Too many checks from this address. Wait a minute and try again."),
    "busy": (429, "The check is busy. Please try again in a few minutes."),
    "not_found": (404, "This check was not found. It may have expired."),
    "unavailable": (503, MESSAGES["unavailable"]),
}


def refusal(code: str) -> ApiError:
    status, text = REFUSALS[code]
    return ApiError(status, code, text)


def outcome_for(verdict: str, severity: str) -> str:
    """The staff verdict as a public outcome. Same names, fewer words."""
    if verdict in ("Identical", "Equivalent"):
        return "match"
    if verdict == "Tampered":
        return "critical_change" if severity == "Major" else "minor_change"
    return "unreadable"  # Inconclusive, Not supported


def ip_tag(address: str | None, secret: str) -> str:
    """A keyed hash of the client address (HMAC with the server secret, like the unknown-user name tag). The log keeps
    this, never the address. The same address gives the same tag, so repeated use shows, but the address can not be
    read back from it without the secret."""
    return hmac.new(secret.encode(), b"pramaan-public-ip:" + (address or "unknown").encode(), hashlib.sha256).hexdigest()[:16]


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def manifest_key(check_id: uuid.UUID) -> str:
    return f"public:{check_id}:manifest"


def file_key(check_id: uuid.UUID, i: int) -> str:
    return f"public:{check_id}:{i}"


def page_key(check_id: uuid.UUID, i: int) -> str:
    """One page of the copy being checked, with its QR block painted over (made by the worker)."""
    return f"public:{check_id}:page{i}"


def start_check(sf: sessionmaker[Session], settings: Settings, quarantine: Quarantine | None, scratch: ScratchStore,
                enqueue: Any, files: list[CandidateFile], client_ip: str | None) -> dict[str, str]:
    """Guard the upload, keep it for the check, queue the check. Returns the token the visitor polls with."""
    if settings.auth_secret_key is None:
        raise refusal("unavailable")
    tag = ip_tag(client_ip, settings.auth_secret_key.get_secret_value())
    now = utcnow()
    with sf() as s:
        recent = s.scalar(select(func.count()).select_from(PublicCheck).where(
            PublicCheck.ip_tag == tag, PublicCheck.created_at > now - timedelta(minutes=1)))
        if recent >= settings.public_checks_per_minute:
            raise refusal("rate_limited")
        waiting = s.scalar(select(func.count()).select_from(PublicCheck).where(
            PublicCheck.created_at > now - timedelta(minutes=settings.public_scratch_minutes),
            ~select(PublicCheckResult.id).where(PublicCheckResult.check_id == PublicCheck.id).exists()))
        if waiting >= settings.public_pending_max:
            raise refusal("busy")
    svc = VerifyService(sf, None, settings, quarantine)  # type: ignore[arg-type]
    svc.limits = Limits(settings.public_max_upload_bytes, settings.max_pages, settings.max_image_pixels,
                        settings.max_pdf_decoded_bytes, settings.max_pdf_page_pixels)
    try:
        checked = svc._check_files(files)
        if quarantine is not None:
            for c in checked:
                quarantine.check(c.fp, sha256=c.digest.sha256, size=c.digest.size, md5_b64=c.digest.md5_b64,
                                 media_type=c.media_type, source="public", actor=PUBLIC, sf=sf, case_id=None,
                                 document_id=None, client_ip=None)
    except (RejectedFile, ApiError) as e:
        code = getattr(e, "code", "refused")
        _log_refused(sf, tag, code)
        if isinstance(e, ApiError) and e.status == 503:
            raise refusal("unavailable") from None  # the scanner is down: fail closed, say nothing more
        raise refusal("file_not_accepted") from None
    token = secrets.token_urlsafe(32)
    check_id = uuid.uuid4()
    ttl = settings.public_scratch_minutes * 60
    manifest = []
    for i, c in enumerate(checked):
        c.fp.seek(0)
        scratch.put(file_key(check_id, i), c.fp.read(), ttl)
        manifest.append({"sha256": c.digest.sha256, "media_type": c.media_type, "page_count": c.pages,
                         "size_bytes": c.digest.size})
    scratch.put(manifest_key(check_id), json.dumps(manifest).encode(), ttl)
    with sf() as s, s.begin():
        s.add(PublicCheck(id=check_id, token_hash=token_hash(token), ip_tag=tag, file_count=len(checked)))
    enqueue(check_id)
    return {"token": token, "status": "working"}


def _log_refused(sf: sessionmaker[Session], tag: str, code: str) -> None:
    try:
        with sf() as s, s.begin():
            record(s, "public.verified", PUBLIC, details={"outcome": "not_accepted", "ip_tag": tag, "code": code})
    except Exception:  # noqa: BLE001 - the refusal itself must still reach the visitor
        log.exception("could not record a refused public upload")


def get_status(sf: sessionmaker[Session], settings: Settings, token: str) -> dict[str, Any]:
    """Working, or the one fixed answer. Nothing but the message, the outcome code and the printed copy ID."""
    if not (8 <= len(token) <= 128):
        raise refusal("not_found")
    with sf() as s:
        chk = s.scalar(select(PublicCheck).where(PublicCheck.token_hash == token_hash(token)))
        if chk is None:
            raise refusal("not_found")
        res = s.scalar(select(PublicCheckResult).where(PublicCheckResult.check_id == chk.id))
        if res is None:
            if utcnow() - chk.created_at > timedelta(minutes=settings.public_scratch_minutes + 2):
                return {"status": "done", "outcome": "unavailable", "message": MESSAGES["unavailable"], "copy_id": None}
            return {"status": "working"}
        copy = s.get(QrCopy, res.copy_ref) if res.copy_ref else None
        return {"status": "done", "outcome": res.outcome, "message": MESSAGES[res.outcome],
                "copy_id": copy.copy_id if copy and res.outcome in ("match", "critical_change", "minor_change") else None}
