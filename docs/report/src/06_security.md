# 6. Security and Forensic Design

The Legal Hash only helps if the original it is compared with can be trusted. This chapter describes how the original, the keys, the records and the history are protected. The full threat model is in `docs/THREAT_MODEL.md`, the key design in `docs/KEY_MANAGEMENT.md` and the log design in `docs/TRANSPARENCY_LOG.md`.

## 6.1 Threat model

**Method.** Threats were listed with STRIDE: Spoofing, Tampering, Repudiation, Information disclosure, Denial of service and Elevation of privilege. Each threat has a mitigation, the phase that builds it, and a status that was updated at the end of every security phase.

Table: Assets protected

| Asset | Why it matters |
|---|---|
| Original documents | Evidence. They must never change, leak or disappear |
| Fingerprint records and intake seals | The reference every verification is compared against |
| Verdict records | Repeatable results that may be shown to a court |
| Transparency log and signed tree heads | Proof of who did what and when |
| Keys (data keys, key-encryption key, HMAC field key, signing keys) | Whoever holds them can read evidence or forge seals |
| The models, thresholds and normalization rules | They decide verdicts |
| Accounts, sessions, roles, case membership | They decide who can see what |
| Personal data inside documents | Privacy of the people named in them |

Table: Actors and how far they are trusted

| Actor | Trust |
|---|---|
| Investigating Officer, Supervisor, Court Clerk, Auditor | Signed-in staff, trusted only for their role and their cases |
| System Admin | Trusted to run the system, **not** trusted with evidence content |
| Public verifier | Anonymous and untrusted |
| Outside attacker | Untrusted; may reach the public page and any exposed port |
| Insider with server or database access | Can bypass the application. Detection, not prevention, is the realistic goal |
| Time-stamp authority | Trusted for time only |

Table: Threats by STRIDE category (59 in total)

| Category | Threats |
|---|---|
| Spoofing | 5 |
| Tampering | 20 |
| Repudiation | 6 |
| Information disclosure | 10 |
| Denial of service | 8 |
| Elevation of privilege | 7 |
| Two categories (Spoofing and Elevation, or Spoofing and Tampering) | 3 |

Tampering is the largest group, as expected for an evidence system. The insider is treated as the most dangerous attacker.

**Residual risks accepted for the demonstration:**
- An insider with full server and database access can still destroy data. The design makes sure this is **detected**: signed tree heads are kept outside, and seals are checked live.
- OpenBao keeps its data on the same laptop and is opened by one unseal key kept there. There is no hardware security module.
- Logs are not shipped in full to a separate system. Only signed tree heads are exported.
- The original may already be false when it is uploaded. The system checks later copies against it. It does not check the truth of the original.
- The default time service is a test service with no published terms or service level.

## 6.2 Five layers of protection

Table: The five layers

| Layer | Purpose | How |
|---|---|---|
| 1. Lock | Only real staff get in, and see only their cases | Argon2id, TOTP, lockout, session limits, role and case checks on every route |
| 2. Protect | Stolen data reveals nothing | AES-256-GCM per file, data keys wrapped by a key in OpenBao, encrypted database fields |
| 3. Seal | Prove what was received and when | SHA-256, Ed25519 signature, RFC 3161 timestamp, write-once storage |
| 4. Track | Nobody can secretly rewrite history | Custody events in a Merkle tree log, with signed tree heads exported outside |
| 5. Verify and investigate | Check copies and find out what happened | Legal Hash, QR-sealed copies, tamper window, date checks, signed reports |

## 6.3 Authentication and sessions

- **Passwords** are hashed with Argon2id, a slow, memory-hard method. The password itself is never stored. The 5,000 most common passwords are refused.
- **A one-time code (TOTP)** from an authenticator app is needed at every sign-in. It cannot be switched off. Each code works only once. The first sign-in sets up the app and gives backup codes.
- **Lockout:** 5 wrong tries lock the account for 15 minutes.
- **Sessions** end after 15 idle minutes or 8 hours in total. A user can see their sessions and end another one. "Sign out on all devices" ends them all.
- **Every sign-in step** is a custody event, including failures.

