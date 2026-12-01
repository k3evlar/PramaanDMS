"""FastAPI application factory.

Phase 3 provides the skeleton: settings, JSON logging, request IDs, safe error handling and
health endpoints. Phase 5 adds cases and evidence intake. Later phases add their routers
here (see ARCHITECTURE.md modules).

Tests pass their own session factory and object store (SQLite and an in-memory store);
the running stack builds them from settings (PostgreSQL and SeaweedFS).
"""

from __future__ import annotations

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from . import errors
from .access.admin_api import router as admin_router
from .access.approvals_api import router as approvals_router
from .auth.api import router as auth_router
from .auth.csrf import csrf_guard
from .cases.api import router as cases_router
from .custody.api import doc_router as custody_doc_router
from .custody.api import router as custody_router
from .config import Settings, get_settings
from .db import get_engine, make_session_factory, utcnow
from .evidence.api import router as evidence_router
from .evidence.storage import ObjectStore, S3ObjectStore
from .health import DEFAULT_CHECKS, Check, run_checks
from .legalhash.api import router as ocr_router
from .investigate.api import router as investigate_router
from .ledger.api import router as ledger_router
from .reports.api import router as reports_router
from .seal.api import router as seal_router
from .verify.api import router as verify_router
from .verify.copies_api import router as copies_router
from .verify.public_api import router as public_router
from .verify.scratch import ScratchStore, ValkeyScratch
from .limits import FORM_OVERHEAD, BodySizeLimit
from .logs import configure_logging, request_id_var
from .version import APP_VERSION

log = logging.getLogger("pramaan.api")

# An incoming request ID (for example set by nginx) is accepted only if it looks safe;
# otherwise a new one is generated. This keeps log lines and headers clean.
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,64}$")


def _celery_enqueue(s: Settings, task: str = "pramaan.ocr") -> Callable[[uuid.UUID], None]:
    """Send a worker task by name, so the API image needs no OCR code (built on first use)."""
    holder: dict[str, object] = {}

    def enqueue(job_id: uuid.UUID) -> None:
        if "app" not in holder:
            from .worker import make_celery
            holder["app"] = make_celery(s)
        holder["app"].send_task(task, args=[str(job_id)])  # type: ignore[attr-defined]
    return enqueue


def build_key_service(s: Settings):  # type: ignore[no-untyped-def]
    """The OpenBao key service for this process (Phase 18); fails closed without a token."""
    from .config import ConfigError
    from .crypto.keys import OpenBaoKeyService

    token = s.bao_token()
    if not token:
        raise ConfigError("PRAMAAN_ENCRYPT_AT_REST is on but there is no OpenBao token (PRAMAAN_OPENBAO_TOKEN_FILE)")
    return OpenBaoKeyService(str(s.openbao_addr), token, timeout=s.health_timeout_seconds * 3)


