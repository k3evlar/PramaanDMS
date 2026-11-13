"""Who is calling, and what their role allows.

Since Phase 16 a caller is the user of a signed-in session: a password and a second factor
(app/auth). The session cookie is checked first. The development identity from the headers
`X-Pramaan-User` and `X-Pramaan-Role` (D82) is kept for automated tests only (D136): it works only
with PRAMAAN_DEV_IDENTITY=true, which the settings refuse outside the dev and test environments,
and the stack sets it to false. Headers are not authentication: anyone who can reach the API
could claim any user.

Rules here follow docs/SCOPE.md section 2 and REQUIREMENTS.md FR-01, FR-02:
- deny by default; a user sees a case only as a member of it
- only Investigating Officers and Supervisors upload (Court Clerks verify only)
- the role a user acts with in a case is the role they were added with
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from fastapi import Request

from ..cases.models import ROLES
from ..errors import ApiError

USER_RE = re.compile(r"^[A-Za-z0-9._-]{3,64}$")  # REQUIREMENTS.md 4.1, username rule

CREATE_CASE_ROLES = frozenset({"IO"})
UPLOAD_ROLES = frozenset({"IO", "SUPERVISOR"})
READ_ROLES = frozenset({"IO", "SUPERVISOR", "CLERK"})  # Auditor and Admin see no document data
AUDIT_ROLES = frozenset({"AUDITOR"})  # read the custody log, never content (Phase 17)
ADMIN_ROLES = frozenset({"ADMIN"})  # manage accounts; no evidence content (D13)
ADD_MEMBER_ROLES = frozenset({"IO", "SUPERVISOR"})
ADDABLE_ROLES = frozenset({"IO", "SUPERVISOR", "CLERK", "AUDITOR"})


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: str


def current_actor(request: Request) -> Actor:
    from ..auth.api import session_user  # here, because app.auth imports this module

    signed_in = session_user(request)
    if signed_in is not None:
        return Actor(user_id=signed_in["user_id"], role=signed_in["role"])
    if not request.app.state.settings.dev_identity:
        raise ApiError(401, "unauthenticated", "Sign in first.")
    user = request.headers.get("x-pramaan-user", "")
    role = request.headers.get("x-pramaan-role", "").upper()
    if not USER_RE.match(user) or role not in ROLES:
        raise ApiError(401, "unauthenticated", "Sign in first.")
    return Actor(user_id=user, role=role)
