"""The access matrix (Phase 17, ASVS V8.1.1): one row per API route, one column per role.

This list is the single source for `docs/ACCESS_MATRIX.md` (tools/access_matrix.py) and for
`tests/app/test_access_matrix.py`, which sends every route as every role and checks each cell. A
route that is not listed here fails the route test, so no new route can skip the access check.

Kinds of row:
- public: no sign-in (health checks and the public keys that check seals).
- sign-in: the sign-in steps; each step checks its own session stage (app/auth).
- role: any signed-in user whose account role is in `roles`.
- case: a member of the case acting with their case role, which must be in `roles`. A user who
  is not a member of that case is refused, whatever their role (IDOR row of the test). An Admin
  is never a case member (D13, D140).
- approval: the two-person rules in app/access/approvals.py; `roles` are the roles that may act
  in the test's set-up (an account request asked by another Admin).
"""

from __future__ import annotations

from dataclasses import dataclass

ROLES_ORDER = ("IO", "SUPERVISOR", "CLERK", "AUDITOR", "ADMIN")
ALL = frozenset(ROLES_ORDER)
READ = frozenset({"IO", "SUPERVISOR", "CLERK"})
UPLOAD = frozenset({"IO", "SUPERVISOR"})
MEMBERS = frozenset({"IO", "SUPERVISOR", "CLERK", "AUDITOR"})
NONE: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Row:
    method: str
    path: str
    kind: str  # public, sign-in, role, case, approval
    roles: frozenset[str]
    what: str
    rule: str = ""


