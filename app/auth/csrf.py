"""Cross-site request forgery guard (Phase 16, ASVS V3.5).

A browser sends the session cookie on its own, so a state-changing request must also prove it
came from this app's own pages. Two layers:
1. The cookie is SameSite=Strict, so other sites' pages do not get it attached at all.
2. Every POST, PUT, PATCH or DELETE that carries the session cookie, and every one to /auth/,
   must have the header `X-Pramaan-CSRF: 1`. A page on another origin cannot add a custom header
   to a cross-origin request without a CORS preflight, and this API answers no preflight.

Requests that name the caller in headers (the development identity, automated tests only) carry
no cookie, so they are not exposed to this attack and are not checked.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from ..logs import request_id_var

HEADER = "x-pramaan-csrf"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
COOKIE_NAMES = ("__Host-pramaan_session", "pramaan_session")


def needs_check(request: Request) -> bool:
    if request.method in SAFE_METHODS:
        return False
    return request.url.path.startswith("/auth/") or any(c in request.cookies for c in COOKIE_NAMES)


async def csrf_guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    if needs_check(request) and request.headers.get(HEADER) != "1":
        return JSONResponse(status_code=403, content={
            "error": "csrf_check_failed", "request_id": request_id_var.get(),
            "message": "The request did not come from the Pramaan app. Reload the page and try again."})
    return await call_next(request)
