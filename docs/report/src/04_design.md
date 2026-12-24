# 4. System Design

## 4.1 Design principles

Six principles shaped every design decision. All 227 decisions are recorded with reasons in `DECISIONS.md`.

Table: Design principles

| Principle | What it means in Pramaan |
|---|---|
| Modular monolith | One FastAPI application with clear modules, plus one background worker. No microservices. Simple to run, test and reason about |
| Deny by default | Every route needs a session and passes one access check (role, then case membership). Every refusal is logged |
| Exact where exactness matters | Legal facts are compared with exact keyed fingerprints. Learning is used only where wording must be compared in a tolerant way |
| Say "unsure" instead of guessing | A field read with low confidence is never called changed. It goes to a "could not verify" list, and the verdict can be Inconclusive |
| Detect where prevention is impossible | A person with full server access can change data. The design makes sure such a change is found: a transparency log, signed tree heads exported outside, live seal checks |
| Repeatable and explainable | Every verdict stores the versions of the models, OCR, rules, thresholds and code. A re-run gives the same answer. Every change is shown with its place on the page |

## 4.2 Architecture

![Figure: System architecture: services, networks and trust boundaries](../cca/diagrams/fig10_architecture.png)

The system runs as a set of Docker containers started by one command. Only the web front end is published to the outside, on HTTPS port 8443, with port 8080 kept only to redirect to HTTPS. Every other service sits on an internal network.

Table: Services and their jobs

| Service | Technology | Job |
|---|---|---|
| frontend | nginx serving a React and TypeScript app | TLS, security headers, Content Security Policy, rate limits, the web app |
| api | FastAPI (Python) | Every route, access rule and business rule |
| worker | Celery (Python) | Background jobs: sealing, OCR, Legal Hash, verification, public checks, reports, log sequencing, hourly re-check |
| postgres | PostgreSQL 16 | Records: accounts, cases, documents, fingerprints (encrypted), verdicts, custody events, the transparency log |
| seaweedfs | SeaweedFS with the S3 API | Write-once storage of originals, copies, page images and reports (Object Lock, COMPLIANCE mode) |
| valkey | Valkey | Job queue and short-lived storage for public check photos |
| openbao | OpenBao | Key vault: the key-encryption key, the seal signing key, the log signing key, the HMAC field key |
| clamav | ClamAV | Virus scan of every uploaded file |
| tsa | A local RFC 3161 test service | Timestamps for intake records (a test authority, not a trusted one) |
| migrate, storage-init, openbao-init | Short start-up jobs | Database migrations, bucket and lock setup, vault start and unseal |

## 4.3 Backend modules

Table: Backend modules in the `app/` package

| Module | Responsibility |
|---|---|
| `auth` | Sign-in, TOTP enrolment and checks, backup codes, sessions, lockout, password change |
| `access` | Roles, case membership checks, the access matrix, two-person approvals |
| `cases` | Cases and members |
| `evidence` | Upload checks, storage, encryption of objects, versions, legal hold, archive |
| `crypto` | Key management through OpenBao, envelope encryption, encrypted database fields |
| `seal` | Signed intake records, RFC 3161 timestamps, public keys |
| `ledger` | Merkle transparency log, tree heads, inclusion and consistency proofs, checker, exports |
| `custody` | Custody event search and per-document timelines |
| `legalhash` | Image cleaning, OCR, field extraction, normalization, F, N and V, the verdict rules, the signed model registry |
| `verify` | The verify API, re-runs, QR-sealed copies, the public check |
| `investigate` | Tamper window and date checks |
| `reports` | Forensic report and Section 63 draft: PDF rendering, manifests and signatures |
| `admin` | Account management for the Admin, with no evidence access |

Other folders:
- `ml/`: the dataset generator, training code, evaluation code and baselines.
- `tools/`: demo, attack and offline verification scripts.
- `frontend/`: the web app.

## 4.4 Data flow diagrams

The data flow diagrams use Gane and Sarson notation:
- yellow boxes are external entities;
- blue rounded boxes are processes;
- green open boxes are data stores.

