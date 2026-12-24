# Appendix A: Glossary

Table: Terms used in this report

| Term | Meaning |
|---|---|
| Ablation | A test that switches parts of a method off to see what each part adds |
| AES-256-GCM | A standard encryption method that also detects any change to the encrypted data |
| Argon2id | A slow, memory-hard way to store passwords so they are hard to crack |
| ASVS | OWASP Application Security Verification Standard, a checklist of security requirements |
| AUC | Area under the ROC curve. 1.0 means perfect separation, 0.5 means a coin toss |
| BNS, BNSS, BSA | Bharatiya Nyaya Sanhita, Bharatiya Nagarik Suraksha Sanhita and Bharatiya Sakshya Adhiniyam, India's criminal laws in force from 1 July 2024 |
| Capture | How a copy was made: a digital PDF, a scan or a phone photo |
| Chain of custody | The record of who handled a piece of evidence, when, and why |
| Consistency proof | A proof that a newer version of a log only adds to an older one |
| Critical field | One of 31 legal facts (dates, names, numbers, sections and others) checked exactly |
| Custody event | One logged action on a document: who, what, when and why, never content |
| Ed25519 | A modern digital signature scheme |
| Envelope encryption | Each file has its own key, and that key is itself encrypted by a master key |
| Equivalence trap | An honest copy that looks different (font, spacing, format) but says the same |
| F, N, V | The three parts of the Legal Hash: fact check, story check, stamp check |
| False alarm | An honest copy reported as Tampered |
| FIR | First Information Report, the first police record of a reported offence |
| Hamming distance | The number of bits that differ between two bit codes |
| HMAC | A hash computed with a secret key, so only the key holder can make or check it |
| Homoglyph | A character that looks like another, such as a Cyrillic "a" in place of a Latin "a" |
| Inclusion proof | A proof that one entry is in a Merkle tree log |
| Inconclusive | The verdict when nothing clearly changed but some critical items could not be read |
| IO | Investigating Officer |
| Legal Hash | Pramaan's hybrid fingerprint of a legal document: S, F, N and V |
| Merkle tree | A tree of hashes whose root changes if any entry changes |
| MuRIL | A language model trained on English and Indian languages |
| Normalization | Turning values into one standard form, so harmless format changes disappear |
| Object Lock (COMPLIANCE) | Storage rule that refuses deletes and changes until a set date |
| OCR | Optical character recognition: reading text from an image |
| OpenBao | An open-source key vault |
| pHash | A perceptual hash: a fingerprint of how an image looks |
| QR-sealed copy | An official copy with a signed QR code that anyone can check |
| RFC 3161 | The standard for signed timestamps from a time-stamp authority |
| Seal | The signed and timestamped intake record of a document version |
| Signed tree head | A signed statement of a log's size and root hash at one time |
| STRIDE | A way to list threats: Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege |
| Tamper window | The time between the last check that found a document unchanged and the first that found it changed |
| Tamper-evident | Changes cannot be hidden: they are detected, even if they cannot be prevented |
| TOTP | A six-digit one-time code from an authenticator app, changing every 30 seconds |
| Triplet loss | A training method that pulls similar examples together and pushes different ones apart |
| Two-person rule | A risky action needs one person to ask and a different person to approve |

# Appendix B: Access Summary

The full table of every API route against every role is `docs/ACCESS_MATRIX.md`. It is generated from the code, and a test checks every cell. "Member" means the user must also be a member of the case.

Table: What each role can do

| Action | IO | Supervisor | Court Clerk | Auditor | Admin |
|---|---|---|---|---|---|
| Create a case | Yes | No | No | No | No |
| Add a member to a case | Member | Member | No | No | No |
| Upload a document or a new version | Member | Member | No | No | No |
| Read a document, its fields and its seal | Member | Member | Member | No | No |
| Verify a copy, see the change list | Member | Member | Member | No | No |
| Ask for a QR-sealed copy | Member | No (issues directly) | No | No | No |
| Issue or decline a QR-sealed copy | No | Member | No | No | No |
| Download an issued QR-sealed copy | Member | Member | Member | No | No |
| See the date checks | Member | Member | Member | No | No |
| Make a forensic report | Member | Member | Member | No | No |
| Make a Section 63 draft | Member | Member | No | No | No |
| Place a legal hold, ask to archive | Member | Member | No | No | No |
| Approve a hold release or archive | No | Member (not the asker) | No | No | No |
| See the tamper window and custody timeline | Member | Member | Member | Yes | No |
| Read the transparency log and proofs | No | No | No | Yes | No |
| Manage accounts | No | No | No | No | Yes |
| Use the public check page | Anyone, without an account | | | | |

