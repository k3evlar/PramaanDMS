"""The two-person rule (Phase 17, SECURITY_FORENSICS.md C1, D13, D141).

Flow: `request` (one person, with a reason) -> `approve` or `reject` (a second, different person
allowed to approve this action) -> `execute` (the person who asked, once, before it expires).
`cancel` lets the person who asked withdraw it. Every step is a custody event.

Split knowledge for resets (D143, review finding 2): an `account.reset` makes a temporary password
from two halves. The approver sees one half when approving; the person who asked sees the other
when carrying it out. Neither can sign in as the user alone; both hand their half to the user in
person. The user must change the password at the first sign-in, and it stops working after a day.

Rules, from the owner's choice (D141):
- Account actions (grant the SUPERVISOR or ADMIN role, reset a password and second factor) and
  key rotation: an Admin asks; a different Supervisor or Admin approves.
- Case actions (release a legal hold, archive, bulk export): a member of the case asks; a
  Supervisor of the same case approves.
- Nobody approves their own request, and nobody approves a request about their own account. The
  person an account request is about cannot ask for it either.

Actions whose code arrives in a later phase are listed with that phase and are refused until then:
the action itself does not exist yet, so there is no single-person path to it either. Each of those
phases calls `execute` through this module, so the rule stays in one place.
"""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ..auth import mfa
from ..auth import service as auth_service
from ..auth.models import User
from ..cases.models import CaseMember
from ..cases.service import require_member
from ..custody.events import record
from ..errors import AccessDenied, ApiError
from ..validation import InvalidText, clean_text
from .identity import Actor
from .models import APPROVED, CANCELLED, DONE, PENDING, REJECTED, ApprovalRequest

ACCOUNT, CASE, SYSTEM = "account", "case", "system"
@dataclass(frozen=True)
class Context:
    """What an action may need from the server: the sign-in secret (resets) and the key service
    (key rotation). Passed by the API; tests pass their own."""
    server_secret: str = ""
    key_service: Any = None


Executor = Callable[[Session, ApprovalRequest, Actor, datetime, Context], dict[str, Any]]
RESET_HALF = b"reset-half"  # purpose bound to the sealed approver half


@dataclass(frozen=True)
class Rule:
    action: str
    scope: str
    request_roles: frozenset[str]
    approve_roles: frozenset[str]
    title: str
    available_in: str  # the phase whose code carries the action out
    executor: Executor | None = None


# -- executors -------------------------------------------------------------------------------

def _grant_role(s: Session, req: ApprovalRequest, actor: Actor, now: datetime, ctx: Context) -> dict[str, Any]:
    u = s.scalar(select(User).where(User.username == req.target))
    if u is None:
        raise ApiError(404, "user_not_found", "No such user.")
    old, u.role = u.role, req.params["role"]
    record(s, "auth.role_changed", actor, details={"user": u.username, "from": old, "to": u.role,
                                                   "approval": str(req.id), "approved_by": req.decided_by})
    return {"user_id": u.username, "role": u.role, "previous_role": old}


def _reset_account(s: Session, req: ApprovalRequest, actor: Actor, now: datetime, ctx: Context) -> dict[str, Any]:
    server_secret = ctx.server_secret
    if not req.sealed_secret or not server_secret:
        raise ApiError(409, "handover_missing", "The approver's half of the password is missing. Ask again.")
    approver_half = mfa.open_secret(req.sealed_secret, server_secret, RESET_HALF)
    own_half = secrets.token_urlsafe(9)  # 12 characters, about 72 bits
    auth_service.reset_in_session(s, req.target, by=actor, now=now, temp=f"{own_half}-{approver_half}",
                                  extra={"approval": str(req.id), "approved_by": req.decided_by, "split": True})
    # The approver's half is not kept once used (a direct UPDATE: execute reloads the row afterwards).
    s.execute(update(ApprovalRequest).where(ApprovalRequest.id == req.id).values(sealed_secret=None))
    # Shown once, to the person who carried it out; never stored or logged.
    return {"user_id": req.target, "your_half": own_half,
            "next_step": f"The temporary password is your half, a dash, then the half {req.decided_by} saw when "
                         "approving. Each of you gives your half to the user in person. The user must change the "
                         f"password at the first sign-in; it stops working after {auth_service.TEMP_PASSWORD_HOURS} hours."}