![Figure: DFD Level 0: the whole system as one process with seven external entities](../cca/diagrams/fig4_dfd_level0.png)

Level 0 shows seven external entities:
- the five staff roles, who use a browser;
- the public verifier, who has no account;
- the time-stamp authority, which supplies a signed time for each intake record.

![Figure: DFD Level 1, part A: processes 1.0 to 4.0](../cca/diagrams/fig5a_dfd_level1.png)

![Figure: DFD Level 1, part B: processes 5.0 to 7.0](../cca/diagrams/fig5b_dfd_level1.png)

Table: Level 1 processes

| No. | Process | What it does |
|---|---|---|
| 1.0 | Authenticate users and manage accounts | Password and one-time code, sessions, lockout, account administration |
| 2.0 | Manage cases, approvals and holds | Cases and members, two-person approvals, legal hold, archive |
| 3.0 | Take in and seal a document | Checks, virus scan, SHA-256, encryption, write-once storage, seal and timestamp |
| 4.0 | Read and fingerprint a document | Image clean-up, OCR, field extraction, keyed fingerprints, narrative and visual hashes |
| 5.0 | Issue a QR-sealed copy | A Supervisor issues a PDF with a signed QR, built from the sealed original |
| 6.0 | Verify a copy | Staff check or public check, verdict and record |
| 7.0 | Log, audit and investigate | Merkle log, proofs, consistency checks, tamper window |

![Figure: DFD Level 2: decomposition of process 6.0, verify a copy](../cca/diagrams/fig6_dfd_level2.png)

Table: Level 2 processes of "Verify a copy"

| No. | Process | What it does |
|---|---|---|
| 6.1 | Receive and guard the file | Access or rate check, type, size and page limits, virus scan |
| 6.2 | Find the sealed record | Staff: the chosen document version. Public: read the QR, check its signature and match it to an issued copy |
| 6.3 | Read the copy | Image clean-up, OCR, redaction check |
| 6.4 | Compare with the original | Exact match, critical fields, narrative wording, stamps and signatures, page count |
| 6.5 | Decide and record the verdict | Apply the verdict rules, save versions and thresholds, log the event |
| 6.6 | Prepare the answer | Staff: full change list. Public: one fixed message |

## 4.5 Data stores

Table: Data stores

| ID | Store | Technology | Main contents |
|---|---|---|---|
| D1 | Accounts and sessions | PostgreSQL | users, backup codes, sessions |
| D2 | Cases and approvals | PostgreSQL | cases, members, approval requests, legal holds |
| D3 | Evidence files | SeaweedFS (write-once) | encrypted originals, copies, page images, report PDFs; an encrypted quarantine bucket |
| D4 | Document records | PostgreSQL | documents, versions, storage objects, wrapped data keys, seals, timestamps, OCR results and field maps (encrypted) |
| D5 | Verification records | PostgreSQL | candidate copies, verdicts, QR-sealed copies and requests, public checks, integrity checkpoints |
| D6 | Custody and transparency log | PostgreSQL and export files | custody events, log leaves, signed tree heads, alerts; daily signed tree head files |
| D7 | Short-lived photo store | Valkey | public check photos, deleted when the check ends |

Table: Key data elements

| Element | Type | Meaning and rule |
|---|---|---|
| `users.password_hash` | text | Argon2id hash. The password is never stored |
| `document_versions.sha256` | 64 hex characters | Hash of the exact uploaded bytes |
| `storage_objects.retain_until` | date and time | End of the write-once retention |
| `object_keys.wrapped_key` | text | Data key encrypted by a key that never leaves OpenBao |
| `seals.signature` | base64 | Ed25519 signature over the intake record |
| `field_maps.record` | encrypted JSON | Fields, normalized values and keyed fingerprints |
| `verdicts.verdict, severity` | code | Identical, Equivalent, Tampered, Inconclusive; Major or Minor |
| `qr_copies.copy_id` | QC-XXXX-XXXX | Printed copy identifier |
| `public_checks.ip_tag` | 16 characters | Keyed hash of the address. The address itself is not stored |
| `custody_events.event_type` | code | What happened, with actor, role, time and reason; never document content |
| `tree_heads.root_hash` | 64 hex characters | Merkle root at a tree size, signed |