# Appendix C: Licences

Every library, model and tool is listed with its licence in `docs/LICENCES.md`. Only licences that allow commercial use were accepted. The main components:

Table: Licences of the main components

| Component | Licence | Use |
|---|---|---|
| FastAPI, Pydantic, SQLAlchemy, Alembic | MIT | Backend |
| PostgreSQL | PostgreSQL licence | Database |
| psycopg 3 | LGPL-3.0 | Database driver |
| Celery | BSD-3-Clause | Background jobs |
| Valkey | BSD-3-Clause | Job queue |
| SeaweedFS | Apache-2.0 | Write-once storage |
| OpenBao | MPL-2.0 | Key vault |
| ClamAV | GPL-2.0 | Virus scan, run as a separate service |
| nginx | BSD-2-Clause | Web server |
| cryptography (pyca) | Apache-2.0 or BSD-3-Clause | Cryptography |
| argon2-cffi, pyotp, asn1crypto | MIT | Passwords, one-time codes, timestamps |
| PP-OCRv5 models, RapidOCR | Apache-2.0 | OCR |
| ONNX Runtime | MIT | Running the models |
| PyTorch | BSD-3-Clause | Training |
| Hugging Face Transformers | Apache-2.0 | Training |
| MuRIL base (google/muril-base-cased) | Apache-2.0 | Base of both trained models |
| OpenCV, imagehash, Pillow, NumPy | Apache-2.0, BSD-2-Clause, MIT-CMU, BSD-3-Clause | Images |
| React, Vite, Tailwind CSS | MIT | Web app |
| ssdeep | GPL-2.0-or-later | Evaluation baseline only, never shipped |
| OWASP ASVS 5.0.0 text | CC BY-SA 4.0 | Checklist, with attribution |

**Rejected for their licence:**
- HashiCorp Vault (Business Source License);
- Redis server 7.4 (source-available licence);
- Surya OCR weights (restricted for commercial use);
- LayoutLMv3 (non-commercial licence; decision D9).

MinIO was rejected because its community repository is archived.

# Appendix D: Security Checklist Status (OWASP ASVS 5.0.0, Level 2)

Table: ASVS status by chapter (4 December 2026)

| Chapter | Items | Done | Planned | Not applicable | Accepted gap |
|---|---|---|---|---|---|
| V1 Encoding and Sanitization | 27 | 14 | 1 | 12 | 0 |
| V2 Validation and Business Logic | 11 | 11 | 0 | 0 | 0 |
| V3 Web Frontend Security | 19 | 13 | 4 | 1 | 1 |
| V4 API and Web Service | 10 | 4 | 0 | 6 | 0 |
| V5 File Handling | 9 | 7 | 0 | 2 | 0 |
| V6 Authentication | 35 | 27 | 0 | 7 | 1 |
| V7 Session Management | 18 | 15 | 0 | 3 | 0 |
| V8 Authorization | 7 | 6 | 0 | 1 | 0 |
| V9 Self-contained Tokens | 7 | 1 | 5 | 1 | 0 |
| V10 OAuth and OIDC | 29 | 0 | 0 | 29 | 0 |
| V11 Cryptography | 14 | 13 | 0 | 1 | 0 |
| V12 Secure Communication | 9 | 3 | 0 | 1 | 5 |
| V13 Configuration | 13 | 13 | 0 | 0 | 0 |
| V14 Data Protection | 9 | 8 | 1 | 0 | 0 |
| V15 Secure Coding and Architecture | 13 | 10 | 3 | 0 | 0 |
| V16 Security Logging and Error Handling | 16 | 13 | 2 | 0 | 1 |
| V17 WebRTC | 7 | 0 | 0 | 7 | 0 |
| **Total** | **253** | **158** | **16** | **71** | **8** |