def _rotate_key(s: Session, req: ApprovalRequest, actor: Actor, now: datetime, ctx: Context) -> dict[str, Any]:
    from ..crypto.rotate import rotate_kek, rotate_signing_key

    if ctx.key_service is None:
        raise ApiError(409, "no_key_service", "There is no key service in this server, so there is no key to rotate.")
    if req.target in ("pramaan-seal", "pramaan-ledger"):  # signing keys: intake seals (19), the log (20)
        result = rotate_signing_key(s, ctx.key_service, req.target, actor=actor.user_id)
        record(s, "key.rotated", actor, details={"approval": str(req.id), "approved_by": req.decided_by,
                                                 "key": result["key"], "new_version": result["new_version"]})
        return result
    result = rotate_kek(s, ctx.key_service, actor=actor.user_id)
    record(s, "key.rotated", actor, details={"approval": str(req.id), "approved_by": req.decided_by,
                                             "key": result["key"], "new_version": result["new_version"],
                                             "data_keys_rewrapped": result["data_keys_rewrapped"]})
    return result


def _release_hold(s: Session, req: ApprovalRequest, actor: Actor, now: datetime, ctx: Context) -> dict[str, Any]:
    from ..custody import holds

    return holds.release(s, req, actor, now)


def _archive_document(s: Session, req: ApprovalRequest, actor: Actor, now: datetime, ctx: Context) -> dict[str, Any]:
    from ..custody import holds

    return holds.archive(s, req, actor, now)


ADMIN_ONLY = frozenset({"ADMIN"})
SUPERVISOR_OR_ADMIN = frozenset({"SUPERVISOR", "ADMIN"})
CASE_REQUESTERS = frozenset({"IO", "SUPERVISOR"})
CASE_APPROVERS = frozenset({"SUPERVISOR"})

RULES: dict[str, Rule] = {r.action: r for r in (
    Rule("role.grant", ACCOUNT, ADMIN_ONLY, SUPERVISOR_OR_ADMIN, "Grant the Supervisor or Admin role", "17", _grant_role),
    Rule("account.reset", ACCOUNT, ADMIN_ONLY, SUPERVISOR_OR_ADMIN,
         "Reset a password and second factor (lost password or phone)", "17", _reset_account),
    Rule("key.rotate", SYSTEM, ADMIN_ONLY, SUPERVISOR_OR_ADMIN,
         "Rotate a key: the key-encryption key (re-wraps every data key) or the seal signing key", "18", _rotate_key),
    Rule("legal_hold.release", CASE, CASE_REQUESTERS, CASE_APPROVERS, "Release a legal hold", "21", _release_hold),
    Rule("document.archive", CASE, CASE_REQUESTERS, CASE_APPROVERS, "Archive a document", "21", _archive_document),
    Rule("export.bulk", CASE, CASE_REQUESTERS, CASE_APPROVERS, "Bulk export of a case",
         "not yet planned in BUILD_PLAN.md"),
)}
PRIVILEGED_ROLES = frozenset({"SUPERVISOR", "ADMIN"})


def _status(req: ApprovalRequest, now: datetime) -> str:
    if req.status in (PENDING, APPROVED) and req.expires_at <= now:
        return "expired"
    return req.status


def request_out(req: ApprovalRequest, now: datetime) -> dict[str, Any]:
    rule = RULES.get(req.action)
    return {"id": str(req.id), "action": req.action, "title": rule.title if rule else req.action,
            "target": req.target, "case_id": str(req.case_id) if req.case_id else None, "params": req.params,
            "reason": req.reason, "status": _status(req, now), "requested_by": req.requested_by,
            "requested_role": req.requested_role, "decided_by": req.decided_by, "decided_role": req.decided_role,
            "decision_note": req.decision_note, "created_at": req.created_at, "expires_at": req.expires_at,
            "decided_at": req.decided_at, "executed_at": req.executed_at}


