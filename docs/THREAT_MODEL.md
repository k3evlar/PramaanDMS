# Threat Model

Phase 2 deliverable. Method: STRIDE per component, plus three special groups from `SECURITY_FORENSICS.md` part C (insider threats, attacks on the AI, verification abuse). Format decision: D63 (one table, at most 60 rows, plus a coverage matrix).

Every threat has a mitigation, the phase that builds it, and a test idea. Phase numbers follow `BUILD_PLAN.md`; Phase 25 (backdating) is built last (D52).

## 1. What we protect (assets)

| Asset | Why it matters |
|---|---|
| Original documents (FIRs, statements, charge sheets) | Evidence. Must never change, leak or disappear |
| Fingerprint records (S, F, N, V) and intake seals | The reference every verification is compared against |
| Verdict records | Repeatable results that may be shown to a court |
| Transparency log and signed tree heads | Proof of who did what and when |
| Keys (data keys, key encryption keys, HMAC field key, Ed25519 signing key) | Whoever holds them can read evidence or forge seals |
| The narrative model, thresholds and normalization rules | They decide verdicts |
| User accounts, sessions, roles, case membership | They decide who can see what |
| Personal data inside documents (names, addresses, phone numbers) | Privacy (DPDP Act 2023 safeguards, `REQUIREMENTS.md` section 6) |

## 2. Actors

| Actor | Trust |
|---|---|
| Investigating Officer, Supervisor, Court Clerk, Auditor | Authenticated staff, trusted only for their role and cases |
| System Admin | Trusted to run the system, **not** trusted with evidence content (insider threat) |
| Public verifier | Anonymous, untrusted |
| Outside attacker | Untrusted, may reach the public verify page and any exposed port |
| Insider with server or database access (DBA, operator) | Can bypass the application. Detection, not prevention, is the realistic goal |
| Time-Stamping Authority (FreeTSA in the demo) | Trusted for time only |

## 3. Components and trust boundaries

```
Internet --> [nginx: TLS] --> Web UI (React)
                         --> API (FastAPI) --+--> PostgreSQL (records, verdicts, users)
Public verify page ------^                   +--> SeaweedFS (encrypted originals, Object Lock)
                                             +--> OpenBao (keys)
                                             +--> Valkey --> Worker (OCR, Legal Hash, model)
                                             +--> Transparency log (in PostgreSQL) --> daily STH export (outside)
                                             +--> RFC 3161 TSA (outside)
```

Trust boundaries: Internet to nginx; nginx to API; API to each backing service; worker to model files; the system to the outside STH copy and TSA.

## 4. Threat table

Group: **core** (STRIDE per component), **insider** (C1), **AI** (C2), **verification** (C3).

