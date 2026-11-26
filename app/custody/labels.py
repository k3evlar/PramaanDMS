"""Plain-English label for every custody event type (Phase 21).

`tests/app/test_custody_phase21.py` fails if a type in EVENT_TYPES has no label here, so the
timeline can describe every action the system records.
"""

from __future__ import annotations

LABELS: dict[str, str] = {
    "case.created": "Case created",
    "case.member_added": "Member added to the case",
    "document.uploaded": "Document uploaded",
    "document.version_added": "New version added",
    "document.viewed": "Document opened",
    "document.listed": "Documents of the case listed",
    "upload.rejected": "Upload refused",
    "upload.quarantined": "File refused by the virus scan and kept apart",
    "auth.session_ended": "One session ended by its owner",
    "storage.orphaned": "Stored file without a database record (flagged)",
    "ocr.requested": "Text reading (OCR) requested",
    "document.page_viewed": "Page image viewed",
    "verify.requested": "Copy sent for checking",
    "verify.rejected": "Check of a copy refused",
    "verify.rerun_requested": "Check run again",
    "verdict.viewed": "Check result viewed",
    "verdict.values_viewed": "Values of a checked copy viewed",
    "candidate.page_viewed": "Page of a checked copy viewed",
    "auth.password_ok": "Password accepted",
    "auth.login_failed": "Sign-in failed",
    "auth.login_blocked": "Sign-in blocked",
    "auth.locked": "Account locked",
    "auth.mfa_failed": "Second-factor code refused",
    "auth.mfa_enrolled": "Second factor set up",
    "auth.backup_code_used": "Backup code used",
    "auth.login_succeeded": "Signed in",
    "auth.session_expired": "Session expired",
    "auth.logout": "Signed out",
    "auth.logout_all": "Signed out on all devices",
    "auth.user_created": "Account created",
    "auth.unlocked": "Account unlocked",
    "auth.password_changed": "Password changed",
    "auth.password_change_failed": "Password change refused",
    "auth.user_reset": "Account reset",
    "auth.user_disabled": "Account disabled",
    "auth.user_enabled": "Account enabled",
    "auth.sessions_ended": "Sessions ended by an Admin",
    "auth.backup_codes_replaced": "Backup codes replaced",
    "access.denied": "Access refused",
    "custody.searched": "Custody log searched",
    "admin.users_listed": "Accounts listed",
    "auth.role_changed": "Account role changed",
    "approval.requested": "Second-person approval requested",
    "approval.approved": "Request approved by a second person",
    "approval.rejected": "Request rejected",
    "approval.cancelled": "Request withdrawn",
    "approval.executed": "Approved request carried out",
    "key.rotated": "Key rotated",
    "seal.created": "Intake record signed (seal)",
    "seal.timestamped": "Seal time-stamped",
    "seal.viewed": "Seal viewed",
    "ledger.viewed": "Transparency log read",
    "ledger.checked": "Transparency log checked",
    "legal_hold.placed": "Legal hold placed",
    "legal_hold.released": "Legal hold released (two people)",
    "document.archived": "Document archived (two people)",
    "document.custody_viewed": "Custody timeline viewed",
}


def label_for(event_type: str) -> str:
    return LABELS.get(event_type, event_type)