## 6.4 Access control and the two-person rule

Every route needs a session and passes one access check: first the role, then membership of the case. The default is to deny. Every refusal is logged as an `access.denied` custody event. An automated test sends every API route as every role and checks each cell of the access matrix (`docs/ACCESS_MATRIX.md`, summary in Appendix B).

**Insider controls:**
- **The Admin cannot read evidence.** An Admin can never be a case member. Every attempt is refused (403) and logged.
- **The Auditor reads logs and proofs, but no document content.**
- **No delete:** there is no route that deletes evidence. DELETE, PUT and PATCH on evidence answer 404 or 405.
- **Two-person rule** for every risky action:

Table: Actions that need a second person

| Action | Who asks | Who approves |
|---|---|---|
| Grant the Supervisor or Admin role | Admin | A different Supervisor or Admin |
| Reset a lost password or phone | Admin | A different Supervisor or Admin |
| Rotate a key (master key or seal key) | Admin | A different Supervisor or Admin |
| Release a legal hold | IO or Supervisor of the case | A different Supervisor of the case |
| Archive a document | IO or Supervisor of the case | A different Supervisor of the case |

Nobody approves their own request, and nobody decides a request about their own account. The person who asked carries out the action once, within 24 hours. A password reset gives a temporary password in two halves, one to each person, and the user must change it at the next sign-in.

## 6.5 Encryption and keys

- **Envelope encryption.** Every stored object (original, copy, page image, report) gets its own random AES-256-GCM data key. The data key is wrapped (encrypted) by a key-encryption key that never leaves OpenBao. Only the wrapped key is stored in the database.
- **Database fields.** OCR text, field maps and fingerprints are encrypted the same way. A search of a database dump for a place name from a FIR finds nothing.
- **Keys in OpenBao.** OpenBao holds the key-encryption key, the seal signing key, the log signing key and the HMAC field key. The application asks OpenBao to wrap, unwrap or sign. It never holds the master keys.
- **Rotation.** Rotating a key needs two people. Old data stays readable with the old key version.
- **Logging.** Every use of a key is logged.

## 6.6 Seals and timestamps

At intake, every version of a document gets a **seal**:
1. An **intake record** is built. It holds IDs, the SHA-256 of the file, its size, the uploader, the time and the storage location. It holds no document content.
2. The record is **signed with Ed25519**, using a key inside OpenBao.
3. The worker asks a time service for an **RFC 3161 timestamp** over the record. In this build the service is a local test authority, not a trusted one, and the screen says so. If it is down, the upload still works and the seal shows "Timestamp pending" until the service is back.

A seal can be checked offline with `tools/verify_seal.py` and the published public keys. The seals are system integrity signatures. They are not digital signatures in the legal sense.

**Write-once storage.** Originals are kept in SeaweedFS with S3 Object Lock in COMPLIANCE mode for 10 years. Until the retention date, a delete or a retention change is refused, even with the application's own storage credentials. Object Lock does allow a **new** version to be written under the same name. That does not change the locked version. The system reads the recorded version ID, and a changed pointer is caught by the live hash and seal check described below.

**Live checks.** Before a QR-sealed copy or a report is made, the stored original is read again and its hash and seal are checked. If they do not match, the action is refused (409 `original_check_failed`) and logged. An hourly job also re-checks stored originals.

## 6.7 Transparency log and chain of custody

**Custody events.** Every action writes a custody event: upload, view, check, download, refusal, approval, sign-in and more. An event records the actor, role, time, reason and object. It never holds document content. The custody tables are append-only for the application: its database role cannot edit or delete rows.