| ID | Component | STRIDE | Group | Threat | Mitigation | Phase | Test idea |
|---|---|---|---|---|---|---|---|
| T01 | API | S | core | A stolen password or session is used to call the API | Argon2id passwords, TOTP required for all staff, lockout, HttpOnly Secure SameSite cookies, idle and absolute timeouts | 16 | Correct password without TOTP is refused; expired session is refused |
| T02 | API | T | core | Request body sets fields it should not (uploader, case, timestamps): mass assignment | Pydantic schemas with explicit allowed fields; server sets actor and time | 5 | Extra or server-owned fields in a request are rejected with 422 |
| T03 | API | R | core | A user denies having viewed, downloaded or verified a document | Every action writes a custody event (actor from the session, time, source IP, reason for sensitive actions) into the transparency log | 20 | Each endpoint call produces exactly one log entry with the session's actor |
| T04 | API | I | core | IDOR: changing a document or case ID in a URL reveals another case | Case-level membership check in one dependency used by every route; deny by default | 17 | IDOR test for every resource; a route-list test fails if any route lacks the dependency |
| T05 | API | D | core | Upload floods or huge files exhaust disk, memory or the OCR queue | File size, page count and pixel limits; rate limits on login, upload and verify; bounded queue | 5 | Oversized file rejected with 413; burst of requests gets 429 |
| T06 | API | E | core | An IO calls a Supervisor-only action (issue QR-sealed copy, approve) | Function-level role checks, deny by default, access matrix | 17 | Every cell of the access matrix has a passing test |
| T07 | API | T | core | SQL or command injection through field text, search terms or file names | ORM with bound parameters; no shell calls with user input; file names never used as paths; Bandit and Semgrep in CI | 3 | Injection payloads in every text input cause no query or command change; SAST clean |
| T08 | API | I | core | Error pages or logs leak stack traces, field values or tokens | Generic error responses; log scrubbing; structured logs with metadata only | 22 | A forced server error returns no traceback; a log scan finds no field values or tokens |
| T09 | Storage | T | core | An original file is overwritten or deleted | SeaweedFS Object Lock in compliance mode with versioning; no update or delete API | 5 | Overwrite and delete through the S3 API both fail |
| T10 | Storage | T | core | Someone with server access swaps a stored file | SHA-256 at intake in a signed intake record and in the log; integrity re-check on every read and on a schedule | 19 | Replace a raw object; the next read or scheduled check reports a hash mismatch |
| T11 | Storage | I | core | A stolen disk or bucket copy exposes evidence | AES-256-GCM per document with its own data key; keys only in OpenBao | 18 | Reading a raw stored object shows no plaintext; decrypt round trip works |
| T12 | Storage | S, E | core | Default or shared S3 credentials let any service read or write every bucket | Generated per-service credentials; least-privilege bucket policies; no default credentials | 3 | Config check fails on default credentials; the worker's credentials cannot write originals |
| T13 | Storage | D | core | Object Lock retention fills the disk and stops intake | Capacity alarm in the health check; documented retention period; demo sizing | 22 | Health check reports a warning above the set disk threshold |
| T14 | Database | T | core | A DBA edits a fingerprint, verdict or custody row directly | Fingerprint, intake and verdict records are Ed25519-signed; every change is in the Merkle log; background consistency checker | 20 | Edit a row in PostgreSQL; signature check and log checker both flag it |
| T15 | Database | I | core | A database dump exposes personal data from documents | Database holds HMAC fingerprints and metadata; extracted text and field values are stored encrypted with the document's data key | 18 | A dump of all tables contains no plaintext field values from the seeded documents |
| T16 | Database | S, E | core | The application connects as a superuser, so a bug can rewrite anything | Separate database roles: the app role cannot update or delete log rows; migrations use another role | 3 | The app role's UPDATE or DELETE on the log table fails |
| T17 | Database | D | core | Unbounded custody searches overload the database | Pagination limits, indexes, query timeouts | 21 | A search over a huge date range returns one bounded page within the timeout |
| T18 | Transparency log | T | core | An admin rewrites or deletes log entries to hide an action | Append-only Merkle tree (RFC 6962 style), signed tree heads, consistency proofs, daily tree head export outside the system | 20 | Delete or edit a log row; the consistency checker and a standalone verifier both detect it |
| T19 | Transparency log | S | core | The log shows the auditor a different history than everyone else (split view) | Signed tree heads exported daily to an outside copy the auditor keeps; auditor compares heads | 20 | Two signed heads of the same size with different roots are detected |
| T20 | Transparency log | R | core | A log entry claims an action by someone else | The actor comes only from the authenticated session, never from the request body; entries are signed by the system key | 20 | An actor field in a request body is ignored; the entry shows the session user |
| T21 | Transparency log | I | core | Log entries carry document content | Entries hold event type, actor, document ID, hashes and time only | 20 | Log schema test: no content fields; a scan of the log finds no field values |
| T22 | Transparency log | D | core | Log flooding hides events or fills storage | Rate limits on actions; batching; size monitoring | 22 | A load test keeps the log consistent and within the size alarm |
| T23 | Transparency log | E | core | The tree-head signing key is used to sign fake heads | Signing key held in OpenBao; key access needs two people; every key use is logged | 18 | Key use without a second approval is refused and logged |
| T24 | Worker | S, T | core | A forged or malicious job is injected into the queue (for example a pickle payload) | Celery uses the JSON serializer only (D60); Valkey requires a password and is on the internal network only; job payloads are validated | 3 | A pickle-serialized task is rejected; the Valkey port is not published by Compose |
| T25 | Worker | D | core | A malicious PDF or image hangs or crashes OCR (decompression bomb, huge pixel count) | ClamAV scan; page, pixel and decompression limits; per-task time and memory limits | 22 | A crafted bomb file is rejected within the time limit and the worker stays up |
| T26 | Worker | E | core | A parser bug in a PDF or image library gives code execution | Pinned, maintained libraries with pip-audit; worker runs as non-root with a read-only file system and no key store access beyond what it needs | 22 | Container runs as non-root; write to the code path fails |
| T27 | Worker | I | core | Decrypted evidence is left in temporary files on the worker | Processing in memory or tmpfs; cleanup after every job | 18 | After a job, a scan of the worker's temp space finds no document bytes |
| T28 | Worker | R | core | A verdict cannot be traced to the code and model that made it | Every verdict record stores model, OCR, rules and code versions and the job ID; re-run endpoint | 8 | A stored verdict re-run gives the same result and the same versions |
| T29 | Verify page | S | verification | A forged QR code points to a fake record | QR payload signed with Ed25519; verify page checks the signature with a pinned public key and an algorithm allowlist | 23 | A QR with a changed byte or wrong key is rejected |
| T30 | Verify page | T | verification | A valid QR is copied onto an altered or different printout (replay) | The verify page compares the photographed content with the record named in the QR, not just the QR signature | 23 | A QR copied onto another document gives Tampered |
| T31 | Verify page | I | verification | The public response leaks field names, values or locations, or lets someone enumerate documents | One fixed message per outcome (D51); no content in responses; unguessable record references in the QR; rate limits | 23 | Response schema test: only the allowed fixed messages; random references return the same "not valid" message |
| T32 | Verify page | D | verification | Scripted uploads to the free public page exhaust OCR capacity | Per-IP rate limits, size limits, bounded queue, short timeouts | 22 | A burst from one address gets 429; the queue stays bounded |
| T33 | Verify page | R | verification | Someone claims the page gave them a different result | Every public verify is logged with the request hash, record reference, result and time | 23 | A public verify creates one log entry with these fields |
| T34 | Verify page | E | verification | Data in the QR is used to reach internal services (SSRF) or inject script | The QR is parsed as fixed-schema data only; the server never fetches URLs from a QR; output is escaped | 23 | A QR holding a URL or script is rejected as invalid |
| T35 | Model | T | AI | The narrative model file is swapped for one that misses edits | Signed model registry; the service refuses a model whose hash is not registered | 15 | Replace the model file; verification refuses to start |
| T36 | Model | T | AI | Thresholds (c_min, t_N, t_V) are changed to hide edits | Thresholds in a signed config; changes need two-person approval | 15 | Edit the config file; signature check fails and the service refuses it |
| T37 | Model | T | AI | Training data is poisoned so the model learns to ignore real edits | Dataset and split hashes recorded; training only on generated data with recorded seeds | 12 | Training refuses a dataset whose manifest hash does not match |
| T38 | Model | S | AI | Adversarial edits make a changed document pass as Equivalent (homoglyphs, zero-width characters, tiny pixel edits on digits) | Exact fingerprints for fields and narrative entities; homoglyph flagging; zero-width warnings; adversarial test set | 27 | The adversarial set's edits are all caught or flagged; results reported |
| T39 | Model | I | AI | Fingerprints or narrative codes reveal document content | HMAC with a secret key for fields and entities; fingerprint records stay on the server; the public page never receives codes | 23 | Public responses contain no fingerprints; guessing a date field without the key fails |
| T40 | Model | D | AI | Slow inference on large documents blocks the queue | Per-page time limits; page limits; CPU latency measured and capped | 15 | A 20-page document finishes or times out within the documented limit |
| T41 | Model | R | AI | A verdict cannot be reproduced later | Versions of model, OCR, rules and code stored with each verdict; deterministic inference | 15 | Re-running stored verdicts gives identical results |
| T42 | Model | E | AI | Loading a model file runs code (pickle in model weights) | Only safetensors weights are loaded, after the hash check | 12 | Loading a pickle-based weight file is refused |
| T43 | Admin console | I | insider | The System Admin opens evidence content | Admin role has no content permission; the attempt is blocked, logged and alerted | 17 | Admin download of an original returns 403 and creates an alert log entry |
| T44 | Access control | E | insider | One insider releases a legal hold, exports in bulk or rotates keys alone | Two-person rule with request, second approver and expiry; nobody approves their own request | 17 | A request approved by its requester fails; an expired approval fails |
| T45 | Evidence | T | insider | An insider hard-deletes evidence | No delete route anywhere; archive only; Object Lock | 21 | Route-list test finds no delete route for evidence; delete through S3 fails |
| T46 | Evidence | T | insider | An IO quietly replaces an uploaded document to fix a mistake | Corrections are new versions, each sealed and logged; verify always names the version | 5 | Uploading a correction creates version 2; version 1 stays sealed and readable |
| T47 | Evidence | R | insider | A document is backdated (a new upload claims an old date) | RFC 3161 time-stamp at intake; backdating rules built last (Phase 25) | 19 | The time-stamp token verifies and shows the real intake time |
| T48 | QR-sealed copy | T | insider | A Supervisor issues a QR-sealed copy of an altered file | Copies are generated server-side only from the sealed stored version, never from an uploaded file; each issue is logged | 23 | No API accepts a file for issuing; the issued copy's hash matches the sealed version |
| T49 | Access control | E | insider | An admin grants themselves or a friend a higher role | Role grants for Supervisor and Admin need a second approver; self-grants are refused | 17 | A self-grant is refused; a grant without approval is refused |
| T50 | Key store | I | core | Keys are taken from OpenBao (for example a leaked root token) | Root token never stored in the repo; the app uses a scoped token with least-privilege policies; dev mode only in the demo, production path documented | 18 | The app token cannot read policies or other paths; gitleaks finds no token |
| T51 | Time | T | core | The server clock is changed to fake event times | NTP sync to NIC or NPL servers (CERT-In direction); RFC 3161 tokens and tree head times give outside evidence | 3 | Clock offset above the limit raises a health warning |
| T52 | Time-stamp authority | D | core | The TSA is unreachable, so intake cannot be time-stamped | Records marked "time-stamp pending" with a retry queue; a local TSA, labelled local, as the fallback (D64) | 19 | With the TSA blocked, intake succeeds as pending and is stamped after reconnecting |
| T53 | Build and supply chain | T | core | A malicious dependency or a leaked secret enters the repo | Pinned dependencies; pip-audit, npm audit, gitleaks, Bandit, Semgrep in CI; SBOM | 3 | CI fails on a planted test secret and on a known-vulnerable pinned package |
| T54 | Web UI | T | core | Script inside a document's text runs in an officer's browser (stored XSS through OCR text) | React escaping; no raw HTML rendering; Content-Security-Policy | 22 | A document whose narrative contains a script tag renders it as plain text |
| T55 | Web UI | S | core | Cross-site request forgery makes an officer's browser approve or issue something | SameSite cookies plus a CSRF token on every state-changing request | 22 | A cross-site POST without the token is rejected |
| T56 | Reports | T | core | A forensic report or Section 63 draft is edited after it is generated | Reports are Ed25519-signed and can be verified | 26 | Changing one byte of a report makes its signature check fail |
| T57 | Verify (all) | T | verification | A redacted copy is submitted so a changed field cannot be compared | Redacted copies are detected and rejected with a clear message (D47) | 8 | A copy with a blacked-out field returns the "not supported" message and no verdict |
| T58 | Verify (all) | T | AI | One field is blurred on purpose to force Inconclusive and hide an edit elsewhere | A clear edit always wins; unreadable fields are listed as "could not verify" (D41) | 8 | Blur one field and edit another: the verdict is Tampered with the blurred field listed |
| T59 | Verify (all) | T | AI | An ink mark is drawn over a critical field to hide its value | Annotation over a critical field is Major; an unreadable field is listed as "could not verify" (D46) | 14 | A mark over the date of incident gives Tampered, Major |