## 4.6 Behaviour: sequence and state

![Figure: UML sequence diagram of a public check of a paper copy, with alternative flows and polling](../cca/diagrams/fig7_sequence.png)

**Normal flow of a public check:**
1. The visitor opens the check page and sends one photo of each page.
2. The API checks the rate, file type, size and page limits, and scans for viruses.
3. The photos are kept for a short time. A check record is created, a job is queued, and a random token is returned.
4. The worker reads the QR, checks its signature, and matches it to an issued copy and the current seal.
5. The worker reads the page text and compares it with the sealed original. It compares the content, not just the QR.
6. It stores the verdict, one result, a custody event and a checkpoint, then deletes the photos.
7. The page polls with the token and shows one fixed message.

Table: Alternative and error flows of a public check

| Case | System behaviour | What the visitor sees |
|---|---|---|
| File type or size not accepted, or infected | Refused; event logged; infected file quarantined | "This file could not be accepted. Send one photo, or one PDF, of the page." |
| Too many checks from one address, or queue full | Refused with status 429 | "Too many checks from this address. Wait a minute and try again." |
| Virus scanner or a service down | Fail closed: nothing is accepted | "The check is not available just now. Please try again later." |
| No Pramaan QR on any page | Outcome `no_qr` | "No QR code was found on this page." |
| Forged, unknown or mismatched QR | Outcome `qr_invalid` | "This QR code is not valid." |
| Real QR copied onto a changed or different page | The content comparison finds the change | "A critical field was changed." |
| Minor wording change only | Outcome `minor_change` | "A minor change was found compared with the sealed record." |
| Photo too unclear | Outcome `unreadable` | "We could not check this copy. Please take a clearer photo of the whole page." |
| Unknown or expired token | Status 404 | "This check was not found. It may have expired." |

![Figure: State diagram of one public check](../cca/diagrams/fig8_state_public_check.png)

![Figure: State diagram of a two-person approval request](../cca/diagrams/fig9_state_approval.png)

## 4.7 Technology stack

Table: Technology choices and reasons

| Area | Choice | Reason |
|---|---|---|
| Backend | Python 3, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Same language as the ML code; typed request schemas; automatic OpenAPI documentation |
| Database | PostgreSQL 16 | Reliable; per-role grants make log tables append-only for the app |
| Storage | SeaweedFS (S3 API, Object Lock) | Write-once originals. MinIO was rejected: its community repository is archived |
| Queue | Valkey with Celery | Background jobs. Valkey replaces Redis, whose server moved to a source-available licence |
| Keys | OpenBao | Same API as HashiCorp Vault under an open licence (MPL-2.0). Vault moved to the Business Source License |
| OCR | PP-OCRv5 mobile through RapidOCR and ONNX Runtime | Won the benchmark on our data. Surya was rejected because its weights restrict commercial use |
| AI | PyTorch and Transformers for training; ONNX Runtime for use; MuRIL base (Apache-2.0) | All licences allow commercial use; CPU only |
| Images | OpenCV, imagehash, Pillow | Page alignment and perceptual hashes |
| Cryptography | `cryptography` (pyca), `argon2-cffi`, `pyotp`, `asn1crypto` | Standard, reviewed libraries. No home-made cryptography |
| PDFs | ReportLab, pypdfium2 | Forensic reports and drafts; page rendering |
| Frontend | React, TypeScript, Vite, Tailwind CSS | Fast, typed, works on phone screens |
| Quality | pytest, Vitest, Bandit, Semgrep, pip-audit, npm audit, gitleaks | One script (`tools/ci.py`) runs them all, also on GitHub CI |
| Deployment | Docker Compose | One command starts every service |

Every library and model is listed with its licence in `docs/LICENCES.md`. A summary is in Appendix C.
