"""Account administration for the Admin role (Phase 17). nginx serves it under /api/admin/.

    GET  /admin/users                       accounts, with status (never password data)
    GET  /admin/health                      service health (the body of /health; nginx hides /health)
    POST /admin/users/{username}/disable    ends every session of the account (ASVS V7.4.2)
    POST /admin/users/{username}/enable
    POST /admin/users/{username}/unlock
    POST /admin/users/{username}/role       {role}: IO, CLERK or AUDITOR only

An Admin manages accounts and nothing else: no case, document, page, OCR result or verification
is open to the Admin role (D13). Granting the Supervisor or Admin role and resetting a password or
second factor need a second person: they go through /approvals (app/access/approvals.py).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from ..auth import service as auth_service
from ..auth.api import now
from ..auth.models import User
from ..custody.events import record
from ..deps import client_ip, session_factory
from ..errors import AccessDenied, ApiError
from .identity import ADMIN_ROLES, Actor, current_actor

router = APIRouter(prefix="/admin", tags=["admin"])
ActorDep = Annotated[Actor, Depends(current_actor)]
SessionsDep = Annotated[sessionmaker[Session], Depends(session_factory)]

# Roles one Admin may set alone. SUPERVISOR and ADMIN need a second approver (two-person rule).
SINGLE_ADMIN_ROLES = frozenset({"IO", "CLERK", "AUDITOR"})


def require_admin(actor: Actor) -> None:
    if actor.role not in ADMIN_ROLES:
        raise AccessDenied("role_not_allowed", "Only an Admin manages accounts.", actor)


def _user(s: Session, username: str) -> User:
    u = s.scalar(select(User).where(User.username == username))
    if u is None:
        raise ApiError(404, "user_not_found", "No such user.")
    return u


def _no_self(actor: Actor, username: str) -> None:
    if actor.user_id == username:
        raise AccessDenied("not_on_yourself", "You cannot change your own account here.", actor)


def user_out(u: User) -> dict[str, Any]:
    return {"user_id": u.username, "display_name": u.display_name, "role": u.role, "disabled": u.disabled,
            "mfa_enrolled": u.mfa_enrolled, "locked_until": u.locked_until, "created_at": u.created_at,
            "password_changed_at": u.password_changed_at}


class RoleIn(BaseModel):
    role: str = Field(min_length=2, max_length=16)


@router.get("/users")
def list_users(request: Request, actor: ActorDep, sf: SessionsDep) -> list[dict[str, Any]]:
    require_admin(actor)
    with sf() as s, s.begin():
        users = list(s.scalars(select(User).order_by(User.username)))
        record(s, "admin.users_listed", actor, client_ip=client_ip(request), details={"count": len(users)})
        return [user_out(u) for u in users]


@router.get("/health")
async def service_health(request: Request, actor: ActorDep) -> dict[str, Any]:
    """The same body as GET /health, for the Admin screen (Phase 26, D207). nginx does not serve /health to browsers
    (ASVS V13.4.5), so the screen reads it here. Names and status of services only; always 200."""
    require_admin(actor)
    from ..health import run_checks

    ok, body = await run_checks(request.app.state.settings, request.app.state.checks)
    return {"ok": ok, **body}


@router.post("/users/{username}/disable")
def disable(username: str, request: Request, actor: ActorDep, sf: SessionsDep) -> dict[str, int]:
    require_admin(actor)
    _no_self(actor, username)
    with sf() as s:
        _user(s, username)
    return {"sessions_ended": auth_service.set_disabled(sf, username, True, by=actor, now=now(request))}


@router.post("/users/{username}/enable")
def enable(username: str, request: Request, actor: ActorDep, sf: SessionsDep) -> dict[str, bool]:
    require_admin(actor)
    _no_self(actor, username)
    with sf() as s:
        _user(s, username)
    auth_service.set_disabled(sf, username, False, by=actor, now=now(request))
    return {"enabled": True}


@router.post("/users/{username}/unlock")
def unlock(username: str, request: Request, actor: ActorDep, sf: SessionsDep) -> dict[str, bool]:
    require_admin(actor)
    if not auth_service.unlock(sf, username, by=actor, now=now(request)):
        raise ApiError(404, "user_not_found", "No such user.")
    return {"unlocked": True}


@router.post("/users/{username}/role")
def set_role(username: str, body: RoleIn, request: Request, actor: ActorDep, sf: SessionsDep) -> dict[str, Any]:
    require_admin(actor)
    _no_self(actor, username)
    role = body.role.upper()
    if role not in SINGLE_ADMIN_ROLES:
        raise ApiError(422, "needs_second_approver",
                       "Granting the SUPERVISOR or ADMIN role needs a second person: request it under /approvals.")
    with sf() as s, s.begin():
        u = _user(s, username)
        old = u.role
        u.role = role
        record(s, "auth.role_changed", actor, client_ip=client_ip(request),
               details={"user": username, "from": old, "to": role, "approval": None})
        return {"user_id": username, "role": role, "previous_role": old}