Rows: 59 (limit 60).

## 5. Coverage matrix

Every core component from `BUILD_PLAN.md` Phase 2 against every STRIDE category. Each cell names the threats that cover it, or says why none applies.

| Component | S | T | R | I | D | E |
|---|---|---|---|---|---|---|
| API | T01, T55 | T02, T07 | T03 | T04, T08 | T05 | T06 |
| Storage | T12 | T09, T10, T46 | n/a: storage is reached only through the API, whose actions are logged (T03) | T11 | T13 | T12 |
| Database | T16 | T14 | n/a: users never reach the database directly; actions are logged in the transparency log (T03, T20) | T15 | T17 | T16 |
| Transparency log | T19 | T18 | T20 | T21 | T22 | T23 |
| Worker | T24 | T24 | T28 | T27 | T25 | T26 |
| Verify page | T29 | T30, T57 | T33 | T31 | T32 | T34 |
| Model | T38 | T35, T36, T37 | T41 | T39 | T40 | T42 |

Special groups: insider T43 to T49 (7 threats), AI T35 to T42, T58, T59 (10 threats), verification T29 to T34, T57 (7 threats).

## 6. Residual risks (accepted for the demo)

| Risk | Why accepted | Where stated |
|---|---|---|
| An insider with full server and database access can still destroy data | Detection is guaranteed by the outside tree head copy and signatures; prevention would need hardware and organisational controls we do not have | `LIMITATIONS.md` (Phase 28) |
| OpenBao keeps its data on the same laptop, opened by one unseal key kept there, and keys are not in an HSM (dev mode ended in Phase 18) | No HSM available (SCOPE.md) | `KEY_MANAGEMENT.md` (Phase 18) |
| Logs are not shipped in full to a separate system | Signed tree heads are exported; full log shipping is out of demo scope (ASVS V16.4.3 accepted gap) | `ASVS_CHECKLIST.md` |
| The original may have been false before intake | The system checks later copies, not the truth of the original (SCOPE.md) | `SCOPE.md` |
| FreeTSA has no published terms or SLA | Demo only; the TSA URL is configuration (D64) | `LICENCES.md` |