def create_app(settings: Settings | None = None, checks: dict[str, Check] | None = None,
               session_factory: sessionmaker[Session] | None = None,
               object_store: ObjectStore | None = None,
               enqueue_ocr: Callable[[uuid.UUID], None] | None = None,
               enqueue_verify: Callable[[uuid.UUID], None] | None = None,
               enqueue_seal: Callable[[uuid.UUID], None] | None = None,
               enqueue_public: Callable[[uuid.UUID], None] | None = None, scratch: ScratchStore | None = None,
               clock: Callable[[], datetime] | None = None, key_service=None,
               scanner=None, quarantine_store: ObjectStore | None = None) -> FastAPI:  # type: ignore[no-untyped-def]
    s = settings or get_settings()
    configure_logging(s.log_level)
    app = FastAPI(
        title="Pramaan DMS API",
        version=APP_VERSION,
        docs_url="/docs" if s.expose_api_docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if s.expose_api_docs else None,
    )
    app.state.settings = s
    app.state.checks = checks if checks is not None else DEFAULT_CHECKS
    # Neither connects yet: the engine and the S3 client connect on first use.
    app.state.session_factory = session_factory or make_session_factory(get_engine(s))
    store = object_store or S3ObjectStore.from_settings(s)
    # Phase 18: files are encrypted before they reach storage when PRAMAAN_ENCRYPT_AT_REST is on.
    app.state.key_service = key_service or (build_key_service(s) if (s.encrypt_at_rest or s.seal_at_intake) else None)
    if s.encrypt_at_rest:
        from .crypto.store import EncryptingObjectStore

        store = EncryptingObjectStore(store, app.state.key_service, app.state.session_factory)
        from .crypto.dbfield import set_key_service

        set_key_service(app.state.key_service, allow_plain_rows=s.allow_plain_content_rows)  # content rows
    app.state.object_store = store
    # Phase 22: virus scan before intake; infected files go to their own encrypted bucket (app/evidence/scan.py).
    from .evidence.scan import build_quarantine

    qstore = quarantine_store
    if qstore is None:
        qstore = S3ObjectStore(endpoint=str(s.s3_endpoint).rstrip("/"), access_key=s.s3_access_key.get_secret_value(),
                               secret_key=s.s3_secret_key.get_secret_value(), bucket=s.quarantine_bucket)
        if s.encrypt_at_rest:
            from .crypto.store import EncryptingObjectStore

            qstore = EncryptingObjectStore(qstore, app.state.key_service, app.state.session_factory)
    app.state.quarantine = build_quarantine(s, qstore, scanner)
    # OCR runs in the worker; the API only puts the job id on the queue (Phase 6).
    app.state.enqueue_ocr = enqueue_ocr or _celery_enqueue(s)
    app.state.enqueue_verify = enqueue_verify or _celery_enqueue(s, "pramaan.verify")  # Phase 8
    # Phase 19: sign every new version at intake; the worker time-stamps it (task pramaan.seal_timestamp).
    app.state.sealer = None
    app.state.enqueue_seal = enqueue_seal or _celery_enqueue(s, "pramaan.seal_timestamp")
    # Phase 23: files of the public check wait in short-lived storage for the worker (D189); no evidence storage.
    app.state.enqueue_public = enqueue_public or _celery_enqueue(s, "pramaan.public_check")
    app.state.scratch = scratch or ValkeyScratch(s.valkey_url.get_secret_value())
    if s.seal_at_intake:
        from .seal.service import Sealer

        app.state.sealer = Sealer(app.state.key_service)
    app.state.clock = clock or utcnow  # sign-in and session times (Phase 16); tests pass their own
    errors.install(app)
    # Added first, so it runs inside the request-ID middleware below.
    app.add_middleware(BodySizeLimit, max_body=s.max_upload_bytes + FORM_OVERHEAD)

    # Registered before the request-ID middleware, so it runs inside it and its 403 has an ID.
    app.middleware("http")(csrf_guard)

    @app.middleware("http")
    async def request_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        incoming = request.headers.get("x-request-id", "")
        rid = incoming if REQUEST_ID_PATTERN.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(rid)
        start = time.perf_counter()
        status = 500
        try:
            try:
                response = await call_next(request)
            except Exception as exc:  # noqa: BLE001 - turn any crash into a safe response
                # Handled here, while the request ID is still set, so the caller can quote it.
                # Full detail goes to the server log only (ASVS V16.5.1).
                log.error("unhandled error", exc_info=exc, extra={"path": request.url.path})
                response = JSONResponse(status_code=500, content={"error": "internal_error", "request_id": rid})
            status = response.status_code
            # Nothing the API answers is cached by browsers or proxies (ASVS V14.2.2, V14.3.2).
            response.headers.setdefault("Cache-Control", "no-store")
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            # Path only, never the query string (ASVS V14.2.1: no sensitive data from URLs in logs).
            log.info("request", extra={"method": request.method, "path": request.url.path, "status": status,
                                       "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                                       "client": request.client.host if request.client else None})
            request_id_var.reset(token)

    @app.get("/health/live", tags=["health"])
    async def live() -> dict[str, str]:
        return {"status": "ok", "version": APP_VERSION}

    @app.get("/health", tags=["health"])
    async def health(request: Request) -> JSONResponse:
        ok, body = await run_checks(request.app.state.settings, request.app.state.checks)
        return JSONResponse(status_code=200 if ok else 503, content=body)

    app.include_router(auth_router)
    app.include_router(cases_router)
    app.include_router(evidence_router)
    app.include_router(ocr_router)
    app.include_router(verify_router)
    app.include_router(copies_router)  # Phase 23: QR-sealed copies (Supervisor issues, IO requests)
    app.include_router(public_router)  # Phase 23: public check page, no sign-in
    app.include_router(investigate_router)  # Phase 24: tamper window and its log proofs
    app.include_router(reports_router)  # Phase 26: signed reports, Section 63 drafts and dashboard reads
    app.include_router(seal_router)  # Phase 19
    app.include_router(ledger_router)  # Phase 20: Auditors read the transparency log
    app.include_router(custody_router)  # Phase 17: Auditors read the custody log
    app.include_router(custody_doc_router)  # Phase 21: custody timeline and legal hold of a document
    app.include_router(admin_router)  # Phase 17: Admins manage accounts, never evidence
    app.include_router(approvals_router)  # Phase 17: the two-person rule

    log.info("api started", extra={"version": APP_VERSION, "commit": s.build_commit, "env": s.env})
    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn app.main:app` builds the app on first access, so importing this module in
    # tests does not require a configured environment.
    if name == "app":
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)