def _rule(action: str) -> Rule:
    rule = RULES.get(action)
    if rule is None:
        raise ApiError(422, "unknown_action", "Unknown action. Use one of: " + ", ".join(sorted(RULES)) + ".")
    return rule


def _text(value: str, field: str, required: bool = True) -> str:
    try:
        return clean_text(value, field=field, max_len=500, required=required)
    except InvalidText as e:
        raise ApiError(422, "invalid_request", str(e)) from None


def _uuid(value: str, field: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise ApiError(422, "invalid_request", f"{field} must be an id.") from None


def _check_target(s: Session, rule: Rule, actor: Actor, target: str, params: dict[str, Any],
                  case_id: uuid.UUID | None) -> tuple[str, dict[str, Any], uuid.UUID | None]:
    if rule.scope == ACCOUNT:
        if target == actor.user_id:
            raise AccessDenied("not_on_yourself", "You cannot ask for this on your own account.", actor)
        u = s.scalar(select(User).where(User.username == target))
        if u is None:
            raise ApiError(404, "user_not_found", "No such user.")
        if rule.action == "role.grant":
            role = str(params.get("role", "")).upper()
            if role not in PRIVILEGED_ROLES:
                raise ApiError(422, "invalid_request", "params.role must be SUPERVISOR or ADMIN (others need no approval).")
            if u.role == role:
                raise ApiError(409, "already_has_role", f"That account already has the role {role}.")
            return target, {"role": role}, None
        return target, {}, None
    if rule.scope == CASE:
        if case_id is None:
            raise ApiError(422, "invalid_request", "case_id is needed for this action.")
        require_member(s, actor, case_id, rule.request_roles)
        from ..custody import holds  # Phase 21

        if rule.action == "legal_hold.release":
            holds.check_release_target(s, case_id, target)
        elif rule.action == "document.archive":
            holds.check_archive_target(s, case_id, target)
        return target, {}, case_id
    if rule.action == "key.rotate" and target not in ("pramaan-kek", "pramaan-seal", "pramaan-ledger"):
        raise ApiError(422, "invalid_request", "target must be pramaan-kek (the key-encryption key), "
                                               "pramaan-seal (the key that signs intake seals) or "
                                               "pramaan-ledger (the key that signs the transparency log).")
    return target, {}, None


def request(sf: sessionmaker[Session], actor: Actor, action: str, target: str, reason: str, *,
            params: dict[str, Any] | None, case_id: uuid.UUID | None, hours: int, now: datetime,
            ip: str | None) -> dict[str, Any]:
    rule = _rule(action)
    if actor.role not in rule.request_roles:
        raise AccessDenied("role_not_allowed", "Your role cannot ask for this action.", actor, case_id)
    if rule.executor is None:
        raise ApiError(409, "not_available_yet", f"{rule.title}: this action is built in Phase {rule.available_in}."
                       if rule.available_in.isdigit() else f"{rule.title}: this action is {rule.available_in}.")
    reason = _text(reason, "reason")
    if len(reason) < 10:
        raise ApiError(422, "invalid_request", "Give a reason of at least 10 characters.")
    with sf() as s, s.begin():
        target, clean, case_id = _check_target(s, rule, actor, target.strip()[:64], params or {}, case_id)
        open_one = s.scalar(select(ApprovalRequest).where(
            ApprovalRequest.action == action, ApprovalRequest.target == target,
            ApprovalRequest.status.in_((PENDING, APPROVED)), ApprovalRequest.expires_at > now))
        if open_one is not None:
            raise ApiError(409, "already_requested", "An open request for this already exists.")
        req = ApprovalRequest(action=action, target=target, case_id=case_id, params=clean, reason=reason,
                              requested_by=actor.user_id, requested_role=actor.role, created_at=now,
                              expires_at=now + timedelta(hours=hours))
        s.add(req)
        s.flush()
        record(s, "approval.requested", actor, case_id=case_id, document_id=_doc_of(s, action, target),
               client_ip=ip, reason=reason,
               details={"approval": str(req.id), "action": action, "target": target, **clean})
        return request_out(req, now)


def _doc_of(s: Session, action: str, target: str) -> uuid.UUID | None:
    """The document a case request is about, so its steps show in that document's custody timeline."""
    try:
        if action == "document.archive":
            return uuid.UUID(target)
        if action == "legal_hold.release":
            from ..custody.holds_models import LegalHold

            hold = s.get(LegalHold, uuid.UUID(target))
            return hold.document_id if hold else None
    except ValueError:
        return None
    return None


def _load(s: Session, request_id: uuid.UUID) -> ApprovalRequest:
    req = s.get(ApprovalRequest, request_id)
    if req is None:
        raise ApiError(404, "approval_not_found", "No such request.")
    return req


def _may_decide(s: Session, req: ApprovalRequest, actor: Actor) -> None:
    rule = _rule(req.action)
    if actor.user_id == req.requested_by:
        raise AccessDenied("own_request", "You cannot approve or reject your own request.", actor, req.case_id)
    if rule.scope == ACCOUNT and actor.user_id == req.target:
        raise AccessDenied("about_yourself", "You cannot decide a request about your own account.", actor)
    if rule.scope == CASE and req.case_id is not None:
        require_member(s, actor, req.case_id, rule.approve_roles)
    elif actor.role not in rule.approve_roles:
        raise AccessDenied("role_not_allowed", "Your role cannot approve this action.", actor, req.case_id)


def decide(sf: sessionmaker[Session], actor: Actor, request_id: uuid.UUID, approve: bool, note: str, *,
           now: datetime, ip: str | None, server_secret: str = "") -> dict[str, Any]:
    note = _text(note, "note", required=False)
    with sf() as s, s.begin():
        req = _load(s, request_id)
        _may_decide(s, req, actor)
        if _status(req, now) != PENDING:
            raise ApiError(409, "not_pending", f"This request is {_status(req, now)}; it cannot be decided now.")
        approver_half = None
        values: dict[str, Any] = {"status": APPROVED if approve else REJECTED, "decided_by": actor.user_id,
                                  "decided_role": actor.role, "decision_note": note or None, "decided_at": now}
        if approve and req.action == "account.reset":
            if not server_secret:
                raise ApiError(503, "sign_in_unconfigured", "Resets need the sign-in secret: check that openbao-init ran (docs/KEY_MANAGEMENT.md).")
            approver_half = secrets.token_urlsafe(9)
            values["sealed_secret"] = mfa.seal_secret(approver_half, server_secret, RESET_HALF)
        # Only one decision: the update applies only while the row is still pending (ASVS V2.3.4).
        done = s.execute(update(ApprovalRequest).where(ApprovalRequest.id == req.id, ApprovalRequest.status == PENDING)
                         .values(**values)).rowcount
        if done != 1:
            raise ApiError(409, "not_pending", "This request was decided at the same time by someone else.")
        s.refresh(req)
        record(s, "approval.approved" if approve else "approval.rejected", actor, case_id=req.case_id,
               document_id=_doc_of(s, req.action, req.target), client_ip=ip,
               reason=note or None, details={"approval": str(req.id), "action": req.action, "target": req.target,
                                             "requested_by": req.requested_by})
        out = request_out(req, now)
        if approver_half is not None:
            # Shown once, to the approver only; the stored copy is sealed and cleared when used.
            out["your_half"] = approver_half
            out["next_step"] = ("Give this half to the user in person. The person who asked gets the other half "
                                "when carrying out the reset.")
        return out


def cancel(sf: sessionmaker[Session], actor: Actor, request_id: uuid.UUID, *, now: datetime,
           ip: str | None) -> dict[str, Any]:
    with sf() as s, s.begin():
        req = _load(s, request_id)
        if actor.user_id != req.requested_by:
            raise AccessDenied("not_your_request", "Only the person who asked can cancel a request.", actor, req.case_id)
        if req.status not in (PENDING, APPROVED):
            raise ApiError(409, "not_open", f"This request is {req.status}.")
        # Conditional, like decide and execute, so a cancel cannot overwrite a request that was just
        # carried out (review finding 5).
        if s.execute(update(ApprovalRequest).where(ApprovalRequest.id == req.id,
                                                   ApprovalRequest.status.in_((PENDING, APPROVED)))
                     .values(status=CANCELLED, sealed_secret=None)).rowcount != 1:
            raise ApiError(409, "not_open", "This request changed at the same time; reload it.")
        s.refresh(req)
        record(s, "approval.cancelled", actor, case_id=req.case_id, document_id=_doc_of(s, req.action, req.target),
               client_ip=ip,
               details={"approval": str(req.id), "action": req.action, "target": req.target})
        return request_out(req, now)


def execute(sf: sessionmaker[Session], actor: Actor, request_id: uuid.UUID, *, now: datetime,
            ip: str | None, server_secret: str = "", key_service: Any = None) -> dict[str, Any]:
    """Carry out an approved request: the person who asked, once, before it expires."""
    with sf() as s, s.begin():
        req = _load(s, request_id)
        rule = _rule(req.action)
        if actor.user_id != req.requested_by or actor.role != req.requested_role:
            raise AccessDenied("not_your_request", "Only the person who asked can carry out the request.",
                               actor, req.case_id)
        status = _status(req, now)
        if status != APPROVED:
            raise ApiError(409, "not_approved", f"This request is {status}; it can be carried out only once approved.")
        if rule.executor is None:
            raise ApiError(409, "not_available_yet", f"This action is built in Phase {rule.available_in}.")
        # Single use: the request moves to done in the same transaction as the action (ASVS V2.3.4).
        used = s.execute(update(ApprovalRequest).where(ApprovalRequest.id == req.id, ApprovalRequest.status == APPROVED)
                         .values(status=DONE, executed_at=now)).rowcount
        if used != 1:
            raise ApiError(409, "not_approved", "This request was already carried out.")
        result = rule.executor(s, req, actor, now, Context(server_secret, key_service))
        s.refresh(req)
        record(s, "approval.executed", actor, case_id=req.case_id, document_id=_doc_of(s, req.action, req.target),
               client_ip=ip,
               details={"approval": str(req.id), "action": req.action, "target": req.target,
                        "approved_by": req.decided_by})
        return {"request": request_out(req, now), "result": result}


def _member_cases(s: Session, actor: Actor) -> set[uuid.UUID]:
    return {cid for (cid,) in s.execute(select(CaseMember.case_id).where(
        CaseMember.user_id == actor.user_id, CaseMember.role == actor.role))}


def _view(req: ApprovalRequest, actor: Actor, member_cases: set[uuid.UUID], now: datetime) -> dict[str, Any] | None:
    """The request as this person may see it, or None when it is neither theirs nor theirs to decide."""
    rule = RULES.get(req.action)
    mine = req.requested_by == actor.user_id
    may_decide = (rule is not None and not mine and actor.role in rule.approve_roles
                  and (rule.scope != CASE or req.case_id in member_cases)
                  and not (rule.scope == ACCOUNT and req.target == actor.user_id))
    if not (mine or may_decide):
        return None
    return {**request_out(req, now), "you_asked": mine, "you_may_decide": may_decide}


def list_for(sf: sessionmaker[Session], actor: Actor, *, now: datetime, status: str | None) -> list[dict[str, Any]]:
    """Requests this person asked for, and requests they may decide (newest 500)."""
    with sf() as s:
        cases = _member_cases(s, actor)
        out = []
        for req in s.scalars(select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc()).limit(500)):
            item = _view(req, actor, cases, now)
            if item is not None and (status is None or item["status"] == status):
                out.append(item)
        return out


def get_for(sf: sessionmaker[Session], actor: Actor, request_id: uuid.UUID, *, now: datetime) -> dict[str, Any]:
    """One request by id, however old (review finding 6)."""
    with sf() as s:
        item = _view(_load(s, request_id), actor, _member_cases(s, actor), now)
    if item is None:
        raise AccessDenied("not_your_request", "You did not ask for this request and cannot decide it.", actor)
    return item