ROWS: tuple[Row, ...] = (
    # health
    Row("GET", "/health/live", "public", ALL, "Liveness check", "No data"),
    Row("GET", "/health", "public", ALL, "Dependency health", "Names and status of services only"),
    # sign-in (Phase 16)
    Row("POST", "/auth/login", "sign-in", ALL, "Password step"),
    Row("POST", "/auth/mfa", "sign-in", ALL, "Code step", "Needs the password step's session"),
    Row("POST", "/auth/enrol/start", "sign-in", ALL, "Set up the authenticator app", "First sign-in only"),
    Row("POST", "/auth/enrol/confirm", "sign-in", ALL, "Confirm the app, get backup codes", "First sign-in only"),
    Row("POST", "/auth/logout", "sign-in", ALL, "Sign out"),
    Row("POST", "/auth/logout-all", "sign-in", ALL, "Sign out on all devices", "Own sessions only"),
    Row("POST", "/auth/password", "sign-in", ALL, "Change own password", "Needs the current password"),
    Row("GET", "/auth/me", "sign-in", ALL, "Own account"),
    Row("GET", "/auth/sessions", "sign-in", ALL, "List own active sessions", "Own sessions only"),
    Row("POST", "/auth/sessions/{session_id}/end", "sign-in", ALL, "End one other session", "Own sessions only; asks for the password again"),
    Row("POST", "/auth/backup-codes", "sign-in", ALL, "Renew own backup codes", "Needs a code from the app"),
    # cases
    Row("POST", "/cases", "role", frozenset({"IO"}), "Create a case", "The creator becomes its first member"),
    Row("GET", "/cases", "role", ALL, "List cases", "Only cases the user is a member of; empty for an Admin"),
    Row("GET", "/cases/{case_id}/members", "case", MEMBERS, "List members of a case", "No document data"),
    Row("POST", "/cases/{case_id}/members", "case", UPLOAD, "Add a member",
        "An existing, enabled account, with its account role; never ADMIN"),
    # evidence
    Row("POST", "/cases/{case_id}/documents", "case", UPLOAD, "Upload a document"),
    Row("POST", "/documents/{document_id}/versions", "case", UPLOAD, "Add a version", "Needs a reason"),
    Row("GET", "/cases/{case_id}/documents", "case", READ, "List documents of a case"),
    Row("GET", "/documents/{document_id}", "case", READ, "Document detail"),
    Row("GET", "/documents/{document_id}/versions/{version_no}/pages/{page_no}", "case", READ, "Page image"),
    # OCR and fields
    Row("POST", "/documents/{document_id}/versions/{version_no}/ocr", "case", UPLOAD, "Start OCR"),
    Row("GET", "/documents/{document_id}/ocr-jobs", "case", READ, "List OCR jobs"),
    Row("GET", "/ocr-jobs/{job_id}", "case", READ, "OCR job status"),
    Row("GET", "/ocr-jobs/{job_id}/result", "case", READ, "OCR text", "Document content"),
    Row("GET", "/ocr-jobs/{job_id}/fields", "case", READ, "Extracted fields", "Document content"),
    # verify
    Row("POST", "/documents/{document_id}/versions/{version_no}/verify", "case", READ, "Check a copy"),
    Row("GET", "/documents/{document_id}/verifications", "case", READ, "List checks of a document"),
    Row("GET", "/verifications/{verification_id}", "case", READ, "Check result"),
    Row("POST", "/verifications/{verification_id}/rerun", "case", READ, "Run a check again"),
    Row("GET", "/verifications/{verification_id}/values", "case", READ, "Copy's values next to the original's",
        "Document content"),
    Row("GET", "/verifications/{verification_id}/pages/{page_no}", "case", READ, "Page image of a copy"),
    # seals (Phase 19)
    Row("GET", "/documents/{document_id}/versions/{version_no}/seal", "case", READ, "Seal and time-stamp of a version",
        "The signed intake record, hashes and IDs only; no document content"),
    Row("GET", "/seal/public-keys", "public", ALL, "Public keys that check seals, and the TSA certificate",
        "Public data only; anyone can check a seal offline with it"),
    # transparency log (Phase 20)
    Row("GET", "/ledger/public-keys", "public", ALL, "Public keys that check the transparency log",
        "Public data only; anyone can check a tree head with it"),
    Row("GET", "/ledger/tree-head", "role", frozenset({"AUDITOR"}), "Latest signed tree head",
        "Size, root hash, time, signature; no content"),
    Row("GET", "/ledger/tree-heads", "role", frozenset({"AUDITOR"}), "List signed tree heads"),
    Row("GET", "/ledger/entries", "role", frozenset({"AUDITOR"}), "Log entries (leaf data and hashes)",
        "The same fields as the custody log: IDs, hashes, metadata, never content"),
    Row("GET", "/ledger/proof/inclusion", "role", frozenset({"AUDITOR"}), "Inclusion proof of an entry"),
    Row("GET", "/ledger/proof/consistency", "role", frozenset({"AUDITOR"}), "Consistency proof between two tree heads"),
    Row("GET", "/ledger/alerts", "role", frozenset({"AUDITOR"}), "Problems the checker found",
        "Indices, event IDs and hashes only"),
    Row("POST", "/ledger/check", "role", frozenset({"AUDITOR"}), "Run the log checker now",
        "Read-only on the log; adds alerts and one custody event"),
    # chain of custody, legal hold (Phase 21)
    Row("GET", "/documents/{document_id}/custody", "role", READ | {"AUDITOR"}, "Custody timeline of a document",
        "Members with a read role of the document's case, and Auditors (any case). Event metadata only, never "
        "content. The read is a custody event. The route checks case membership itself"),
    Row("POST", "/documents/{document_id}/legal-hold", "case", UPLOAD, "Place a legal hold",
        "One person with a reason. Releasing needs /approvals (legal_hold.release); archive needs /approvals "
        "(document.archive) and is refused while a hold is active"),
    # QR-sealed copies and the public check page (Phase 23, D50, D51)
    Row("POST", "/documents/{document_id}/versions/{version_no}/qr-copy-requests", "case", frozenset({"IO"}),
        "Ask a Supervisor for a QR-sealed copy", "Needs a reason. The version must have a seal. A custody event"),
    Row("GET", "/documents/{document_id}/qr-copy-requests", "case", frozenset({"IO", "SUPERVISOR"}),
        "List requests for QR-sealed copies of a document", "Requester, reason, status. No document content"),
    Row("POST", "/qr-copy-requests/{qr_request_id}/issue", "case", frozenset({"SUPERVISOR"}),
        "Issue the requested QR-sealed copy", "Only a Supervisor of the case. The stored original must pass its hash "
        "and seal check first. A custody event"),
    Row("POST", "/qr-copy-requests/{qr_request_id}/decline", "case", frozenset({"SUPERVISOR"}),
        "Decline a request for a QR-sealed copy", "Only a Supervisor of the case. A custody event"),
    Row("POST", "/documents/{document_id}/versions/{version_no}/qr-copies", "case", frozenset({"SUPERVISOR"}),
        "Issue a QR-sealed copy", "Only a Supervisor of the case (D50). Built on the server from the sealed stored "
        "version. A custody event"),
    Row("GET", "/documents/{document_id}/qr-copies", "case", READ,
        "List QR-sealed copies and the public checks made of them", "Copy ID, who issued it, outcome of each public "
        "check. Never the photos"),
    Row("GET", "/qr-copies/{copy_id}/download", "case", READ, "Download the PDF of a QR-sealed copy",
        "Members with a read role of the case. Document content. A custody event"),
    Row("POST", "/public/checks", "public", ALL, "Public page: send a photo or PDF of a QR-sealed copy",
        "No sign-in. Own rate limit in nginx and in the app. File checks and virus scan as for uploads. The file is "
        "not stored as evidence and is deleted when the check ends"),
    Row("GET", "/public/checks/{token}", "public", ALL, "Public page: the result of a check",
        "No sign-in. The token is unguessable. One fixed message and the printed copy ID, nothing else"),
    # tamper window (Phase 24)
    Row("GET", "/documents/{document_id}/tamper-window", "role", READ | {"AUDITOR"},
        "Tamper window of a document or one QR-sealed copy",
        "Same readers as the custody timeline: members with a read role of the case, and Auditors. Check results, "
        "event metadata and user names, never content. The read is a custody event. The route checks case membership itself"),
    Row("GET", "/documents/{document_id}/tamper-window/proofs/{event_id}", "role", READ | {"AUDITOR"},
        "Transparency log proof of one event in a window",
        "Same readers. Leaf data and hashes of a custody event of the document or its case. The read is a custody event"),
    # backdating checks (Phase 25)
    Row("GET", "/documents/{document_id}/backdating", "case", READ, "Date checks (backdating flags) of a document version",
        "Members with a read role of the case. Advice flags with field names and dates, never a verdict. Never on the "
        "public page. The read is a custody event"),
    # signed reports and Section 63 drafts (Phase 26, D199 to D201)
    Row("POST", "/verifications/{verification_id}/report", "case", READ, "Make the signed forensic report of one check",
        "One per check (FR-36). Members with a read role of the case. The stored original must pass its hash and seal "
        "check first. Hourly limit per person (429). Document content in the PDF. A custody event"),
    Row("POST", "/documents/{document_id}/versions/{version_no}/section-63-draft", "case", UPLOAD,
        "Make the Section 63 draft of one version", "One per version (FR-37). IO and Supervisor members only. Only facts the "
        "system holds; every declaration and signature is blank. Same check and limit as the report. A custody event"),
    Row("GET", "/reports", "role", READ, "Reports of my cases",
        "Only cases the caller is a member of, and only the kinds their role may read. Metadata only"),
    Row("GET", "/documents/{document_id}/reports", "case", READ, "Reports of one document",
        "Section 63 drafts are listed for IO and Supervisor only. Metadata only"),
    Row("GET", "/reports/{report_id}", "case", READ, "A report's manifest and signature",
        "Metadata, SHA-256 of the PDF and the signature, for the offline tool. A Section 63 draft: IO and Supervisor only"),
    Row("GET", "/reports/{report_id}/download", "case", READ, "Download the PDF of a report",
        "Members with a read role of the case; a Section 63 draft: IO and Supervisor only. Document content. A custody event"),
    Row("GET", "/reports/{report_id}/verify", "case", READ, "The server's check of a report's PDF and signature",
        "Recomputes the PDF hash from storage and checks the signature. No content"),
    # dashboard reads (Phase 26, D204)
    Row("GET", "/documents", "role", READ, "Latest uploads in my cases", "Only cases the caller is a member of. Metadata only"),
    Row("GET", "/verifications", "role", READ, "Latest checks in my cases",
        "Only cases the caller is a member of. Verdict and title, never values"),
    Row("GET", "/qr-copy-requests", "role", frozenset({"IO", "SUPERVISOR"}), "QR-sealed copy requests still waiting",
        "Only cases the caller is a member of. Requester, reason, document title"),
    # custody log (Phase 17)
    Row("GET", "/custody/events", "role", frozenset({"AUDITOR"}), "Search the custody log",
        "IDs, hashes and metadata only, never content"),
    # account administration (Phase 17)
    Row("GET", "/admin/users", "role", frozenset({"ADMIN"}), "List accounts", "No password or second-factor data"),
    Row("GET", "/admin/health", "role", frozenset({"ADMIN"}), "Service health for the Admin screen",
        "The body of GET /health: names, status and timings of services only. nginx does not serve /health to browsers"),
    Row("POST", "/admin/users/{username}/disable", "role", frozenset({"ADMIN"}), "Disable an account",
        "Ends its sessions; not on own account"),
    Row("POST", "/admin/users/{username}/enable", "role", frozenset({"ADMIN"}), "Enable an account",
        "Not on own account"),
    Row("POST", "/admin/users/{username}/unlock", "role", frozenset({"ADMIN"}), "Unlock an account"),
    Row("POST", "/admin/users/{username}/role", "role", frozenset({"ADMIN"}), "Set the IO, CLERK or AUDITOR role",
        "SUPERVISOR and ADMIN need /approvals; not on own account"),
    # two-person approvals (Phase 17)
    Row("POST", "/approvals", "approval", frozenset({"ADMIN"}), "Ask for an account action",
        "Account actions: an Admin asks. Case actions (release a legal hold, archive; Phase 21): an IO or Supervisor of the case asks"),
    Row("GET", "/approvals", "role", ALL, "List requests", "Only own requests and requests the user may decide"),
    Row("GET", "/approvals/{request_id}", "approval", frozenset({"SUPERVISOR", "ADMIN"}), "One request",
        "The person who asked, or someone who may decide it"),
    Row("POST", "/approvals/{request_id}/approve", "approval", frozenset({"SUPERVISOR", "ADMIN"}), "Approve",
        "A different person; never the one who asked or the account it is about"),
    Row("POST", "/approvals/{request_id}/reject", "approval", frozenset({"SUPERVISOR", "ADMIN"}), "Reject",
        "Same as approve"),
    Row("POST", "/approvals/{request_id}/cancel", "approval", NONE, "Cancel", "Only the person who asked"),
    Row("POST", "/approvals/{request_id}/execute", "approval", NONE, "Carry out, once, before expiry",
        "Only the person who asked"),
)

