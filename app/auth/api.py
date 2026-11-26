"""Sign-in endpoints (Phase 16). nginx serves these under /api/auth/.

    POST /auth/login          {username, password} -> {"next": "mfa" | "enrol"}
    POST /auth/mfa            {code}  (TOTP or backup code) -> the signed-in user
    POST /auth/enrol/start    -> {secret, uri, qr_svg}  (first sign-in: set up the authenticator app)
    POST /auth/enrol/confirm  {code} -> the signed-in user and ten backup codes (shown once)
    POST /auth/logout         end this session
    POST /auth/logout-all     end every session of this user
    POST /auth/password       {current_password, new_password}: other sessions end; after a reset
                              this is the only step allowed, and it signs the user in
    POST /auth/backup-codes   {code}: ten new backup codes for yourself (needs an app code)
    GET  /auth/me             the signed-in user, or 401
    GET  /auth/sessions       your own active sessions (created, last seen, address, current)
    POST /auth/sessions/{id}/end   {current_password}: end one other session (re-authentication)

The session token lives only in an HttpOnly, SameSite=Strict cookie (Secure in the stack, with the
`__Host-` prefix so no other path or subdomain can set it). Every POST here, and every POST sent
with the cookie, must carry the header `X-Pramaan-CSRF: 1` (app/auth/csrf.py). Responses are never
cached.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from ..config import Settings
from ..deps import client_ip, session_factory
from ..errors import ApiError
from . import service
from .models import STAGE_CHANGE, STAGE_FULL

router = APIRouter(prefix="/auth", tags=["auth"])
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]


def cookie_name(settings: Settings) -> str:
    # The __Host- prefix needs Secure; the plain-HTTP phone overlay and the tests use the bare name.
    return "__Host-pramaan_session" if settings.session_cookie_secure else "pramaan_session"


def policy(settings: Settings) -> service.Policy:
    return service.Policy(idle_minutes=settings.session_idle_minutes, absolute_hours=settings.session_absolute_hours,
                          lockout_threshold=settings.lockout_threshold, lockout_minutes=settings.lockout_minutes)


def now(request: Request) -> datetime:
    clock: Callable[[], datetime] = request.app.state.clock
    return clock()


def _settings(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    if s.auth_secret_key is None:
        raise ApiError(503, "sign_in_unconfigured", "Sign-in is not set up on this server: the sign-in secret did not load from OpenBao (docs/KEY_MANAGEMENT.md).")
    return s


def _secret(s: Settings) -> str:
    return s.auth_secret_key.get_secret_value()  # type: ignore[union-attr]


def _token(request: Request) -> str | None:
    return request.cookies.get(cookie_name(request.app.state.settings))


def _set_cookie(response: Response, s: Settings, token: str, stage: str) -> None:
    max_age = s.session_absolute_hours * 3600 if stage == STAGE_FULL else service.PENDING_MINUTES * 60
    response.set_cookie(cookie_name(s), token, max_age=max_age, path="/", httponly=True,
                        secure=s.session_cookie_secure, samesite="strict")


def _clear_cookie(response: Response, s: Settings) -> None:
    response.delete_cookie(cookie_name(s), path="/", httponly=True, secure=s.session_cookie_secure, samesite="strict")


# Browsers clear the HTTP cache and local, session and IndexedDB storage of this origin (not cookies:
# the server deletes the session cookie itself, so "cookies" is left out on purpose).
CLEAR_SITE_DATA = '"cache", "storage"'


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=1024)  # long inputs are refused before hashing


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=16)


class PasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)  # the rules give the plain-English reason


class EndSessionIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)


class MeOut(BaseModel):
    user_id: str
    display_name: str
    role: str
    # True after a reset: the next and only step is POST /auth/password (the session opens nothing else)
    must_change_password: bool = False


class BackupCodesOut(BaseModel):
    backup_codes: list[str]


class EnrolStartOut(BaseModel):
    secret: str
    uri: str
    qr_svg: str


class EnrolDoneOut(BaseModel):
    user: MeOut
    backup_codes: list[str]


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, sf: SessionsDep) -> dict[str, str]:
    s = _settings(request)
    _no_store(response)
    token, stage = service.login(sf, body.username, body.password, policy=policy(s), now=now(request),
                                 ip=client_ip(request), server_secret=_secret(s))
    _set_cookie(response, s, token, stage)
    return {"next": stage}


@router.post("/mfa", response_model=MeOut)
def second_factor(body: CodeIn, request: Request, response: Response, sf: SessionsDep) -> dict[str, Any]:
    s = _settings(request)
    _no_store(response)
    token, user = service.second_factor(sf, _token(request), body.code, server_secret=_secret(s), policy=policy(s),
                                        now=now(request), ip=client_ip(request))
    _set_cookie(response, s, token, STAGE_CHANGE if user.must_change_password else STAGE_FULL)
    return service.me(user)


@router.post("/enrol/start", response_model=EnrolStartOut)
def enrol_start(request: Request, response: Response, sf: SessionsDep) -> dict[str, str]:
    s = _settings(request)
    _no_store(response)
    return service.enrol_start(sf, _token(request), server_secret=_secret(s), now=now(request))


@router.post("/enrol/confirm", response_model=EnrolDoneOut)
def enrol_confirm(body: CodeIn, request: Request, response: Response, sf: SessionsDep) -> dict[str, Any]:
    s = _settings(request)
    _no_store(response)
    token, user, codes = service.enrol_confirm(sf, _token(request), body.code, server_secret=_secret(s),
                                               policy=policy(s), now=now(request), ip=client_ip(request))
    _set_cookie(response, s, token, STAGE_CHANGE if user.must_change_password else STAGE_FULL)
    return {"user": service.me(user), "backup_codes": codes}


@router.post("/logout")
def logout(request: Request, response: Response, sf: SessionsDep) -> dict[str, int]:
    s = _settings(request)
    _no_store(response)
    n = service.logout(sf, _token(request), now=now(request), ip=client_ip(request))
    _clear_cookie(response, s)
    response.headers["Clear-Site-Data"] = CLEAR_SITE_DATA  # ASVS V14.3.1
    return {"sessions_ended": n}


@router.post("/logout-all")
def logout_all(request: Request, response: Response, sf: SessionsDep) -> dict[str, int]:
    s = _settings(request)
    _no_store(response)
    if session_user(request) is None:
        raise service.SESSION_GONE
    n = service.logout(sf, _token(request), now=now(request), ip=client_ip(request), everywhere=True)
    _clear_cookie(response, s)
    response.headers["Clear-Site-Data"] = CLEAR_SITE_DATA
    return {"sessions_ended": n}


@router.post("/password")
def change_password(body: PasswordIn, request: Request, response: Response, sf: SessionsDep) -> dict[str, Any]:
    s = _settings(request)
    _no_store(response)
    token = _token(request)
    if not token or len(token) > 128:
        raise service.SESSION_GONE
    # The service checks the session: a normal one, or the short one after a reset.
    n, new_token = service.change_password(sf, token, body.current_password, body.new_password, policy=policy(s),
                                           now=now(request), ip=client_ip(request))
    if new_token is not None:
        _set_cookie(response, s, new_token, STAGE_FULL)
    return {"other_sessions_ended": n, "signed_in": new_token is not None}


@router.post("/backup-codes", response_model=BackupCodesOut)
def backup_codes(body: CodeIn, request: Request, response: Response, sf: SessionsDep) -> dict[str, Any]:
    s = _settings(request)
    _no_store(response)
    token = _token(request)
    if not token or len(token) > 128:
        raise service.SESSION_GONE
    codes = service.own_backup_codes(sf, token, body.code, server_secret=_secret(s), policy=policy(s),
                                     now=now(request), ip=client_ip(request))
    return {"backup_codes": codes}


@router.get("/me", response_model=MeOut)
def me(request: Request, response: Response) -> dict[str, Any]:
    _settings(request)
    _no_store(response)
    user = session_user(request)
    if user is None:
        raise ApiError(401, "unauthenticated", "Sign in first.")
    return user


@router.get("/sessions")
def sessions(request: Request, response: Response, sf: SessionsDep) -> list[dict[str, Any]]:
    s = _settings(request)
    _no_store(response)
    token = _token(request)
    if session_user(request) is None or not token:
        raise ApiError(401, "unauthenticated", "Sign in first.")
    return service.list_sessions(sf, token, policy=policy(s), now=now(request))


def _full_session_token(request: Request) -> str:
    """Dependency: the caller's session token, or 401. It runs before the body is read."""
    _settings(request)
    token = _token(request)
    if session_user(request) is None or not token:
        raise ApiError(401, "unauthenticated", "Sign in first.")
    return token


@router.post("/sessions/{session_id}/end")
def end_session(session_id: uuid.UUID, body: EndSessionIn, request: Request, response: Response, sf: SessionsDep,
                token: Annotated[str, Depends(_full_session_token)]) -> dict[str, bool]:
    s = _settings(request)
    _no_store(response)
    service.end_one_session(sf, token, session_id, body.current_password, policy=policy(s), now=now(request),
                            ip=client_ip(request))
    return {"ended": True}


def session_user(request: Request) -> dict[str, Any] | None:
    """The signed-in user of the request's session cookie (cached on the request), or None."""
    if hasattr(request.state, "session_user"):
        return request.state.session_user  # type: ignore[no-any-return]
    s: Settings = request.app.state.settings
    token = _token(request)
    found = None
    if token and s.auth_secret_key is not None and len(token) <= 128:
        u = service.resolve(request.app.state.session_factory, token, policy=policy(s), now=now(request))
        found = service.me(u) if u is not None else None
    request.state.session_user = found
    return found