## 7. Mitigation status

Updated at the end of each security phase (BUILD_PLAN.md quality gate). A row is listed when its phase has run.

| Threat | Phase | Status | Proof |
|---|---|---|---|
| T56 A forensic report or Section 63 draft is edited after it is generated | 26 | Mitigated | Each report has a manifest with the SHA-256 of the PDF, signed with Ed25519 (Transit key `pramaan-seal`, domain text `pramaan-report-v1`). Tests: one changed byte of the PDF, one changed field of the manifest, a changed signature, an unknown key version and a seal-style signature all fail (`tests/app/test_reports.py`). On the real stack 3 of 3 reports checked on the server and with `tools/verify_report.py`, and one changed byte of a PDF made the offline check fail. The stored PDF is write-once and its hash is checked at every download. Limit: the signing key is the same OpenBao key as the seals, and the PDF font cannot draw every script (D209) |
| T09 An original file is overwritten or deleted | 27 | Mitigated, with a limit | Phase 27 attack demo B on the real stack: with the app's storage credentials, deleting the locked version gave `AccessDenied` and shortening its retention gave `InvalidRequest` (SeaweedFS Object Lock, COMPLIANCE mode). Writing new bytes under the same key is allowed: it adds a newer version and leaves the locked one as it was. The recorded version ID is what the system reads, and a changed pointer is caught by the live check (T10) |
| T43 The System Admin opens evidence content | 27 | Mitigated | Phase 27 attack demo C on the real stack: the Admin's requests for a document, its custody timeline and its seal each gave 403 `not_a_member`, and the Auditor saw one `access.denied` custody event for each, with the route and the document ID |
| T35 The narrative model file is swapped | 27 | Mitigated | Phase 27 attack demo D: a different file under the model's name, in a temporary copy, was refused by the registry check and by `load_runtime` (`narrative_hash.onnx does not match the signed registry`). `data/models` was only read. Earlier test in Phase 15 |
| T36 Thresholds are changed to hide edits | 27 | Mitigated | Phase 27 attack demo D: the narrative threshold raised to 0.9 in a temporary copy of the registry was refused (`signature does not check`). A changed config needs a new signature. Whether a second approver is needed to sign one was not tested here |
| T38 Adversarial edits make a changed document pass | 27 | Partly | `docs/RESULTS.md` section 8, on 30 homoglyph and 30 zero-width cases in critical fields (text level) and image cases through the real stack. A look-alike letter in a name or place was Tampered, in a number or date Inconclusive; a zero-width character is removed and flagged, and the verdict stays Equivalent; a one-pixel mark that changes no character is not reported. Section 8 has the image results |
| T29 A forged QR points to a fake record | 23, 27 | Mitigated | The QR is signed with Ed25519 (Transit key `pramaan-seal`) over a message with its own domain text; the checker uses the key version named in the QR and refuses an unknown version. Forged signature, edited document ID, version, record hash or copy ID, unknown key version, and a seal signature put into a QR all give "This QR code is not valid." (`tests/app/test_qr_copy.py`; real stack in PROGRESS.md). A QR that is not ours, or a web address, is read as no QR. Phase 27 attack demo E on the real stack: a QR signed with another key, photographed and sent to the public page, gave "This QR code is not valid." |
| T30 A valid QR is copied onto an altered or different printout (replay) | 23 | Mitigated | The photographed content is compared with the sealed version named in the QR (the Legal Hash, the same thresholds as staff). A real QR printed on a FIR with its date of report changed, and a pen edit of the FIR number in a phone-like photo, both gave "A critical field was changed." and the Court Clerk saw the right field (`tests/app/test_qr_copy_real.py`, real OCR and models; real stack in PROGRESS.md). Content under the painted-over QR block, about 62 pt of text beside the 32 mm QR (0.5 % of dataset pages have some content near it), can not be checked (D191) |
| T31 The public response leaks field names, values or locations, or lets someone enumerate documents | 23 | Mitigated | One fixed message per outcome, from a closed list of seven (D190). A test walks every public route and every outcome and fails if a field name, value, file name, page word, case number, title, document ID or any UUID is in a body or a header; every message is on the list. Copy IDs are 40 random bits and a lookup needs a valid signature too (`tests/app/test_qr_copy.py`) |
| T33 Someone claims the page gave them a different result | 23 | Mitigated | Every check is a custody event `public.verified` with the outcome, copy ID, verification ID and a keyed hash of the address, and is in the transparency log; the verdict row stays (`tests/app/test_qr_copy.py`). The photo is not kept (D189), so a dispute is settled from the stored verdict, not the picture |
| T34 Data in the QR is used to reach internal services or inject script | 23 | Mitigated | `parse` accepts one exact shape (upper-case letters, digits, `-`, `.`; fixed lengths); the server never follows anything in a QR and only looks the copy ID up in its own table. A QR holding a web address gives "No QR code was found" (`tests/app/test_qr_copy.py`) |
| T48 A Supervisor issues a QR-sealed copy of an altered file | 23 | Mitigated | No route takes a file for issuing. The copy is built from the stored version after a live check of its hash and seal; a stored original whose bytes were changed gets no copy (409, recorded). Only a Supervisor of the case can issue; every issue, download, request and decline is a custody event (`tests/app/test_qr_copy.py`, `tests/app/test_access_matrix.py`) |
| T08 Error pages or logs leak stack traces, field values or tokens | 22 | Mitigated | A forced crash returns `internal_error` and a request ID, no trace, class name or message; a sign-in, upload and verify run leaves no password, code, token, cookie or document text in any log line (`tests/app/test_hardening.py`) |
| T25 A malicious PDF or image hangs or crashes OCR | 22 | Mitigated | A PDF of about 400 KB that expands to 400 MB was refused with `decompressed_too_large` in 0.16 s on the real stack, a 20,000-point page with `image_too_large`, and the worker stayed healthy; ClamAV scans every upload first (PROGRESS.md, Phase 22). M4 review fix: the guard now measures every Flate stream whatever its zlib header, and ASCIIHex, ASCII85 and RunLength chains; filters it cannot measure (LZW, Crypt, indirect `/Filter`) refuse the PDF (`unsupported_pdf_feature`); only the image filters DCT, JPX, CCITT and JBIG2 are bounded by the page and pixel limits alone (`tests/app/test_pdf_guard_m4.py`) |
| T26 A parser bug gives code execution | 22 | Partly | API and worker run as user 10001, with a read-only root file system; a write to the code folder failed on the real stack. Libraries are pinned and pip-audit is in CI. A parser bug is not ruled out; ClamAV and the strict type checks are extra layers |
| T32 Scripted uploads to the public verify page exhaust OCR capacity | 22, 23 | Mitigated for the demo | Public sending is limited in nginx to 6 a minute per address (burst 4) and asking for the answer to 60 a minute (burst 20), both on the normalised path (D182); the app limits starts per address and checks waiting at once; the upload is capped at 10 MB and 10 pages; it goes through the same file checks and virus scan as every upload (D192). Tests: `tests/app/test_qr_copy.py` (limits, nginx config); real-stack burst result in PROGRESS.md, Phase 23. No load test beyond that |
| T22 Log flooding fills storage | 22 | Partly | Per-address rate limits on every /api route (429 after the burst on the real stack). No load test and no size alarm on the transparency log yet |
| T54 Script in a document's text runs in an officer's browser | 22 | Partly | React escapes text and the app has no raw HTML rendering; the enforced CSP allows scripts from the same origin only, with no inline script. No test yet with a script tag inside OCR text. Phase 26: the new screens add no raw HTML, and report text is escaped before it is drawn (`esc`, tested with markup in a value) |
| T55 Cross-site request forgery | 22 | Mitigated | A request with the session cookie and no `X-Pramaan-CSRF` header gets 403; the cookie is SameSite=Strict; there is no CORS header at all (`tests/app/test_auth.py`, real stack) |
| T45 An insider hard-deletes evidence | 21 | Partly | No DELETE, PUT or PATCH route exists (route list test; 405 on the real stack). The app role cannot update or delete hold, release or archive rows or the evidence tables. Originals are under Object Lock (Phase 5). A database owner or shell user can still go around the API; the Phase 20 log detects a changed custody row |
| T17 Unbounded custody searches | 21 | Partly | Search and timeline pages are capped (500 and 1,000 items) with offset; indexes exist on event type, case, document and time. No query timeout and no large-data timing test yet (Phase 22) |
| T03 A user denies an action | 20 | Mitigated | Every custody event becomes a signed log leaf; `tests/app/test_ledger.py` |
| T14 A DBA edits a custody row | 20, M4 fix, 27 | Partly | Edit and delete of custody rows were flagged by the checker on the real stack. M4 review fixes: a log cut short, with the edited rows signed again by the sequencer, now halts the sequencer and raises `log_truncated` (checkpoint in OpenBao and `heads.jsonl`, tests; `docs/TRANSPARENCY_LOG.md` section 7a), and one future-dated row can no longer stall the sequencer. An edit within the 10 to 20 seconds before an event is sequenced is still not caught. Fingerprint and verdict rows are not in the log (only custody events are). Phase 27 attack demo A on the real stack: the actor of a demo custody row was changed as the database owner, and the Auditor's checker reported `row_edited` with the logged and the current hash (`tools/attack_demo.py`, `docs/ATTACK_DEMO.md`) |
| T18 An admin rewrites or deletes log entries | 20 | Mitigated, with a limit | Edited and deleted leaves, heads and rows are flagged (tests, real stack). An insider with full database and key access could re-sign; since the M4 fix that also needs a change to OpenBao KV and the host file, and the exported tree heads the Auditor keeps catch the rest, now checkable with `verify_ledger.py consistency --pubkey --kept` (`docs/TRANSPARENCY_LOG.md` sections 5, 7a and 11) |
| T19 Split view | 20, M4 fix | Partly | Daily export of signed heads plus `consistency --kept` against a kept file (the first size and root come from the kept file, the key from a trusted key file); there is no outside monitor, so it depends on the Auditor keeping the files |
| T20 Entry claims another actor | 20 | Mitigated | Test: an `actor` in the request body is ignored; entries are signed |
| T21 Log entries carry content | 20 | Mitigated | Test: leaf fields are exactly the custody columns |
| T10 Someone swaps a stored file | 19, 27 | Partly | Every new version has an Ed25519-signed intake record with the file's SHA-256; the seal endpoint rechecks the signature and that the record matches the stored version; one changed byte fails (`tests/app/test_seal.py`, real stack). The scheduled integrity re-check of stored files was added in Phase 24. Phase 27 attack demo B on the real stack: new bytes written under the same key, and the record pointed at them as the database owner, were refused by the live hash and seal check (409 `original_check_failed`); the hourly re-check was not run in the demo (`docs/ATTACK_DEMO.md`) |
| T47 A document is backdated | 19 | Partly | Each seal gets an RFC 3161 token over the record hash, checked against the TSA certificate. **The default TSA is a local test TSA, not a trusted authority**: it shows when that container's clock said the record existed, not independent proof of time. Backdating rules come in Phase 25 |
| T52 The TSA is unreachable | 19 | Mitigated | Real stack with the `tsa` container stopped: the upload succeeded, the seal showed "timestamp pending" (3 attempts in 25 seconds), and it was stamped after the TSA started again (PROGRESS.md, Phase 19); `tests/app/test_seal.py` |
| T11 Stolen disk or bucket copy | 18 | Mitigated | Raw objects read on the real stack: 3 of 3 originals and copies and 2 of 2 page images encrypted, none readable (PROGRESS.md, Phase 18); `tests/app/test_crypto.py` |
| T15 Database dump exposes document data | 18 | Mitigated | Real-stack dump: no place name from the uploaded FIR in any table, 5 content rows encrypted; `tests/app/test_crypto_dbfield.py` (D147) |
| T23 Tree-head signing key misuse | 18, 20 | Mitigated for the demo | `pramaan-ledger` lives in OpenBao, not exportable; only the worker may sign with it (API sign: 403 on the real stack); rotation needs two people and old heads still verify (PROGRESS.md, Phase 20) |
| T27 Decrypted evidence left in worker temp files | 18 | Mitigated | The app writes no temporary files; the worker's `/tmp` is in memory (tmpfs) and held 0 files after OCR and verify jobs on the real stack |
| T50 Keys taken from OpenBao | 18 | Mitigated for the demo | No root token in the repo or `.env`; each service has a least-privilege token (worker cannot rotate or read the sign-in secret, API cannot read the field key, checked on a real OpenBao); gitleaks clean. The unseal key and root token on the same laptop are the remaining residual risk (section 6) |