# What each role sees of the data it may read (ASVS V8.1.2, V8.2.3: field-level rules).
FIELD_RULES: tuple[tuple[str, str], ...] = (
    ("Document content (page images, OCR text, extracted fields, a copy's values)",
     "IO, Supervisor and Court Clerk members of the case only. Never an Auditor or an Admin."),
    ("Document metadata (title, type, hashes, sizes, versions)", "The same members as content."),
    ("Seals (signed intake record, signature, time-stamp)", "The same members as document metadata. The record holds "
     "IDs, the file's SHA-256, size, media type, uploader, upload time and storage location, never content. "
     "The public keys that check seals are public."),
    ("Custody timeline of one document", "IO, Supervisor and Court Clerk members of the case, and Auditors. "
     "Event metadata only: types, labels, user names, times, addresses, reasons, IDs, hashes. Never content."),
    ("Reports (forensic PDF, Section 63 draft)", "Forensic report: IO, Supervisor and Court Clerk members of the case. "
     "Section 63 draft: IO and Supervisor members only. A report holds document content (values of changes), so it "
     "is marked Restricted. Every generation and download is a custody event. Auditors and Admins are refused."),
    ("QR-sealed copies (the PDF)", "IO, Supervisor and Court Clerk members of the case. Only a Supervisor of the case "
     "issues one; an IO can ask. Every request, decline, issue and download is a custody event."),
    ("Public check page", "Anyone, without signing in. The answer is one fixed message and the copy ID printed on "
     "the paper. Never a field name, value, location, page number, title, case number or document ID. Staff of the "
     "case see the full change list on the verification screen."),
    ("Custody log entries", "Auditors only: IDs, hashes, sizes, event types, user names, times, addresses, reasons. "
     "Events never hold document content."),
    ("Tamper window", "IO, Supervisor and Court Clerk members of the case, and Auditors: the checks made, the custody events "
     "in the window with who acted, and log proofs. Metadata only, never content."),
    ("Transparency log (entries, tree heads, proofs, alerts)", "Auditors only. Entries hold the same fields as the "
     "custody log, never document content. The public keys that check tree heads are public."),
    ("Accounts", "Admins see user name, display name, role, disabled, locked, second factor set up, dates. "
     "Never password hashes, TOTP secrets or backup codes."),
    ("Approval requests", "The person who asked and the people who may decide it. A temporary password from a "
     "reset is shown once, to the person who carried it out, and is never stored."),
    ("Case members", "Any member of the case: user names and case roles only."),
)