**The Merkle log.** Every custody event also becomes a leaf in a Merkle tree log, built in the style of RFC 6962 (Certificate Transparency) [30]:
- the root of the tree is signed regularly, giving a **signed tree head**;
- an **inclusion proof** shows that one event is in the tree;
- a **consistency proof** shows that a newer tree only extends an older one, so nothing was rewritten;
- a **checker** compares every database row with what was logged and reports `row_edited` or `row_deleted`;
- a signed tree head is **exported daily** to `data/sth_exports`, outside the database;
- `tools/verify_ledger.py` checks proofs offline without trusting the server.

The Auditor's **Audit log** screen shows custody events, tree heads and alerts. It can run the checker and check the proof of one entry in the browser.

![Figure: The Auditor's Audit log screen: tree heads, alerts and the proof check [shot]](img/auditor-audit-top.png)

The alerts in the figure (`row_deleted`, `row_edited`) come from a planned test in Phase 20, in which rows were changed directly in the database to show that the checker finds them.

## 6.8 Legal hold, archive and no delete

- A **legal hold** stops a document from being archived while a case is open. One IO or Supervisor of the case places it, with a reason.
- **Releasing** a hold needs a second person.
- **Archive** marks a document as closed. It is not a delete. It needs a second person and is refused while a hold is active. An archived document still opens and verifies, but a new version cannot be added.

## 6.9 Application hardening

- **HTTPS only**, with modern TLS. TLS 1.1 is refused.
- **Security headers:** Content Security Policy, HSTS and others.
- **CSRF protection** and secure session cookies.
- **Rate limits** on sign-in, uploads, reports and the public check. The public check answers 429 from the sixth check within a minute from one address. Reports are limited to 30 new reports per person per hour.
- **File checks:** the real file type is read from the first bytes, size and page limits are enforced, PDF bombs are refused, and ClamAV scans every file. An infected file goes to an encrypted quarantine.
- **No caching** of sensitive pages. Signing out clears the browser's stored data.
- **Logs hide secrets.**

The application was built against the **OWASP ASVS** checklist at Level 2 [39]: 253 items are tracked (summary in Appendix D).

## 6.10 Protecting the AI pipeline

An attacker could try to make edits pass by changing the model or the thresholds.
- **Signed model registry.** A file lists every model file with its SHA-256, plus the thresholds and settings. The file is signed. Before loading, the worker checks the signature and the hash of every model file. On any mismatch it refuses to run: "does not match the signed registry".
- **Recorded versions.** Every verdict stores the versions of the models, OCR, rules, thresholds and code. A "Run again" gives the same result.
- **Adversarial inputs.** Look-alike characters and zero-width characters are found during normalization and flagged (section 5.6). Results of the adversarial tests are in section 10.9.

## 6.11 What is prevented and what is detected

It matters to be exact about this. Some attacks are stopped. Others cannot be stopped by software alone, but they are found.

Table: Prevented or detected

| Attack | Outcome |
|---|---|
| The Admin opens evidence | **Prevented** (403) and logged |
| Delete a locked original or shorten its retention | **Prevented** by Object Lock |
| Swap the AI model or change a threshold | **Prevented**: the worker refuses to run |
| A forged QR code | **Prevented**: "This QR code is not valid." |
| A real QR copied onto a different page | **Detected** by the content comparison |
| Someone with direct database access edits a log row | **Detected** by the log checker (`row_edited`) |
| Someone writes new bytes and points the database at them | **Detected** by the live hash and seal check (409) and the hourly re-check |

All five live attacks of the attack demo were caught (section 10.10).

## 6.12 Standards the design follows

The design was made in line with these references:
- ISO/IEC 27037 for handling digital evidence [37];
- NIST SP 800-86 for forensic techniques [38];
- OWASP ASVS Level 2 for application security [39];
- RFC 6962 for transparency logs [30];
- RFC 3161 for timestamps [6];
- BSA 2023 Section 63 for the draft certificate [40].

These are design references only. No certification or legal standing is claimed.
