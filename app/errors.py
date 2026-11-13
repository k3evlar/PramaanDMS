"""One error shape for the API: {"error": code, "message": text, "request_id": id}.

`code` is stable for clients and tests. `message` is plain English for people and never
contains document content, secrets or stack traces (ASVS V16.5.1).
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .logs import request_id_var


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class AccessDenied(ApiError):
    """A refused authorization (403): not a member of the case, or the role may not do this.

    The error handler writes an `access.denied` custody event for it in its own transaction
    (ASVS V16.3.2), with the route and the IDs from the path, never content. Flows that already
    write their own refusal event (upload.rejected, verify.rejected) set `logged`.
    """

    def __init__(self, code: str, message: str, actor: Any, case_id: uuid.UUID | None = None) -> None:
        super().__init__(403, code, message)
        self.actor, self.case_id, self.logged = actor, case_id, False


def _body(code: str, message: str) -> dict[str, str]:
    return {"error": code, "message": message, "request_id": request_id_var.get()}


log = logging.getLogger("pramaan.api")


def _record_denied(request: Request, exc: AccessDenied) -> None:
    from .custody.events import record
    from .deps import client_ip

    route = request.scope.get("route")
    details: dict[str, Any] = {"code": exc.code, "method": request.method,
                               "route": getattr(route, "path", request.url.path)}
    details.update({k: str(v)[:64] for k, v in request.path_params.items()})
    try:
        with request.app.state.session_factory() as s, s.begin():
            record(s, "access.denied", exc.actor, case_id=exc.case_id, client_ip=client_ip(request), details=details)
    except Exception:  # noqa: BLE001 - the refusal itself must still reach the caller
        log.exception("could not record access.denied", extra={"code": exc.code})


def install(app: FastAPI) -> None:
    @app.exception_handler(AccessDenied)
    async def _denied(request: Request, exc: AccessDenied) -> JSONResponse:
        if not exc.logged:
            from starlette.concurrency import run_in_threadpool

            await run_in_threadpool(_record_denied, request, exc)
        return JSONResponse(status_code=exc.status, content=_body(exc.code, exc.message))

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content=_body(exc.code, exc.message))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Field names only; the submitted values are not echoed back.
        fields = sorted({".".join(str(p) for p in e.get("loc", ())[1:]) or "body" for e in exc.errors()})
        return JSONResponse(status_code=422, content=_body("invalid_request", "Check these fields: " + ", ".join(fields)))

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        messages = {404: "Not found.", 405: "Method not allowed.", 413: "The request is too large."}
        code = {404: "not_found", 405: "method_not_allowed", 413: "too_large"}.get(exc.status_code, "http_error")
        return JSONResponse(status_code=exc.status_code, content=_body(code, messages.get(exc.status_code, "Request failed.")),
                            headers=getattr(exc, "headers", None))