**The eight accepted gaps:**
- five in secure communication: no publicly trusted certificate on the local demo, and plain HTTP between containers on the internal network;
- one in web frontend security: separate applications on separate host names;
- one in authentication: no breached-password service is used (common passwords are refused instead);
- one in logging: logs are not sent to a separate system (signed tree heads are exported instead).

Each item, with its reason, is in `docs/ASVS_CHECKLIST.md`.

# Appendix E: Short User Guide

**Start and sign in**
1. Start Docker Desktop. Run `start.cmd` in the project folder.
2. Open `https://127.0.0.1:8443` and accept the local certificate.
3. Enter the user name and password, then the six-digit code from the authenticator app.

**As the Investigating Officer**
1. Open **Cases**, type a title in "New case title" and press **Create case**.
2. In the **Members** panel, add the Supervisor and the Court Clerk with **Add to case**.
3. Press **Upload a document**, choose the type and the file, and press **Upload and read**.
4. Open the document. Check the write-once badge, the **Seal** box and the "Critical fields" list.

**To check a copy (IO, Supervisor or Court Clerk)**
1. On the document page, press **Verify a copy**.
2. Choose the copy's PDF, or one photo per page, and press **Check the copy**.
3. Read the verdict. In **What differs**, click a row to see the change on both pages.
4. Press **Forensic report** to make a signed PDF.

**As the Supervisor**
1. On the dashboard, issue or decline QR-sealed copy requests, then download the PDF.
2. In **Approvals**, approve or reject requests from other people.

**Public check (anyone)**
1. Open `https://127.0.0.1:8443/check`.
2. Press **Choose photos or a PDF** (or **Take a photo** on a phone), then **Check this copy**.
3. Read the one-line answer.

**As the Auditor**
1. Open **Audit log**. Filter custody events, read tree heads and alerts.
2. Press **Run a check**, or check one entry with **Check the proof**.

**Offline checks**
- A seal: `tools/verify_seal.py`.
- A report: `tools/verify_report.py` with the PDF, its manifest and the public keys.
- The log: `tools/verify_ledger.py`.

**Stop**
- Run `start.cmd -Stop` or `docker compose stop`. Never run `docker compose down -v`: it deletes all evidence and data.

# Appendix F: Document Map

Table: Where to find more detail in the repository

| Topic | Document |
|---|---|
| The problem and the agreed scope | `PROBLEM_STATEMENT.md`, `PROJECT_BRIEF.md`, `docs/SCOPE.md` |
| The build plan and phase cards | `BUILD_PLAN.md`, `PHASES.md` |
| What was built, test results, known issues | `PROGRESS.md` |
| Every decision with its reason | `DECISIONS.md` |
| The Legal Hash specification | `LEGAL_HASH_SPEC.md`, `docs/TAMPERING_DEFINITION.md`, `docs/CRITICAL_FIELDS.md` |
| Security and forensic rules | `SECURITY_FORENSICS.md`, `docs/THREAT_MODEL.md`, `docs/KEY_MANAGEMENT.md` |
| Transparency log and custody | `docs/TRANSPARENCY_LOG.md`, `docs/CUSTODY.md` |
| Architecture | `ARCHITECTURE.md` |
| Requirements | `docs/REQUIREMENTS.md` |
| Literature and novelty | `docs/LITERATURE.md`, `docs/NOVELTY.md`, `docs/CITATION_CHECK.md` |
| Dataset | `docs/DATASET.md`, `dataset_v3/README.md` |
| Models | `docs/MODEL_CARD.md` |
| All measured results | `docs/RESULTS.md`, `docs/OCR_BENCHMARK.md`, `docs/VERIFY_RESULTS.md`, `docs/FIELD_EXTRACTION.md` |
| Attack demo | `docs/ATTACK_DEMO.md` |
| Access rules | `docs/ACCESS_MATRIX.md` |
| Security checklist | `docs/ASVS_CHECKLIST.md` |
| Licences | `docs/LICENCES.md` |
| How to test and demonstrate | `docs/TESTING_GUIDE.md`, `docs/DEMO_SCRIPT.md`, `docs/WALKTHROUGH.md` |
| Presenter guides | `docs/presenter/` |
