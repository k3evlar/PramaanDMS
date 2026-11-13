"""Sign-in: password, second factor, sessions and lockout (Phase 16).

Flow:
1. `login(user name, password)`: right password -> a short session at stage "mfa" (or "enrol"
   when the account has no second factor yet). A wrong password never says whether the user
   name exists, and takes as long as a right one.
2. `second_factor(code)`: a TOTP code (or a backup code) -> the session is replaced by a new one
   at stage "full" (a new token: the pre-login token cannot be reused).
   `enrol_start` / `enrol_confirm` set up the authenticator app first and hand out backup codes.
3. `resolve(token)`: a full session that is not revoked, not past its absolute end and used
   within the idle limit; each use moves the idle limit on.

Lockout: wrong passwords and wrong codes count together; at `lockout_threshold` in a row the
account is locked for `lockout_minutes` and unlocks by itself after that. Every step is a
custody event (auth.*), with the user name and never the password or the code.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ..access.identity import USER_RE, Actor
from ..custody.events import record
from ..errors import ApiError
from . import mfa, passwords
from .models import STAGE_ENROL, STAGE_FULL, STAGE_MFA, AuthSession, BackupCode, User

PENDING_MINUTES = 5  # between the password and the second factor
TOUCH_SECONDS = 60  # the idle clock is written at most once a minute


@dataclass(frozen=True)
class Policy:
    idle_minutes: int = 15
    absolute_hours: int = 8
    lockout_threshold: int = 5
    lockout_minutes: int = 15


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _actor(u: User | None, username: str = "") -> Actor:
    if u is not None:
        return Actor(u.username, u.role)
    return Actor(username if USER_RE.match(username) else "invalid", "NONE")


def _new_session(s: Session, user: User, stage: str, now: datetime, minutes: float, ip: str | None) -> str:
    token = secrets.token_urlsafe(32)
    s.add(AuthSession(token_hash=token_hash(token), user_id=user.id, stage=stage, created_at=now, last_seen_at=now,
                      expires_at=now + timedelta(minutes=minutes), client_ip=ip))
    return token


def _locked(u: User, now: datetime) -> bool:
    return u.locked_until is not None and u.locked_until > now


def _fail(s: Session, u: User, policy: Policy, now: datetime, ip: str | None, event: str) -> None:
    """Count a wrong password or code; lock the account at the threshold."""
    u.failed_attempts += 1
    record(s, event, _actor(u), client_ip=ip, details={"failed_in_a_row": u.failed_attempts})
    if u.failed_attempts >= policy.lockout_threshold:
        u.locked_until = now + timedelta(minutes=policy.lockout_minutes)
        u.failed_attempts = 0
        record(s, "auth.locked", _actor(u), client_ip=ip,
               details={"until": u.locked_until.isoformat(), "minutes": policy.lockout_minutes})


def locked(policy: Policy) -> ApiError:
    return ApiError(429, "account_locked", f"Too many failed attempts. Wait {policy.lockout_minutes} minutes, "
                    "then try again, or ask an administrator to unlock the account.")


WRONG_PASSWORD = ApiError(401, "sign_in_failed", "The user name or password is wrong.")
WRONG_CODE = ApiError(401, "code_wrong", "The code is wrong or was already used.")
SESSION_GONE = ApiError(401, "session_expired", "Your session has ended. Sign in again.")


def login(sf: sessionmaker[Session], username: str, password: str, *, policy: Policy, now: datetime,
          ip: str | None) -> tuple[str, str]:
    """(token, stage) after a right password; raises ApiError otherwise."""
    username = username.strip()
    with sf() as s, s.begin():
        u = s.scalar(select(User).where(User.username == username)) if USER_RE.match(username) else None
        if u is None or u.disabled:
            passwords.verify(passwords.dummy_hash(), password)  # same time as a real check
            record(s, "auth.login_failed", _actor(u, username), client_ip=ip, details={"reason": "unknown_or_disabled"})
            failure: ApiError = WRONG_PASSWORD
        elif _locked(u, now):
            passwords.verify(passwords.dummy_hash(), password)  # same time as a real check
            record(s, "auth.login_blocked", _actor(u), client_ip=ip, details={"until": u.locked_until.isoformat()})  # type: ignore[union-attr]
            failure = locked(policy)
        elif not passwords.verify(u.password_hash, password):
            _fail(s, u, policy, now, ip, "auth.login_failed")
            failure = locked(policy) if _locked(u, now) else WRONG_PASSWORD
        else:
            if passwords.needs_rehash(u.password_hash):
                u.password_hash = passwords.hash_password(password)
            stage = STAGE_MFA if u.mfa_enrolled else STAGE_ENROL
            token = _new_session(s, u, stage, now, PENDING_MINUTES, ip)
            record(s, "auth.password_ok", _actor(u), client_ip=ip, details={"next": stage})
            return token, stage
    raise failure  # raised after the transaction, so the failure count and events are kept


def _pending(s: Session, token: str | None, stage: str, now: datetime) -> tuple[AuthSession, User]:
    if not token:
        raise SESSION_GONE
    a = s.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash(token)))
    if a is None or a.revoked_at is not None or a.expires_at <= now or a.stage != stage:
        raise SESSION_GONE
    u = s.get(User, a.user_id)
    if u is None or u.disabled:
        raise SESSION_GONE
    return a, u


def _promote(s: Session, a: AuthSession, u: User, policy: Policy, now: datetime, ip: str | None) -> str:
    a.revoked_at = now
    u.failed_attempts = 0
    return _new_session(s, u, STAGE_FULL, now, policy.absolute_hours * 60, ip)


def second_factor(sf: sessionmaker[Session], token: str | None, code: str, *, server_secret: str, policy: Policy,
                  now: datetime, ip: str | None) -> tuple[str, User]:
    """A TOTP or backup code after the password; returns the new full session token and the user."""
    failure: ApiError
    with sf() as s, s.begin():
        a, u = _pending(s, token, STAGE_MFA, now)
        if _locked(u, now):
            record(s, "auth.login_blocked", _actor(u), client_ip=ip, details={"step": "second_factor"})
            failure = locked(policy)
        else:
            secret = mfa.open_secret(u.totp_secret_enc, server_secret) if u.totp_secret_enc else ""
            step = mfa.check_totp(secret, code, u.totp_last_step, now) if secret else None
            method = "totp"
            if step is None and mfa.looks_like_backup_code(code):
                unused = s.scalars(select(BackupCode).where(BackupCode.user_id == u.id, BackupCode.used_at.is_(None)))
                bc = next((c for c in unused if mfa.backup_code_matches(c.code_hash, code)), None)
                if bc is not None:
                    bc.used_at = now
                    method = "backup_code"
                    left = s.scalar(select(BackupCode.id).where(BackupCode.user_id == u.id, BackupCode.used_at.is_(None),
                                                                 BackupCode.id != bc.id).limit(1))
                    record(s, "auth.backup_code_used", _actor(u), client_ip=ip, details={"codes_left": left is not None})
            if step is None and method != "backup_code":
                _fail(s, u, policy, now, ip, "auth.mfa_failed")
                a.revoked_at = now if _locked(u, now) else None
                failure = locked(policy) if _locked(u, now) else WRONG_CODE
            else:
                if step is not None:
                    u.totp_last_step = step
                new = _promote(s, a, u, policy, now, ip)
                record(s, "auth.login_succeeded", _actor(u), client_ip=ip, details={"second_factor": method})
                s.flush()
                s.expunge(u)
                return new, u
    raise failure


def enrol_start(sf: sessionmaker[Session], token: str | None, *, server_secret: str, now: datetime) -> dict[str, str]:
    """A new authenticator secret for an account without one (the previous unconfirmed one is replaced)."""
    with sf() as s, s.begin():
        _, u = _pending(s, token, STAGE_ENROL, now)
        secret = mfa.new_secret()
        u.totp_secret_enc = mfa.seal_secret(secret, server_secret)
        uri = mfa.provisioning_uri(secret, u.username)
        return {"secret": secret, "uri": uri, "qr_svg": mfa.qr_svg(uri)}


def enrol_confirm(sf: sessionmaker[Session], token: str | None, code: str, *, server_secret: str, policy: Policy,
                  now: datetime, ip: str | None) -> tuple[str, User, list[str]]:
    """The first code from the app turns the second factor on; returns the full session token, the
    user and ten new backup codes (shown once)."""
    failure: ApiError
    with sf() as s, s.begin():
        a, u = _pending(s, token, STAGE_ENROL, now)
        if not u.totp_secret_enc:
            raise ApiError(409, "enrol_not_started", "Start the authenticator setup first.")
        step = mfa.check_totp(mfa.open_secret(u.totp_secret_enc, server_secret), code, u.totp_last_step, now)
        if step is None:
            _fail(s, u, policy, now, ip, "auth.mfa_failed")
            failure = locked(policy) if _locked(u, now) else WRONG_CODE
        else:
            u.totp_last_step, u.mfa_enrolled = step, True
            codes = _replace_backup_codes(s, u, now)
            new = _promote(s, a, u, policy, now, ip)
            record(s, "auth.mfa_enrolled", _actor(u), client_ip=ip, details={"backup_codes": len(codes)})
            s.flush()
            s.expunge(u)
            return new, u, codes
    raise failure


def _replace_backup_codes(s: Session, u: User, now: datetime) -> list[str]:
    s.execute(update(BackupCode).where(BackupCode.user_id == u.id, BackupCode.used_at.is_(None))
              .values(used_at=now))  # older codes stop working
    codes = mfa.new_backup_codes()
    for c in codes:
        s.add(BackupCode(user_id=u.id, code_hash=mfa.hash_backup_code(c), created_at=now))
    return codes


def new_backup_codes(sf: sessionmaker[Session], username: str, *, by: Actor, now: datetime) -> list[str]:
    """Admin: ten new backup codes for a user (the old ones stop working). Shown once."""
    with sf() as s, s.begin():
        u = s.scalar(select(User).where(User.username == username))
        if u is None:
            raise ValueError(f"no user {username}")
        codes = _replace_backup_codes(s, u, now)
        record(s, "auth.backup_codes_replaced", by, details={"user": username, "codes": len(codes)})
        return codes


def resolve(sf: sessionmaker[Session], token: str, *, policy: Policy, now: datetime) -> User | None:
    """The signed-in user of a full session, or None. Idle and absolute limits both apply."""
    with sf() as s, s.begin():
        a = s.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash(token)))
        if a is None or a.revoked_at is not None or a.stage != STAGE_FULL:
            return None
        u = s.get(User, a.user_id)
        idle = now - a.last_seen_at > timedelta(minutes=policy.idle_minutes)
        if a.expires_at <= now or idle or u is None or u.disabled:
            a.revoked_at = now
            record(s, "auth.session_expired", _actor(u), details={"reason": "idle" if idle else "ended"})
            return None
        if (now - a.last_seen_at).total_seconds() >= TOUCH_SECONDS:
            a.last_seen_at = now
        s.flush()
        s.expunge(u)
        return u


def logout(sf: sessionmaker[Session], token: str | None, *, now: datetime, ip: str | None, everywhere: bool = False) -> int:
    """End this session (or every session of its user); returns how many were ended."""
    if not token:
        return 0
    with sf() as s, s.begin():
        a = s.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash(token)))
        if a is None:
            return 0
        u = s.get(User, a.user_id)
        q = update(AuthSession).where(AuthSession.revoked_at.is_(None))
        q = q.where(AuthSession.user_id == a.user_id) if everywhere else q.where(AuthSession.id == a.id)
        n = s.execute(q.values(revoked_at=now)).rowcount or 0
        record(s, "auth.logout_all" if everywhere else "auth.logout", _actor(u), client_ip=ip, details={"sessions": n})
        return n


def me(u: User) -> dict[str, Any]:
    return {"user_id": u.username, "display_name": u.display_name, "role": u.role}


def create_user(sf: sessionmaker[Session], username: str, display_name: str, role: str, password: str, *,
                by: Actor, now: datetime) -> uuid.UUID:
    """A new account (admin or seed tool). The second factor is set up at first sign-in."""
    from ..cases.models import ROLES

    if not USER_RE.match(username):
        raise ValueError("user name: 3 to 64 letters, digits, dot, dash or underscore")
    if role not in ROLES:
        raise ValueError(f"role must be one of {', '.join(ROLES)}")
    bad = passwords.problems(password, username)
    if bad:
        raise ValueError(" ".join(bad))
    with sf() as s, s.begin():
        if s.scalar(select(User.id).where(User.username == username)) is not None:
            raise ValueError(f"user {username} exists")
        u = User(username=username, display_name=display_name[:100], role=role,
                 password_hash=passwords.hash_password(password), created_at=now, password_changed_at=now)
        s.add(u)
        s.flush()
        record(s, "auth.user_created", by, details={"user": username, "role": role})
        return u.id


def unlock(sf: sessionmaker[Session], username: str, *, by: Actor, now: datetime) -> bool:
    """Clear a lock before it runs out (admin tool). False when there is no such user."""
    with sf() as s, s.begin():
        u = s.scalar(select(User).where(User.username == username))
        if u is None:
            return False
        was = u.locked_until is not None and u.locked_until > now
        u.locked_until, u.failed_attempts = None, 0
        record(s, "auth.unlocked", by, details={"user": username, "was_locked": was})
        return True


def change_password(sf: sessionmaker[Session], token: str, current: str, new: str, *, policy: Policy, now: datetime,
                    ip: str | None) -> int:
    """A signed-in user sets a new password (ASVS V6.2.2, V6.2.3). The current password must be
    right; a wrong one counts toward the lock. Every other session of the user ends (V7.4.3).
    Returns how many other sessions were ended."""
    failure: ApiError
    with sf() as s, s.begin():
        a = s.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash(token)))
        if a is None or a.revoked_at is not None or a.stage != STAGE_FULL:
            raise SESSION_GONE
        u = s.get(User, a.user_id)
        if u is None or u.disabled:
            raise SESSION_GONE
        if not passwords.verify(u.password_hash, current):
            _fail(s, u, policy, now, ip, "auth.password_change_failed")
            if _locked(u, now):
                s.execute(update(AuthSession).where(AuthSession.user_id == u.id, AuthSession.revoked_at.is_(None))
                          .values(revoked_at=now))
                failure = locked(policy)
            else:
                failure = ApiError(401, "password_wrong", "Your current password is wrong.")
        else:
            bad = passwords.problems(new, u.username)
            if new == current:
                bad.append("Choose a password different from the current one.")
            if bad:
                raise ApiError(422, "password_rejected", " ".join(bad))
            u.password_hash, u.password_changed_at, u.failed_attempts = passwords.hash_password(new), now, 0
            n = s.execute(update(AuthSession).where(AuthSession.user_id == u.id, AuthSession.revoked_at.is_(None),
                                                    AuthSession.id != a.id).values(revoked_at=now)).rowcount or 0
            record(s, "auth.password_changed", _actor(u), client_ip=ip, details={"other_sessions_ended": n})
            return n
    raise failure


def reset_in_session(s: Session, username: str, *, by: Actor, now: datetime,
                     extra: dict[str, Any] | None = None) -> str:
    """Lost password or lost phone: a random temporary password, the second factor and backup codes
    cleared (set up again at the next sign-in), every session ended. Returns the temporary password,
    to hand to the user in person. Since Phase 17 this runs only through an approved two-person
    request (app/access/approvals.py, action account.reset)."""
    temp = secrets.token_urlsafe(12)
    u = s.scalar(select(User).where(User.username == username))
    if u is None:
        raise ValueError(f"no user {username}")
    u.password_hash, u.password_changed_at = passwords.hash_password(temp), now
    u.totp_secret_enc, u.totp_last_step, u.mfa_enrolled = None, None, False
    u.failed_attempts, u.locked_until = 0, None
    s.execute(update(BackupCode).where(BackupCode.user_id == u.id, BackupCode.used_at.is_(None)).values(used_at=now))
    n = s.execute(update(AuthSession).where(AuthSession.user_id == u.id, AuthSession.revoked_at.is_(None))
                  .values(revoked_at=now)).rowcount or 0
    record(s, "auth.user_reset", by, details={"user": username, "sessions_ended": n, **(extra or {})})
    return temp


def admin_reset(sf: sessionmaker[Session], username: str, *, by: Actor, now: datetime) -> str:
    """`reset_in_session` in its own transaction (tests and the approval executor's building block)."""
    with sf() as s, s.begin():
        return reset_in_session(s, username, by=by, now=now)


def set_disabled(sf: sessionmaker[Session], username: str, disabled: bool, *, by: Actor, now: datetime) -> int:
    """Disable (or enable) an account. Disabling ends every session at once. Returns sessions ended."""
    with sf() as s, s.begin():
        u = s.scalar(select(User).where(User.username == username))
        if u is None:
            raise ValueError(f"no user {username}")
        u.disabled = disabled
        n = 0
        if disabled:
            n = s.execute(update(AuthSession).where(AuthSession.user_id == u.id, AuthSession.revoked_at.is_(None))
                          .values(revoked_at=now)).rowcount or 0
        record(s, "auth.user_disabled" if disabled else "auth.user_enabled", by,
               details={"user": username, "sessions_ended": n})
        return n


def end_sessions(sf: sessionmaker[Session], username: str | None, *, by: Actor, now: datetime) -> int:
    """Admin: end every open session of one user, or of all users when `username` is None (V7.4.5)."""
    with sf() as s, s.begin():
        q = update(AuthSession).where(AuthSession.revoked_at.is_(None))
        if username is not None:
            uid = s.scalar(select(User.id).where(User.username == username))
            if uid is None:
                raise ValueError(f"no user {username}")
            q = q.where(AuthSession.user_id == uid)
        n = s.execute(q.values(revoked_at=now)).rowcount or 0
        record(s, "auth.sessions_ended", by, details={"user": username or "all", "sessions_ended": n})
        return n
