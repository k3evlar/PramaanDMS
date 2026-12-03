# Progress Tracker

Update this at the end of every phase.

## Status

| Phase | Name | Status | Date done | Notes |
|---|---|---|---|---|
| 1 | Scope, tampering definition, literature, novelty | Done, awaiting sign-off | 2026-10-24 | All 4 exit criteria met: 5 docs written and committed; citations real (79 checked against Crossref and arXiv: 57 match, 16 resolve, 6 government links block automated access, 0 not found; `docs/CITATION_CHECK.md`); gap in 3 sentences or fewer; field list agreed (D55). The Phase 1 test asks a team member to confirm the spot-check: sign `docs/CITATION_CHECK.md` |
| 2 | Threat model, requirements, licences | Done | 2026-10-16 | All 4 exit criteria met and checked by 256 automated doc tests. Human items listed in the log |
| 3 | Project setup | Done | 2026-10-24 | All 4 exit criteria met: 8 of 8 services healthy; `/health` ok for all 5 dependencies; GitHub CI green (e28470f, 9 of 9); a fresh Windows clone with empty volumes runs by the README alone (after the D101 line-ending fix) |
| 4 | FIR-Tamper dataset v1 | Done, human re-check open | 2026-10-24 | All 4 exit criteria met for v3: same seed gives byte-identical files (1,402 of 1,402, captures included; test added); 230 originals and 6,560 labelled versions against the adjusted target (D100); every class in every split; split hashes in `docs/DATASET.md`. Still required before research use: the human 10% re-check (1,968 rows) and the official text for 14 BNS section numbers (`docs/CITATION_CHECK.md`) |
| 5 | Evidence intake (basic) | Done | 2026-10-24 | All 4 exit criteria met on real services: end-to-end upload stores SHA-256; a locked original cannot be overwritten or deleted (COMPLIANCE, even by the admin identity); a `document.uploaded` custody event is recorded; unit tests pass in CI. 9 of 9 integration tests pass locally (they need Docker, so CI does not run them). Fixes in D99 |
| 6 | OCR pipeline | Done, photo weak spot accepted | 2026-10-25 | Engine chosen with benchmark table (`docs/OCR_BENCHMARK.md`, D103); OCR runs as a background job storing words, boxes and confidences (real stack); tests pass; licence note written; committed. Photo bar not met and accepted by the owner as a known weak spot (D104): train/val 0.946, held-out test_unseen 0.828 critical exact on simulated photos |
| 7 | Fact check (field fingerprint) | Done | 2026-10-25 | All 3 exit criteria met on clean input, each run once on the held-out splits: extraction accuracy measured and recorded (1.0 on clean text for train, val, test and test_unseen; through OCR 0.992 to 1.0 digital and scan, 0.922 photo on test_unseen pages); 0 of 1,860 equivalence traps changed; 1,175 of 1,175 single-character field edits caught. Through OCR, format-only copies often show false changes (`docs/FIELD_EXTRACTION.md` section 4): input for Phase 8 |
| 8 | Verify v1 | Done | 2026-11-02 | All 3 exit criteria met: all four verdicts (and Not supported) reached on dataset copies, in the val evaluation and through the real stack; all 211 Tampered results on val name the field and its page and box; 12 of 12 re-runs on the stack and every re-run test match. Val at min_conf 0.80: Tampered caught 0.57 / 0.64 / 0.62, false alarm on honest copies 0.02 / 0.09 / 0.13, Inconclusive on honest copies 0.29 / 0.37 / 0.46 (digital / scan / photo, `docs/VERIFY_RESULTS.md`). Narrative wording, stamps and annotations are not compared yet |
| 9 | Basic UI (working demo milestone) | Built, exit open: owner's phone run and recording | | Live Verify screen, result page and change view on the real API (D116 to D118). Checked on the real stack in a headless browser at phone width (390 px, no sideways scroll) and laptop width with dataset copies, including a simulated photo set: Tampered (Major) on the date of report, boxed on both pages. Still to do by the owner: verify a real phone photo on a real phone (`docs/DEMO_SCRIPT.md`) and save the recording |
| 10 | Real capture set and augmentation | Tools built, exit open: real captures (0 of 400) | | Augmentation pipeline and capture tools built and tested (D119 to D121). Full-dataset augmentation reproducible: two full runs (13,122 pages) gave the same manifest SHA-256. Capture set rule recorded and enforced in code. Real photos wait for the team (`docs/CAPTURE_GUIDE.md`) |
| 11 | Baselines | Done on val; test run is in Phase 27 | 2026-11-10 | All 6 baselines (SHA-256, ssdeep, TLSH, pHash, OCR text diff, MuRIL cosine) run on the same set, the Phase 8 val sample (501 copies), with shared metrics; results tables written from real runs with every run command (`docs/RESULTS.md` section 1). Owner choice: test stays untouched until Phase 27 (D123). No baseline separates changed from honest copies (AUC 0.40 to 0.53); verify v1 is already ahead. Not merged to `main` |
| 12 | Narrative hash model | Done on val; test run is in Phase 27 | 2026-11-12 | All 3 exit criteria met on the val sample: narrative edit recall 0.925 (74 of 80) with false alarm 0.013 (2 of 159), hash with negation and word-swap checks; beats plain embedding cosine (AUC 0.960 against 0.753; 0.738 recall at 0.031 false alarm); model card written. Trained on CPU (D125), shipped as ONNX (D126), word-swap check added (D127). Not merged to `main` |
| 13 | Smarter field extraction | Done on val; test run is in Phase 27 | 2026-11-12 | Both exit criteria met on the val sample: field accuracy 0.9753 (Phase 7 rules) to 0.9777 with the tagger, photo 0.9393 to 0.9464, both recorded; conflicts keep the rule value, flagged and capped at confidence 0.5 (could not verify), tested. Small gain (D128); shipping decided in Phase 15 (D129). Not merged to `main` |
| 14 | Stamp and signature check | Done on val; test run is in Phase 27 | 2026-11-12 | Both exit criteria met on val (30 bases, 990 copies): seals and signatures caught 76 of 90 (stamp removed 24/24, court stamp 24/24, signature swapped 21/21, stamp swapped 7/21) with false alarm 3.6% on honest copies (photos 8.1%); every change is a change list entry with its box on both pages. Pen marks are not caught (0 of 90, D131). Not merged to `main` |
| 15 | Final verdict logic and model integrity | Done on val; test run is in Phase 27 | 2026-11-12 | All 3 exit criteria met: the full Legal Hash (F+N+V) runs end to end through the UI on the real stack (11 of 11 dataset copies right, verdict and severity, every re-run the same); ablation recorded on val (0.846 caught against 0.611 for verify v1, false alarm 0.109 against 0.083); a swapped model and an edited config are both refused (tests). D132 to D135. Not merged to `main` |
| 16 | Authentication | Built; independent AI review done and its 7 findings fixed (2026-11-25); a team member's review is still the BUILD_PLAN gate | 2026-11-12 | Password (Argon2id) plus TOTP for every account, backup codes, lockout, server-side sessions with idle and absolute limits, CSRF header, every step a custody event (D136 to D139). Checked on the real stack: 16 of 16 API checks, 11 of 11 browser checks, lockout logged. ASVS: 38 of 45 Phase 16 items Done, 6 moved to Phases 17 and 22, 1 accepted gap |
| 17 | Access control and insider controls | Done | 2026-11-13 | All 3 exit criteria met: every access matrix cell tested (229 tests over 43 routes and 5 roles, IDOR on every case route); Admin evidence access refused and logged (tests and stack); two-person rule on role grants and account resets, and the actions of later phases refused until built on the same module. Real stack: 17 of 17 checks. ASVS: 13 of 14 Phase 17 items Done (D140 to D142) |
| 18 | Encryption and keys | Done | 2026-11-25 | All 3 exit criteria met on the real stack: every stored file and page image encrypted (raw objects read), rotation through two people with no data loss (also after a full restart), no keys in code, `.env` or compose. Document content in the database encrypted too (threat T15). Independent AI review: 6 findings fixed or documented. **Back up the OpenBao volume and unseal key** (D145 to D148) |
| 19 | Sealing | Done | 2026-11-26 | Both exit criteria met on the real stack: a new upload gets an Ed25519-signed intake record (OpenBao key `pramaan-seal`) whose signature verifies, and an RFC 3161 token from the local test TSA that verifies against the TSA certificate (also with `openssl ts -verify`); a changed seal fails in tests and in the offline tool. With the TSA stopped the upload shows "timestamp pending" and is stamped after it restarts. **The default TSA is a local test TSA, not a trusted authority.** Seal key rotation needs two people and old seals still verify (D149 to D155) |
| 20 | Transparency log | Done | 2026-11-27 | All 3 exit criteria met on the real stack: a direct edit and a delete of custody rows were flagged by the checker; inclusion and consistency proofs verify with `tools/verify_ledger.py` (a changed proof fails); a daily signed tree head file is written to `data/sth_exports`. Two-person rotation of `pramaan-ledger` works and old heads still verify (D156 to D161). No UI (Phase 26) |
| 21 | Chain of custody, legal hold, archive | Done | 2026-11-27 | All 3 exit criteria met on the real stack: the custody timeline lists every event of an uploaded FIR with labels and log indexes; a hold blocks archive; a release asked and approved by the same person is refused, then done by two people; the archived document still opens, verifies and refuses a new version; no DELETE, PUT or PATCH route exists |
| 22 | App hardening | Done | 2026-11-27 | All 3 exit criteria met on the real stack: HTTPS on 8443 with the security headers and an enforced CSP (zero violations on 7 live screens in headless Chrome); EICAR built in memory was refused with `virus_found` and is in the encrypted `pramaan-quarantine` bucket; scanners in CI clean. Rate limits, per-address client address, PDF decompression guard, log scrubbing, session list and Clear-Site-Data built (D168 to D178). Limits: hops inside Docker stay plain HTTP (D169); the session list has no screen yet |
| 23 | QR-sealed copy | Done except the real phone (pending owner) | 2026-11-27 | Exit criteria met on the real stack with a simulated print and phone photo: a pen edit of the FIR number gave "A critical field was changed." on the public page and the Court Clerk saw `fir_number`; a forged QR gave "This QR code is not valid."; a replayed QR gave the critical-change message. The real phone run is the owner's. Public checks are rate-limited (nginx and app) and logged with a keyed address hash; photos are deleted when the check ends (D187 to D193) |
| 24 | Tamper window | Done | 2026-11-27 | Both exit criteria met on the real stack and in a scripted test: three demo users, two QR-sealed copies, good and bad checks gave the right window (from the last good public check to the first bad one) and the right people; every event in the window had a log proof that checked out (3 of 3 on the stack). Checkpoints at every staff verify, public check, copy issue and download, plus an hourly bounded re-check of stored originals (D194 to D197) |
| 25 | Backdating checks | Done (unit tests and a dataset run; full CI and the real stack not run in this phase) | 2026-12-03 | Rules L1, L2, T1 to T4 and S1 with positive and negative tests (13 tests). False flag rate on 230 clean base documents: 0 of 230, which says little for L1 and L2 (dates all after July 2024) and T2 was not measurable. Panel on the document page, forensic report section, access matrix row (D211 to D217) |
| 26 | Reports and UI polish | Done except the real phone (pending owner) | 2026-12-01 | Signed forensic report and Section 63 draft generate and verify on the real stack (server route and offline tool; one changed byte fails). Every role completes its main task in a scripted UI test, and all 62 role and page views (1280 px and an emulated 390 px phone) opened with no sideways scroll, no CSP violation and no script error. No screen of the live build shows demo data. The real phone run is the owner's (D198 to D210) |
| 27 | Evaluation and security testing | Done (real captures cut; false alarms worse on test) | 2026-12-04 | Test sample run once at the signed thresholds (commit `e05bb28`): 0.873 of changed copies caught (288 of 330), 0.301 false alarm on honest copies (47 of 156), against val 0.846 and 0.109; all scan and photo numbers are simulated captures. Ablation, 6 baselines, per capture and kind of change, localisation and latency in `docs/RESULTS.md` section 7. Adversarial tests (section 8), attack demo A to E all caught on the real stack, ZAP 0 High (section 9) (D218 to D227) |
| 28 | Wrap up | Not started | | |
| S | Contradiction check (stretch) | Not started | | |

## Phase log

(Add an entry per phase: what was built, how to run it, test results, known issues, what's next.)

### Phase 1: Scope, tampering definition, literature, novelty (2026-10-14, partly done)

**Built (documents only, no code):**

| File | What it is |
|---|---|
| `docs/SCOPE.md` | Problem, 6 roles (can and cannot see), document types, languages, in and out of scope (10 new out-of-scope items), assumptions |
| `docs/TAMPERING_DEFINITION.md` | Exact definitions of the 4 verdicts, severity rule, the "reworded is Altered" principle, decision rules R1 to R7, 41 worked examples, 18 open questions (E1 to E18) |
| `docs/CRITICAL_FIELDS.md` | 27 fields with type, criticality, document types, English and Hindi labels and normalization rule; 8 rows added with reasons; one example per type |
| `docs/LITERATURE.md` | 79 verified sources under 12 headings, gap table, 13 unverified sources listed separately |
| `docs/NOVELTY.md` | Gap in 3 sentences, 5 contributions (new vs reused), 3 research questions, 6 hypotheses with metrics, negative result plan |

**Counts:**
- Worked examples: 41 (target 25+)
- Sources verified: 79, of which 45 on a primary page (publisher, arXiv, ACL Anthology, RFC Editor, NIST, official government or ISO page) and 34 from the DOI registry record plus an abstract index, because publisher sites blocked automated access
- Sources unverified (not cited): 13
- Fact check: the BNS, BNSS and BSA commencement date (1 July 2024, BNS section 106(2) excepted) was confirmed from MHA-hosted copies of Gazette notifications S.O. 848(E), 849(E) and 850(E)

**How it was checked:** citations were found by web search and confirmed by opening pages. Banned-word scan and em dash scan on all docs: clean.

**Exit criteria:**
- [x] All five docs written and saved. Commit skipped by owner decision (D28)
- [x] Every cited source verified; unsure items marked `TODO: verify` or moved to the unverified list
- [x] Research gap stated in 3 sentences (`NOVELTY.md` section 1)
- [ ] Critical field list agreed by the team (waiting on owner)
- [ ] Team member spot-checks 10 citations in a browser (waiting on owner). Suggest choosing mostly entries marked (R)

**Not done, needs the owner:**
1. `PHASES.md` says Phase 1 makes four docs; `BUILD_PLAN.md` lists five. Not fixed yet (owner asked to hold)

**Owner decisions on 2026-10-15:**
- `PROJECT_BRIEF.md` is the agreed scope. The check against the official SIH26190 text is skipped and its TODO removed from `SCOPE.md` (D27). `PROBLEM_STATEMENT.md` itself is unchanged
- Git steps skipped for now. Files are saved only. `git init` was done on `main`; nothing is committed and no `phase-01` branch exists (D28)

**Open questions for the owner:**
- `SCOPE.md` Q2 to Q4 (name for the QR copy, clerk upload rights, field names on the public page). Q1 resolved by D27
- `TAMPERING_DEFINITION.md` E1 to E18. Most important: E1 (Inconclusive can hide a clear edit), E3 (spacing), E5 (negation and narrative numbers labelled Minor), E6 and E7 (page changes), E8 (allowed annotations), E15 (redacted copies)
- `CRITICAL_FIELDS.md` Q1 to Q6 (honorifics, list order, narrative entities as F fields, address criticality, who collects Hindi forms)

**Known issues:**
- 19 `TODO: verify` items in `CRITICAL_FIELDS.md`, mostly Hindi labels, need real blank Hindi forms
- Surya OCR model weights use a modified AI Pubs Open Rail-M licence with commercial limits (seen on its README). Must be decided in Phase 2 against the no-non-commercial rule. PaddleOCR may be the safer choice
- Novelty claims ("not found in our search") are limited to the 79 sources and must be rechecked with a wider search before the paper

**Next:** owner answers the open questions, agrees the field list and does the citation spot-check. Phase 2 must not start until Phase 1 exit criteria are all ticked.

### Dataset task: FIR-Tamper v0, English (2026-10-15, part of Phase 4)

Done on the owner's request, before Phases 2 and 3. Phase 1 exit items (field list agreement, citation spot-check) were still open; the owner's task treated the 27-field list as agreed.

**Built:**

| Path | What it is |
|---|---|
| `ml/data/generator/` | Generator: invented data (`fakedata.py`), document model and print formats (`model.py`), narrative templates (`narrative.py`), base documents (`generate.py`), page layout and PDF drawing (`render.py`), 40 tamper and format classes (`tamper.py`), label computation (`labels.py`), simulated scan and photo (`capture.py`), build script (`build.py`), QA checks (`check.py`) |
| `tests/ml/test_dataset_generator.py` | 11 tests: same seed gives identical files, text layer agrees with labels, no real personal data, split by base document, every class gives its declared verdict on all 3 document types, page-removed severity, display formats, one-digit edits |
| `dataset/` | The built dataset: `base_docs/`, `tampered/`, `captures/`, `labels.csv`, `labels.json`, `splits/`, `manifest.json`, `qa/`, `README.md`, `templates/` |
| `docs/DATASET.md` | Dataset card with split hashes and Phase 4 exit status |
| `docs/LICENCES.md` | Started: libraries used by the generator, plus items flagged for Phase 2 |
| `ml/requirements-data.txt`, `.gitignore` | Pinned libraries; generated dataset folders ignored |

**How to run:**
```
.venv/Scripts/python -m pip install -r ml/requirements-data.txt
.venv/Scripts/python -m ml.data.generator.build --out dataset      (about 20 minutes with captures)
.venv/Scripts/python -m ml.data.generator.check --data dataset
.venv/Scripts/python -m pytest tests/ml
```

**Results (real runs, seed 20261015):**
- 60 base documents (24 FIR, 21 charge sheet, 15 statement), 900 versions, 2,700 samples, about 1.6 GB
- Split by base document: 42 / 9 / 9 documents (1,890 / 405 / 405 samples)
- 40 classes, every class in every split (2 to 22 versions per class per split)
- 33.3% of samples untouched or format-only
- Expected verdicts: Altered 1,680, Equivalent 840, Identical 60, Inconclusive 120
- QA: 0 label mismatches, 0 text-layer failures (860 PDFs read back), 0 personal-data problems, 0 split leaks
- Same seed built twice: identical dataset hash `fc5b2955...819d`
- pytest: 11 passed

**Bugs found and fixed during the build:**
- Pillow's PDF writer stamped the current time into files, which broke byte-identical rebuilds. Switched to ReportLab invariant mode (D37)
- A one-digit edit to a phone number could change the "10" prefix and produce a real-looking mobile number. The personal-data test caught it. Phone edits now leave the prefix alone
- Field boxes were split per word. Fixed so a multi-word value has one box per line

**Known issues and gaps:**
- Human 10% re-check not done: `dataset/qa/recheck_10pct.csv` (270 samples) needs a second person
- All base documents are 2 pages, so a removed page is always Critical; the Minor case of E6 is not covered
- Scan and photo are simulated, not real (D33)
- Not in v0:
  - Hindi
  - Devanagari digits
  - homoglyphs
  - zero-width characters
  - pen edits
  - partial captures
  - transliteration
  - QR swap
  - accused statements
- No official charge sheet or statement form could be downloaded. The FIR layout follows the field order of Meghalaya Police Circular 03/2024 Annexure-1 (`dataset/templates/SOURCES.md`)
- BNS section numbers are example values, their mapping to offences is not verified (D38)
- Labels for E1, E4, E5, E6, E7, E8, E15, Q3, Q4, Q5 follow the current drafts and are tagged; they change if the owner decides differently (D31)
- Phase 4 exit criteria not met (1,000 originals, 5,000 pairs, Hindi). Phase 4 stays open

### Phase 2: Threat model, requirements, licences (2026-10-16, done)

**Step 0: docs synced to the decisions locked before Phase 2 (D39 to D56).** English only; verdicts Identical, Equivalent (Format), Tampered (Major or Minor), Inconclusive; a clear edit beats unreadable fields; negation, page changes, narrative entities and section add or remove are Major; name order is Minor; honorifics stripped for matching; spacing rule by value type; annotations rule; redacted copies rejected; clerks verify only; Supervisors issue QR-sealed copies; public page shows one fixed message; backdating built last. Updated: `docs/TAMPERING_DEFINITION.md` (rewritten, 51 examples), `docs/CRITICAL_FIELDS.md` (rewritten, Hindi column removed, narrative entities added), `docs/SCOPE.md`, `docs/NOVELTY.md`, `docs/LITERATURE.md` (gap table Hindi column removed), `LEGAL_HASH_SPEC.md`, `PROJECT_BRIEF.md`, `ARCHITECTURE.md`, `PHASES.md`, `BUILD_PLAN.md` (dependency map: P26 -> P25 -> P27), `SECURITY_FORENSICS.md`. Not touched: `dataset/` and `docs/DATASET.md` (owned by the dataset teammate, D56).

**Built:**

| File | What it is |
|---|---|
| `docs/THREAT_MODEL.md` | Assets, actors, trust boundaries, 59 threats (STRIDE per component plus insider, AI and verification groups), each with mitigation, phase and test idea; component x STRIDE coverage matrix; accepted residual risks |
| `docs/REQUIREMENTS.md` | 40 functional, 14 non-functional and 8 security requirements, each with an acceptance test and phase; ASVS documentation sections 4.1 to 4.10; data and privacy; legal context checked against official texts; traceability to threats |
| `docs/LICENCES.md` | 67 components with licence, commercial use, how used, status and source, all checked on official pages on 16 October 2026 |
| `docs/ASVS_CHECKLIST.md` | OWASP ASVS 5.0.0 Level 2: all 253 L1 and L2 items with status and phase (Done 14, Planned 168, Not applicable 69, Accepted gap 2), generated from the official CSV |
| `docs/asvs/OWASP_ASVS_5.0.0_en.csv`, `docs/asvs/asvs_l2_status.json` | Official ASVS list (CC BY-SA 4.0) and our status file |
| `tools/asvs_checklist.py` | Generates and checks the ASVS checklist; refuses incomplete or invalid input |
| `tests/docs/test_phase2_docs.py` | 256 automated checks of the Phase 2 exit criteria and of the locked rules in the worked examples |
| `docs/NOVELTY.md` section 6 | Paper-worthy points: what is new, what is measured, compared against what |
| `DECISIONS.md` D39 to D66 | Locked decisions and Phase 2 design decisions with reasons |

**Stack changes forced by the licence check:** OpenBao instead of HashiCorp Vault (BUSL-1.1), SeaweedFS instead of MinIO (repository archived, no longer maintained), Valkey instead of Redis (RSALv2/SSPLv1), PaddleOCR and Tesseract instead of Surya (weights restricted), segno and pyzbar for QR, PyMuPDF avoided (AGPL), ssdeep for evaluation only (GPL). SeaweedFS Object Lock (compliance mode, legal hold) confirmed on its official wiki; Phase 5 must test it.

**How to run the checks:**
```
.venv/Scripts/python tools/asvs_checklist.py --check
.venv/Scripts/python -m pytest tests
```
Result on 2026-10-16: `267 passed` (256 Phase 2 doc tests plus 11 dataset generator tests).

**Exit criteria:**

| Exit criterion | Result | Evidence |
|---|---|---|
| STRIDE table covers all components plus the 3 special groups | Met | `test_coverage_matrix_has_every_component_and_stride_cell`, `test_special_groups_are_covered` (insider 7, AI 10, verification 7) |
| Every threat mapped to a phase | Met | `test_every_threat_is_complete_and_mapped_to_a_phase` (59 rows) |
| Every requirement testable | Met | `test_every_requirement_is_testable_and_phased` (62 requirements) |
| No licence blockers | Met | `test_no_licence_blockers` (67 rows), `test_rejected_components_are_not_in_the_architecture` |
| Definition of done: new decisions in DECISIONS.md, libraries in LICENCES.md | Met | D39 to D66; LICENCES.md |
| Definition of done: merged from a phase branch, `docker compose up` still works | Not applicable yet | Git paused (D28); no Compose until Phase 3 |

**Needs a human (not ticked):**

| Item | Suggested owner |
|---|---|
| Relabel the dataset to the locked rules: `B_BLUR_PLUS_EDIT` becomes Tampered with a "could not verify" list; `N_NEGATION`, `N_ENTITY`, `P_PAGE_ADDED`, `P_PAGE_REORDER` become Major; `R_REDACTED` becomes "not supported" (no verdict); all "Altered" become "Tampered" and "Critical" become "Major"; `A_MARGIN_NOTE` gets a flag; remove Hindi from `docs/DATASET.md` | Dataset teammate (ML and Legal Hash) |
| Spot-check 10 citations in `docs/LITERATURE.md` (Phase 1) | Frontend, reports and docs |
| Read the legal context table (REQUIREMENTS.md section 6) against the linked official PDFs; open the Indian Evidence Act 1872 for the exact section 65B wording (TODO: verify) | Security and forensics |
| Peer review of THREAT_MODEL.md and REQUIREMENTS.md by a second teammate (BUILD_PLAN "anyone can review"; not a gate, D54) | Security and forensics |
| Confirm each PaddleOCR model file's licence when downloaded | ML and Legal Hash (Phase 6) |

**Known issues:**
- DPDP Act sections 8 and 17 are not yet in force (phased commencement from 13 November 2025; about May 2027 by our arithmetic). The design follows section 8(5) anyway.
- Two ASVS items are accepted gaps for the demo: V12.2.2 (self-signed certificate) and V16.4.3 (no full log shipping; tree heads exported instead).
- FreeTSA publishes no terms or SLA; demo only (D64).

### Phase 3: Project setup (2026-10-16, partly done)

**Gate check:** Phase 2 exit criteria all met with test evidence; full suite passed (267) before starting. Carried forward because Phase 3 does not depend on them: dataset relabelling, 10-citation spot-check, legal table re-read, threat model peer review, PaddleOCR model licences.

**Built:**

| Path | What it is |
|---|---|
| `app/main.py`, `app/config.py`, `app/logs.py`, `app/health.py`, `app/health_cli.py`, `app/db.py`, `app/worker.py`, `app/version.py` | FastAPI skeleton: validated settings from env (placeholders and weak secrets refused, secrets never shown), JSON logs in UTC with request IDs and redaction, generic error responses, `/health/live` and `/health` (PostgreSQL, Valkey, SeaweedFS, OpenBao, ClamAV, in parallel with timeouts), Celery worker with JSON-only messages |
| `app/<module>/`, `ml/train`, `ml/eval`, `ml/registry` | Module layout from ARCHITECTURE.md, each package naming the phase that builds it |
| `alembic.ini`, `migrations/` | Alembic with an empty first revision `0001`, run as the schema owner |
| `docker/postgres/init/01-roles.sh` | Least-privilege roles: `pramaan_owner` (migrations), `pramaan_app` (runtime) |
| `docker/api.Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf` | Pinned base images, non-root users, nginx proxy that hides `/api/health` and the server version |
| `docker-compose.yml` | 8 services with health checks plus a one-shot `migrate` job; internal network; only the frontend published (127.0.0.1); required secrets; hardened app containers |
| `.env.example`, `tools/setup_env.py` | Placeholder template and the generator for `.env` and `docker/secrets/` |
| `frontend/` | React 19 + TypeScript + Vite 8 skeleton page with service status, 5 Vitest tests, pinned and locked dependencies |
| `tools/ci.py`, `.github/workflows/ci.yml`, `.gitleaks.toml` | One CI script for local and GitHub runs; actions pinned to SHAs; gitleaks checksum-verified |
| `requirements.txt`, `requirements-dev.txt` | Pinned Python dependencies |
| `tests/app/` (44), `tests/infra/` (60) | Settings, logging, API, health checks, worker, migrations, roles script, Compose, setup script, CI config, layout |
| Docs | `README.md` (run steps), `docs/LICENCES.md` (new components and images), `docs/ASVS_CHECKLIST.md` (23 Done), `docs/NOVELTY.md` (P9), `BUILD_PLAN.md` (stack and Node lines), `DECISIONS.md` D67 to D75 |

**How to run:** see `README.md` ("Run it" and "Develop and test").

**Test results (16 October 2026):**
- `pytest tests`: 384 passed (Phase 1 and 2 doc tests, dataset tests, and the new Phase 3 tests). One warning: Starlette's test client warns that its httpx support is deprecated.
- `python tools/ci.py`: 9 of 9 steps passed (pytest, ASVS check, frontend tests 5/5, frontend build, Bandit, Semgrep with 271 rules over 50 files and 0 findings, pip-audit, npm audit with 0 vulnerabilities, gitleaks). gitleaks still detects a planted test key.
- Real server smoke test: uvicorn started, `/health/live` returned 200 with a request ID, `/health` returned 503 naming each unreachable service, logs were JSON.

**Exit criteria:**

| Exit criterion | Result | Evidence |
|---|---|---|
| `docker compose up` brings all 8 containers to healthy | Not met | Docker is not installed on this machine. Static checks pass (`tests/infra/test_compose.py`: 8 services, health checks, pinned images, networks, secrets) and every image's health command was checked against its official source, but the stack has not run |
| `/health` returns OK | Not met | The endpoint works in-process (`tests/app/test_api.py`) and on a real server (returns 503 without services). "OK" needs the real services, so it needs Docker |
| CI passes with all security scanners running | Not met | The identical script passes locally, 9 of 9 steps. GitHub Actions has not run: git is paused (D28) and there is no remote |
| A fresh clone runs by following README alone | Not met | Needs git (clone) and Docker |

**Needs a human:**

| Item | Suggested owner |
|---|---|
| Install Docker Desktop (or Docker Engine in WSL), then run: `python tools/setup_env.py`, `docker compose up -d --build --wait`, `docker compose ps` (8 healthy), `docker compose exec api python -m app.health_cli` (exit 0). Report the output so the first two criteria can be ticked | Integration and backend |
| Turn git back on (D28), make the first commit, push to the private GitHub repo, and confirm the Actions run is green | Integration and backend |
| Fresh-clone test on a second machine following README only | Any teammate |
| Carried forward: dataset relabelling, citation spot-check, legal re-read, threat model peer review, PaddleOCR model licences | As listed in Phase 2 |

**Known issues:**
- Exit criteria above wait on Docker and git.
- During the smoke test a broad `taskkill` was used to stop the test server; it may also have closed other Python windows open at that time. No Python processes were running afterwards.
- Semgrep cannot share the app's environment (it downgrades a FastAPI dependency); it runs from its own environment (D68).
- Git commit is due once git is re-enabled (D28).

### Phase 4: FIR-Tamper dataset tools (2026-10-16, partly done)

**Gate check:** Phase 1 and 2 criteria met; `tools/ci.py` 9 of 9 after fixing one gitleaks false positive I introduced at the end of Phase 3 (the Valkey image name in the new LICENCES.md image table; the allowlist pattern now allows trailing whitespace, and a planted test key is still detected). Phase 3 stays open (Docker, GitHub CI, fresh clone).

**Scope (D76):** Phase 4 in PHASES.md is the dataset. The dataset in `dataset/` belongs to the dataset teammate (D56), so this session built the tools only. Nothing in `dataset/` or `docs/DATASET.md` was created or edited. **Docker split:** every Phase 4 item is pure logic (group A); there is no group B, so nothing here is "unverified until Docker" and no test is skipped for lack of Docker.

**Built:**

| Path | What it is |
|---|---|
| `ml/data/generator/labels.py` (rewritten) | Labels by the locked rules: Not supported for redacted copies (D47); a clear edit is Tampered with unreadable fields listed as "could not verify" (D41); Inconclusive only without a clear edit; Major for critical fields, sections added or removed, narrative entities, negation flips, page changes, stamps and signatures, notes over critical fields; Minor for wording, name order, the address field and margin notes (flagged) |
| `ml/data/generator/tamper.py` | 46 classes (10 new, D78), each tied to its worked example and decision |
| `ml/data/generator/model.py`, `narrative.py`, `render.py`, `build.py`, `check.py` | Honorifics stripped for matching (D48); IDs with an inner space print as tampered; complainant and witness names are narrative entities (D79); entity-bearing sentences; note over a field; Courier label fix (D81); new label columns `could_not_verify`, `flagged`, `rule_ref` |
| `ml/data/validate_labels.py` | Validator for any labels.csv: schema, values, locked rules (SEV, D41, D43, VIS, D46, D47, IDENT, TASK), class table, captures of one version, splits and leakage, files, split hashes; optional 10% re-check sample; read-only on the data |
| `tests/ml/test_locked_rules.py`, `tests/ml/test_validate_labels.py` | Locked-rule tests with a clean negative and a tampered case per rule, class vs worked example cross-check, every validator error kind, a generated dataset end to end |
| `tests/fixtures/labels_fixture/` | Hand-written 15-row labels.csv, marked as a test fixture (FIXTURE_README.txt), not part of the dataset |
| Docs | `DECISIONS.md` D76 to D81, `docs/NOVELTY.md` P10, `README.md` dataset tool commands |

**How to run:**
```
.venv/Scripts/python -m ml.data.generator.build --out <folder> [--no-captures]
.venv/Scripts/python -m ml.data.validate_labels --data <folder> --report <file> --sample-out <file>
```

**Test results (16 October 2026):** `tools/ci.py` 9 of 9 steps passed; pytest 484 passed, 0 skipped, 0 failed. Trial build (12 base documents, no captures): 0 label mismatches, 0 text-layer failures, 0 personal-data problems; validator PASS with all 3 split hashes matching; same seed rebuilds byte-identical (existing test). The validator, run read-only on the current `dataset/` (v0, labelled before the locked rules), reports FAIL with 1,860 errors: 1,680 rows using the old terms "Altered"/"Critical", 60 blur-plus-edit rows that should be Tampered, 120 rows contradicting the class table. No split leakage.

**Exit criteria (Phase 4):**

| Exit criterion | Result | Evidence |
|---|---|---|
| Dataset generated reproducibly from a seed | Not met for the dataset; met for the tools | `test_same_seed_gives_identical_files` (generator). The real dataset has not been regenerated with the new rules (teammate) |
| Labels validated on a sample | Not met for the dataset; validator built | `tests/ml/test_validate_labels.py`; current `dataset/` fails validation (old labels). The human 10% re-check is not done |
| Split hashes saved | Not met for the dataset | Validator recomputes and compares split hashes (`test_generated_dataset_validates_with_hashes`); the teammate's rebuild must record new hashes in `docs/DATASET.md` |

**Needs a human:**

| Item | Suggested owner |
|---|---|
| Regenerate the dataset with the updated generator (`--out dataset`), then run the validator until it reports PASS | Dataset teammate (ML and Legal Hash) |
| Human re-check of the 10% sample from `--sample-out` | A second teammate |
| Update `dataset/README.md` and `docs/DATASET.md` (new labels, classes, counts, split hashes; remove Hindi plans) | Dataset teammate |
| Carried forward: citation spot-check, legal re-read, threat-model peer review, PaddleOCR model licences | As listed in Phase 2 |

**Known issues:**
- Small builds may leave some of the 46 classes out of val or test; with 10 content versions per document, 36 content classes need about 9 or more documents per split. The validator warns (COVERAGE).
- All base documents are still 2 pages, so page edits always involve the header page.
- Commit due when git is re-enabled (D28).

### Phase 5: Evidence intake, basic (2026-10-16, partly done)

**Gate check:** depends on Phase 3, which is built but open (Docker stack, GitHub CI, fresh clone). Phase 4 is Not met (dataset not regenerated; the validator reports 1,860 errors on the v0 dataset). Phase 1 still waits on the citation spot-check. Owner decision: proceed and carry the Phase 4 items forward to the dataset teammate. Phase 6 (OCR) stays blocked until the dataset passes the validator. Phase 3 is not closed by this phase.

**Docker split:**
- Group A (verified here): file type and limit checks, SHA-256 at intake, schema and migration (on SQLite), access rules, custody events, the API, the intake order with its failure paths, and the exact S3 requests (botocore Stubber).
- Group B (**built, unverified until Docker**): migration and append-only grants on real PostgreSQL; Object Lock on real SeaweedFS (overwrite and delete refused); `storage-init` against SeaweedFS; a full upload through nginx, API, PostgreSQL and SeaweedFS. Group B tests are written and skip with the reason "needs Docker: start the stack with ... then set PRAMAAN_IT=1".

**Built:**

| Path | What it is |
|---|---|
| `app/cases/` (`models.py`, `service.py`, `api.py`) | Cases and members. Only an IO creates a case; server-generated case numbers; per-case access check used by every route (D89) |
| `app/evidence/models.py`, `app/custody/models.py`, `app/models.py` | Schema v1: cases, case_members, documents, document_versions, storage_objects, fingerprints, verdicts, custody_events. Database checks for verdict names, the severity rule, media types and SHA-256 length |
| `migrations/versions/0002_evidence_schema_v1.py` | Creates the schema; on PostgreSQL revokes UPDATE, DELETE, TRUNCATE on custody_events, document_versions, storage_objects from the app role (D87) |
| `app/evidence/filetypes.py`, `app/validation.py` | Magic bytes, extension match, real parser open (pdfium, Pillow), 25 MB, 30 pages, 40 megapixels checked before decoding; free text and file name cleaning (D90) |
| `app/evidence/storage.py`, `app/evidence/storage_init.py` | S3 Object Lock store (COMPLIANCE, versioning, Content-MD5, If-None-Match, refuses used keys and buckets without versioning); in-memory stand-in with the same rules; bucket setup job (D84 to D86) |
| `app/evidence/intake.py`, `app/evidence/documents.py`, `app/evidence/api.py` | Upload, corrected version (FR-06), list and detail. Hash first, check, store, one transaction; `upload.rejected` and `storage.orphaned` events (D83, D91) |
| `app/access/identity.py`, `app/errors.py`, `app/limits.py`, `app/deps.py`, `app/main.py` | Dev header identity, off by default (D82); one error shape that never echoes values; request body limit before parsing; routers wired in |
| `docker-compose.yml`, `.env.example`, `docker/compose.integration.yml` | `storage-init` one-shot service; new settings `PRAMAAN_S3_BUCKET`, `PRAMAAN_RETENTION_DAYS`, `PRAMAAN_DEV_IDENTITY=false`; integration overlay (127.0.0.1 ports, dev identity) |
| Tests | `tests/app/test_filetypes.py`, `test_storage.py`, `test_intake_api.py`; migration and compose tests updated; `tests/integration/` (9 Docker tests) |
| Docs | `DECISIONS.md` D82 to D91; `docs/LICENCES.md` (boto3 and its dependencies, python-multipart, pypdfium2 licence files); `docs/NOVELTY.md` P11; ASVS: 16 items Done at phase 5 (39 of 253 in total), V1.1.2 moved to Phase 9; `README.md` intake section |

**How to run:**
```
.venv/Scripts/python tools/ci.py                     # everything that runs without Docker
docker compose -f docker-compose.yml -f docker/compose.integration.yml up -d --build --wait
PRAMAAN_IT=1 .venv/Scripts/python -m pytest tests/integration -v     # the Docker tests
```

**Test results (16 October 2026):** `tools/ci.py` 9 of 9 steps passed (Bandit, Semgrep, pip-audit, npm audit, gitleaks clean). pytest: 560 passed, 9 skipped, 0 failed. Skipped, all for "needs Docker": `test_postgres_real.py` (6), `test_storage_seaweedfs.py` (2), `test_upload_stack.py` (1). Highlights: the stored SHA-256 equals a local `hashlib` calculation and the stored bytes; wrong type refused (415) by content, not name; one byte over the limit refused (413), exactly at the limit accepted; a chunked body with no Content-Length is cut off; Clerk, Auditor, Admin, non-member and role-mismatch uploads refused (403) and logged; one custody event per upload; version 2 leaves the bytes and row of version 1 unchanged; a storage outage saves nothing; a database failure after storage leaves a `storage.orphaned` event; migration and models compare equal on SQLite, and downgrade works.

**Exit criteria (Phase 5):**

| Exit criterion | Result | Evidence |
|---|---|---|
| Upload works end to end and stores SHA-256 | Met on mocks, unverified until Docker | `test_upload_stores_exact_bytes_with_matching_sha256_and_one_custody_event` (SQLite, in-memory store). Real stack: `tests/integration/test_upload_stack.py`, skipped |
| Overwrite and delete of an original fail at the storage level | Met on mocks, unverified until Docker | `test_fake_store_keeps_the_original_and_refuses_overwrite_and_delete`, Stubber tests of the S3 requests. Real SeaweedFS: `tests/integration/test_storage_seaweedfs.py`, skipped |
| Custody event recorded for each upload | Met on mocks, unverified until Docker | `test_one_event_per_upload`, rejection tests. Append-only grants on PostgreSQL: `tests/integration/test_postgres_real.py`, skipped |
| Tests pass in CI | Met locally; GitHub run not done | `tools/ci.py` 9 of 9. GitHub Actions needs git (paused, D28) |

Definition of done: tests, scanners, PROGRESS, DECISIONS and LICENCES done. Not done: merge from a `phase-05` branch (git paused); `docker compose up` from a clean clone (no Docker).

**Needs a human:**

| Item | Suggested owner |
|---|---|
| Run the Docker checks below once Docker is available | Integration and backend |
| Confirm the default retention of 3650 days for the demo (originals can never be deleted before then; only removing the volume clears them) | Project owner |
| Carried forward from Phase 4: regenerate the dataset and pass the validator; 10% human re-check; dataset docs | Dataset teammate |
| Carried forward: citation spot-check, legal re-read, threat-model peer review, PaddleOCR model licences | As listed in Phase 2 |

**Known issues:**
- Not built here, by plan: the 200 MB decompressed PDF limit and the ClamAV scan (Phase 22), upload rate limits (Phase 22), encryption of originals before storage (Phase 18), sealing (Phase 19), real login (Phase 16). Refused reads (403 on list and detail) are not yet logged as events; Phase 17 adds that (ASVS V16.3.2).
- SeaweedFS support for `If-None-Match` on PUT, Content-MD5 with Object Lock, and the boto3 checksum settings is unverified until Docker. If `If-None-Match` is not supported, the head check and versioning still protect the original (D84).
- No test for password-protected PDFs: no permissive tool here writes an encrypted PDF. The code refuses them on the pdfium password error.
- The test client prints a Starlette deprecation warning about httpx; it does not affect results.
- Commit due when git is re-enabled (D28).

### Dataset audit and FIR-Tamper v3 Stage 1 (2026-10-18, part of Phase 4)

**Audit of dataset_v2** (teammate's E0 to E15 build), read only, in `analysis/dataset_audit/` (`REPORT.md`, `issues.csv`, `stats.json`, scripts to rerun). Verdict: not ready to train the Legal Hash. 27 issues: 3 Blockers (sample ID and class code printed on every page and readable by OCR in 94% to 97% of images; 5 distinct narratives across 50 bases; one fixed replacement value per class), 15 Majors (E11, E12, E14, E15 fail their definition on all 50 samples; 4 validation bases; no format-only variants; court orders out of scope per D32; others), 9 Minors. `IMPROVEMENT_PLAN.md` compares v2 with the project generator.

**Decisions:** D92 (this session builds v3 in stages, replaces D76 for v3), D93 (three document types), D94 (E0 to E19 names in a derived label file; evidence and custody fields wait for Stage 2), D95 (Stage 1 size and seed). Plan: `docs/DATASET_V3_PLAN.md`.

**Built:**

| Item | What |
|---|---|
| `dataset_v3/` | 200 bases (80 FIR, 60 charge sheet, 60 statement), 3,000 versions, 9,000 samples, seed 20261018, 5.0 GB, 26 minutes on 12 cores. Card: `dataset_v3/README.md` |
| `ml/data/e_class.py` | Writes `labels_eclass.csv`: E0 to E19 and `verdict_3level` (Tampered named Materially Altered) next to the generator labels |
| `tests/ml/test_e_class.py` | 13 tests: every generator class maps, only harmless classes map to E0, narrative entity slots map, unknown classes fail loudly |
| `analysis/dataset_audit/audit_v3.py` | v3 audit against the plan's acceptance targets |
| `.gitignore` | v3 generated folders and the audit venv |

**How to run:** see `dataset_v3/README.md` (two commands). Checks: `.venv/Scripts/python -m ml.data.validate_labels --data dataset_v3`, `.venv/Scripts/python -m ml.data.generator.check --data dataset_v3`, and `analysis/dataset_audit/.venv/Scripts/python analysis/dataset_audit/audit_v3.py`.

**Test results (18 October 2026):** validator PASS (0 errors, 0 warnings, 3 of 3 split hashes match); generator QA PASS (0 declaration mismatches, 0 text-layer failures, 0 personal-data hits); audit 13 of 13 pass (no missing or corrupt files, no class code in printed text or metadata, no split leakage, val and test 15% each, 200 distinct narratives, 0 cross-split narrative pairs above 0.9, 33.3% harmless, every class and all five verdicts in every split); `pytest tests`: 576 passed, 9 skipped (Docker), 0 failed.

**Known issues:**
- 84% of test-document sentences (entities masked) share a template with training documents. Narrative-hash test results may overstate generalisation until Stage 2 adds held-out template families.
- E7, E9, E12, E13, E14 have no samples (Stage 2).
- E2, E3, E6, E8 have 24 to 27 test samples each. Rebuilding with `--content-per-doc 20` doubles them (CPU only).
- Captures are simulated, one level. File names contain the generator class code; loaders must read pairs from `labels_eclass.csv`.
- dataset_v2 is left as it is; its owner has the audit and fix list.

**Carried forward:**

| Item | Owner |
|---|---|
| Human re-check of the 900-row sample `analysis/dataset_v3_build/recheck_10pct.csv` | Dataset teammate |
| Decide the paper taxonomy (E1 to E15 or rule-based groups) before Stage 2 | Project owner |
| Stage 2 before Phase 12 | ML and dataset owners |

### FIR-Tamper v3 Stage 2 (2026-10-18, part of Phase 4)

**Goal:** close the gaps the Stage 1 audit left: shared templates (84%), five E-classes with no samples, small test counts, class codes in file names. Decision D96.

**Built:**

| Item | What |
|---|---|
| `ml/data/generator/` | 12 new classes: E_ROLE_SWAP (E7), E_EXHIBIT_ID and E_EXHIBIT_DESC (E9), N_MODAL (E12, Minor), C_CUSTODY_HOLDER, C_CUSTODY_DATE, C_CUSTODY_ENTRY_REMOVED (E13), T_BACKDATE (E14), N_ENTITY_NAME/DATE/TIME/NUMBER. Fields rows 28 to 31 (property items, exhibit IDs, seizure date, custody chain) with layouts. 8 new scenarios (12 in total). Template family B (3 scenarios plus its own generic sentences) for the new test_unseen split. Modal slots. E-class plan (`--eclass-plan`). Opaque version IDs and file names. Footer without a version tag |
| `ml/data/e_class.py`, `ml/data/validate_labels.py`, `ml/data/generator/check.py` | New classes mapped; test_unseen split; ratios over seen splits; coverage by split; check no longer flags an old sentence kept inside a new one |
| `tests/ml/test_stage2.py` | 56 tests: slot consistency of every template, disjoint families, each new class, entity kinds, opaque IDs, neutral footer, a small Stage 2 build (all 20 E-classes, test_unseen family B only with no train template, text layer and personal data) |
| `docs/CRITICAL_FIELDS.md`, `LEGAL_HASH_SPEC.md` | Rows 28 to 31 |
| `dataset_v3/` | Rebuilt: 230 bases (92 FIR, 69 charge sheet, 69 statement), 6,560 versions, 19,680 samples, 12 GB, 55 minutes |

**Bugs found by the new tests and fixed:** T_BACKDATE first moved only the report date before 1 July 2024, so a charge sheet date could stay after it (no anachronism); it now shifts by the latest date. The QA text check reported a false failure when a modal edit kept the old sentence inside the new one ("I know X" to "I think I know X").

**Test results (18 October 2026):** validator PASS (0 errors, 0 warnings, 4 of 4 split hashes); QA PASS (0 declaration mismatches, 0 text-layer failures, 0 personal-data hits, no class missing from a split); audit 18 of 18 (every E-class present, smallest test count 75 for E3, test_unseen template overlap with train 0%, no class code in text, metadata or paths, cross-split narrative similarity max 0.84); `pytest tests`: 644 passed, 9 skipped (Docker), 0 failed.

**Known issues:**
- The v0 dataset and v3 Stage 1 can no longer be rebuilt byte-for-byte: the generator changed and git is paused (D28), so the earlier code is not stored. v0 files are still on disk; Stage 1 files were replaced.
- Captures are simulated, one level (Phase 10).
- BNS section numbers and the BNS commencement date used by E14 are not verified against official text (D38, TODO: verify).
- Seen-family test documents share templates with train by design; generalisation is measured on test_unseen.

**Carried forward:**

| Item | Owner |
|---|---|
| Human re-check of `analysis/dataset_v3_build/recheck_10pct.csv` (1,968 rows) | Dataset teammate |
| Harder and real captures (Stage 3) | Phase 10 |
| Turn git back on and commit the generator, so datasets stay reproducible | Done 2026-10-18 (D97): first commit pushed to https://github.com/k3evlar/PramaanDMS |

### Docker verification of Phases 3 and 5 (2026-10-24)

Docker 29.8.2 and Compose v5.6.0 installed on this machine. Followed the README run steps.

**Found and fixed (D99), each reproduced first:**

| # | Failure | Cause | Fix | Test |
|---|---|---|---|---|
| 1 | `migrate` exited 1: No module named 'app' | The `alembic` console script does not put the working directory on sys.path | `prepend_sys_path = .` in `alembic.ini` | New `tests/app/test_alembic_cli.py` runs the console script (failed before the fix, passes after) |
| 2 | `storage-init` could not connect to SeaweedFS under the integration overlay | SeaweedFS bound to one auto-detected address (the web network) | `-ip.bind=0.0.0.0` | Overlay start, integration tests |
| 3 | Every upload of an original: AccessDenied | SeaweedFS needs `PutObjectRetention` for Object Lock headers; `Write` is not enough | Two actions added for the app identity in `tools/setup_env.py` (no Admin) | Probe of each PutObject feature; integration tests |
| 4 | UI answered 502 after the api container was recreated | nginx resolved `api` once at start-up | `resolver 127.0.0.11` and a variable in `proxy_pass` | End-to-end upload test through nginx |

**Results:** all 8 services healthy (normal stack and integration overlay); `docker compose exec api python -m app.health_cli` exit 0 with postgres, valkey, seaweedfs, openbao and clamav ok; UI on http://127.0.0.1:8080 returns 200 and `/api/health/live` ok, while the detailed `/api/health` stays blocked (404, ASVS V13.4.5); bucket `pramaan-originals` has versioning and Object Lock COMPLIANCE for 3,650 days; `PRAMAAN_IT=1 pytest tests/integration`: 9 passed; after the run PostgreSQL holds 1 document version and 1 `document.uploaded` custody event; `pytest tests`: 645 passed, 9 skipped.

**Note for teammates:** secrets made by `tools/setup_env.py` before 24 October lack the two S3 actions. Run `python tools/setup_env.py --force` and `docker compose down -v` once.

**Still open:** Phase 3 README run on a second machine; integration tests are not in GitHub CI (they need Docker).

### Closing Phases 1, 3 and 4 (2026-10-24)

| Phase | Item | Result |
|---|---|---|
| 1 | Citation spot-check | `tools/check_citations.py` checked all 79 entries in `docs/LITERATURE.md` against Crossref (DOI) and the arXiv API: 57 match title and year, 15 non-DOI links return HTTP 200, 1 DOI resolves outside Crossref, 6 Indian government links return 403 to automated access (need a browser), 0 not found. A team member confirms and signs `docs/CITATION_CHECK.md` (owner choice: "I check, you confirm") |
| 3 | Fresh clone by README | Cloned into a new folder on Windows git defaults, empty Docker volumes, system Python, README commands only. First try failed: `01-roles.sh` checked out with CRLF ("/bin/sh^M: bad interpreter"), so postgres never created its roles. Fixed with `.gitattributes` (D101) and a regression test; second try: 8 of 8 healthy, health report ok, `/api/health/live` ok. Also found: copies on one machine share volumes (fixed project name); README now explains it |
| 4 | Same seed, identical files (v3 mode) | Small v3 build (12 seen + 3 held-out bases, captures on) built twice: 1,402 files, 0 differences, split hashes equal. Fast regression test added to `tests/ml/test_stage2.py` |
| 4 | Size target | `BUILD_PLAN.md` now asks for 230 originals and 5,000 labelled pairs (D100); v3 has 230 and 6,560 |
| 4 | Legal facts (D38) | BNS commencement 1 July 2024 except section 106(2) confirmed from secondary sources; sections 303, 304, 305, 351 confirmed from secondary sources; 14 others still need the official text (`docs/CITATION_CHECK.md`) |

**Human items left:** sign `docs/CITATION_CHECK.md` (citations and legal facts); dataset teammate does the 10% re-check of `analysis/dataset_v3_build/recheck_10pct.csv`.

### Phase 6: OCR pipeline (2026-10-25, done, photo weak spot accepted)

Commits (local, not pushed): 7110de1 step 1, df92845 step 2, 49b0684 step 4, 65254d6 step 3, 07e6112 step 5, 81f30c1 step 6.

| Step | What was built | How to run or check |
|---|---|---|
| 1 Cleanup | `app/legalhash/preprocess.py`: EXIF, orientation, page find and flatten, deskew, illumination, contrast, denoise, resize to 300 dpi. Every step is recorded, and a 3x3 transform maps boxes back to the original image. Photos whose page corners are not found are marked `low_quality_input` | `pytest tests/app/test_preprocess.py` |
| 2 Engines | `app/legalhash/ocr.py`: PP-OCRv5 mobile through RapidOCR 3.10.0 and ONNX Runtime 1.31.0 (models pinned by SHA-256, D102), Tesseract 5.5.0. Words with text, box and corners in original-image pixels, confidence 0 to 1, line, block, page. Worker image only | `docker compose run --rm worker python -m app.legalhash.ocr --selfcheck` |
| 3 Benchmark | Fixed sample (seed 20261024): 120 train/val pages, 60 test_unseen pages. `analysis/ocr/run_benchmark.py`, `evaluate.py`; raw results committed. Chosen: PP-OCRv5 mobile, cleanup, max side 2000 (0.966 against 0.942 for Tesseract; 3.4 to 4.0 s per page). OSD confidence threshold 5.0 (D103) | `docs/OCR_BENCHMARK.md` |
| 4 Licences | Engines, models and transitive packages in `docs/LICENCES.md`; PaddleOCR and PaddlePaddle marked rejected | `pytest tests/docs` |
| 5 Background job | `POST /documents/{id}/versions/{n}/ocr` (202), `GET /ocr-jobs/{id}`, `GET /ocr-jobs/{id}/result`. States queued, running, done, failed, low_quality_input. Idempotent by input key; retries on storage or database errors; original checked against its SHA-256; engines load once per worker process; job errors carry no document content. Migration 0003 (new tables only, reversible). Cleaned images in the unlocked `pramaan-derived` bucket (rebuildable from the originals; **Phase 17 must cover it**) | `pytest tests/app/test_ocr_jobs.py`; `PRAMAAN_IT=1 pytest tests/integration` |
| 6 Phone photos | Simulated photos scored against the agreed bar (not met, below). `real_capture_set/`: 10 printable pages, 40-photo plan, naming scheme for Phase 10, scoring with `--group real` | `real_capture_set/README.md`, `docs/OCR_BENCHMARK.md` section 7 |

Test results (2026-10-25): 723 passed, 9 skipped (the Docker-only integration tests) without Docker; with the stack up, 12 of 12 integration tests pass, including a real OCR job through nginx, the API, Valkey and the worker (first job 4.4 s, second 2.6 s). Migration 0003 verified up, down, up on SQLite and applied on PostgreSQL; the app role cannot delete jobs or change stored results.

Photo bar (simulated photos, train/val, raw output): critical fields exact 0.946 (bar 0.95), WER 0.141 (bar 0.10), amounts 0.846 (below 0.90). Not met.

Changes to earlier phases (additive): custody event type `ocr.requested`; test conftest records queued jobs; the migration-chain test and the PostgreSQL schema test now expect revision 0003; compose and `.env.example` name the derived bucket and the OCR engine.

Known issues:
- Photo bar not met; accepted by the owner as a known weak spot (D104).
- Held-out test_unseen (run once, 2026-10-25): PP-OCRv5 mobile 0.932, Tesseract 0.938 critical exact; simulated photos 0.828. One held-out photo was turned upside down by OSD even at threshold 5.0. Details in `docs/OCR_BENCHMARK.md` section 6a.
- PP-OCRv5 word confidence separates right and wrong words poorly (AUROC 0.714; Tesseract 0.923).
- A photo without found page corners is not flattened; its reading order is poor.
- 45 of 120 photos turned by 90, 180 or 270 degrees are left unturned at the safer OSD threshold.
- ONNX Runtime prints a telemetry warning at start ("Failed to persist telemetry device ID") even with telemetry turned off; the worker has no internet route.
- The PP-OCRv5 server timing (about 150 to 230 s per page) comes from a short run whose raw output was not kept.
- Licence gap: the PP-OCRv5 ONNX conversions are not listed in RapidOCR's MODEL_LICENSES.md (`docs/LICENCES.md`); needs an owner decision.
- Real phone photos not shot yet (do not block the phase).

### Phase 7: Fact check, field fingerprint (2026-10-25, done)

Branch `phase-07` (local, not pushed, not merged). Owner choices: the recommended options (Phase 6 closed with the photo weak spot; gates on clean text, OCR numbers reported; val now, test once at the end; migration 0004 and a field-map step right after OCR).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Normalization | `app/legalhash/normalize.py`: every rule of `docs/CRITICAL_FIELDS.md` section 3; unparsed values become `raw:<text>`; homoglyphs flagged, never fixed; ASCII-only digits | `pytest tests/app/test_normalize.py` |
| 2 Extraction and fingerprints | `app/legalhash/fields.py` (labels, rows, lists, narrative entities), `app/legalhash/fingerprint.py` (HMAC-SHA-256, comparison with the list rules) | `pytest tests/app/test_fields.py` |
| 3 Storage | Migration 0004 `field_maps` (append-only); content-free `fingerprints` row kind `F`; built by the worker after every OCR job; `GET /ocr-jobs/{id}/fields`; worker-only key `PRAMAAN_FIELD_HMAC_KEY` | `pytest tests/app/test_ocr_jobs.py`; `PRAMAAN_IT=1 pytest tests/integration` |
| 4 Measurement | `analysis/fields/` (clean text layer, OCR pages, whole-document OCR pairs); results in `analysis/fields/results/` | `docs/FIELD_EXTRACTION.md` |

Exit criteria (numbers in `docs/FIELD_EXTRACTION.md`):

| Criterion | Result |
|---|---|
| Field extraction accuracy measured and recorded | Clean text 1.0 on all four splits (over 160,000 field values). OCR, test_unseen pages: digital 0.992, scan 1.0, photo 0.922 |
| 100% of equivalence traps pass | 0 changes on 1,140 (train), 240 (val), 240 (test), 240 (test_unseen) format-only versions; zero-width traps 228 of 228 |
| 100% of single-character field edits caught on clean inputs | 714/714, 152/152, 154/154, 155/155; homoglyphs flagged 185 of 185 |

Through OCR (whole documents, reported, not gated): single-character edits caught 33/33 (test) and 26/26 (test_unseen) in every capture; traps with no change on test 32, 25 and 8 of 48 (digital, scan, photo), on test_unseen 39, 27 and 14 of 48.

Test results (2026-10-25): 883 passed, 13 skipped without Docker; 13 of 13 integration tests pass on the real stack (field map made by the worker; the API container has no field key). bandit, pip-audit and gitleaks clean. Semgrep: see known issues.

Changes to earlier phases: `LEGAL_HASH_SPEC.md` section 6 (entity HMAC without position, D105) and `docs/CRITICAL_FIELDS.md` (two normalization notes, D107); bandit B310 fix in `app/legalhash/ocr_models.py` and `tools/check_citations.py`; migration-chain and schema tests expect 0004; `tools/setup_env.py --add-missing` (run it once on an existing `.env`); `analysis/ocr/run_benchmark.py --items`.

Known issues:
- Through OCR, format-only copies often give false changes (OCR misreads, often in the base); many have word confidence above 0.999, so Phase 8 needs more than a confidence threshold.
- Rules cover our three templates only; other layouts wait for Phase 13.
- Narrative names are found only through the document's own person fields.
- A note over a field is attributed to the row its word lands on.
- OCR can split one value into two word boxes with no gap; such values do not parse.
- Field values are stored as read until Phase 18 (threat T15).
- The Phase 7 card in BUILD_PLAN.md says "test split"; the measurement followed D108 (one final run).
- Semgrep on this Windows machine exits with code 2 even when it reports "0 findings" (also on `migrations/`, unchanged by Phase 7). Verbose runs show 261 rules, 86 files, 0 findings. GitHub CI (Linux) is the deciding check and runs on the next push.

### Frontend integration (2026-11-02, ahead of Phase 8 and 9)

Branch `frontend-integration` (from `phase-07`; local, not pushed). The app from the frontend brief (Antigravity, finished in an earlier session) now lives in `frontend/`; the empty template `pramaan_ui/` is gone.

| Part | What was done |
|---|---|
| Import | App copied in (source commit ca16dca); npm audit fixes (D111); exact versions; "certified" and the unverified "BSA section 63" citation replaced with the brief's own wording |
| Live mode (Docker build) | Sign-in with the development identity and role mapping; cases (list, create, members); upload (write-once storage, then OCR); document page (versions, SHA-256, lock, OCR progress, page preview with field boxes, field list, narrative entities) |
| Demo screens | Dashboard, verify, audit log, access requests, investigation tools, reports, settings: demo data with a banner and a "Demo" sidebar mark |
| API | `GET /cases/{id}/members`, `GET /documents/{id}/ocr-jobs`, `GET /documents/{id}/versions/{n}/pages/{p}` (PNG, SHA-256 checked, custody event) |

Tests: backend 896 passed, 13 skipped (7 new); frontend 54 of 54 (12 new live tests on a fake backend); lint, both builds, bandit and npm audit at high clean.

Changes to earlier phases: custody event type `document.page_viewed`; `ApiError` in the app takes any status; local `.env` now has `PRAMAAN_DEV_IDENTITY=true` (dev only).

Docker check (2026-11-02): `docker compose up -d --build --wait` built the frontend image; all 8 services healthy, migrate and storage-init exited 0. With the integration overlay, 14 of 14 integration tests pass in 14.5 s, including the members list, OCR jobs list and page preview on the real stack, and nginx serving the app shell on a client-side route. The bundle nginx serves is the live build (it sends the development identity headers).

Known issues:
- Demo screens are not connected to the server data; Verify is a demo until Phase 8.
- The page preview does not apply EXIF rotation (it keeps the same pixel grid as the OCR boxes), so a phone photo stored sideways shows sideways.
- 16 moderate npm advisories in ESLint 8's dev-only dependencies (D111).
- A case's FIR number, station and status are not shown: the backend case has a number and title only.

### Dataset repeats (2026-11-02, D112)

A full check of `dataset_v3` (validator and generator QA pass; all 19,680 files open) found 110 groups of two versions of the same original with byte-identical digital PDFs: 101 E7 role swaps (train 63, val 15, test 13, test_unseen 10) and 9 E9 exhibit descriptions (train 7, val 1, test 1). Labels and split agree inside every pair and no version equals its original, so no label is wrong. The dataset is not changed; `ml/data/eval_exclude_v3.csv` lists the 110 repeated versions for evaluation to skip (from Phase 8 on). Run: `.venv/Scripts/python -m ml.data.eval_exclusions --data dataset_v3 --out ml/data/eval_exclude_v3.csv`. Tests: 4 of 4.

Known issue: Phase 7's reported numbers were measured with the repeats included. They are not re-run.

### Phase 8: Verify v1 (2026-11-02, done)

Branch `phase-08` (from `main`, which now holds Phase 7 and the frontend integration; local, not pushed). Owner choices: the recommended options (candidates stored write-once; redaction found by a check plus a checkbox; threshold tuned on val, test untouched; backend only, the Verify screen is Phase 9).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Rules | `app/verify/rules.py`: clear change wins, unclear differences go to "could not verify", severity from the change kinds; `fingerprint.compared_entities` exposes the entity lists the Phase 7 comparison uses (no change in behaviour) | `pytest tests/app/test_verify_rules.py` |
| 2 API and worker | `app/verify/` (service, api, task, record, redaction, models); migration 0005 (`candidates`, verify jobs, verdict links, append-only); custody events `verify.requested`, `verify.rejected`, `verify.rerun_requested`, `verdict.viewed`; `pramaan.verify` task | `pytest tests/app/test_verify_api.py`; `docs/VERIFY_API.md` |
| 3 Tuning on val | Sample of 167 versions x 3 captures (`analysis/verify/make_sample.py`), 513 new OCR pages, evaluation and redaction check; three rounds of rules (D114) | `python analysis/verify/evaluate_verify.py --split val`; `docs/VERIFY_RESULTS.md` |
| 4 Stack | Worker loads every model (bug found by the stack test); verify integration test; dataset copies through the real API | `PRAMAAN_IT=1 pytest tests/integration`; `python analysis/verify/stack_samples.py` |

Exit criteria:

| Criterion | Result |
|---|---|
| All 4 verdicts work on dataset samples | Val evaluation (digital): Identical 6 of 6, Equivalent 33 of 48, Tampered 62 of 108, Inconclusive 2 of 2, Not supported 3 of 3. Real stack: each of the five results reached at least once on dataset copies (12 copies, `docs/VERIFY_RESULTS.md` section 6) |
| Every Tampered verdict lists the exact field and location | 211 of 211 Tampered results on val: every change names its field and page and box (or the page count). Labelled changed fields found in the change list: 0.91 / 0.92 / 0.93 |
| Re-run matches the stored verdict | 12 of 12 on the stack (OCR included); unit tests for match and for a reported difference |

Test results (2026-11-02): 955 passed, 17 skipped without Docker (35 new); 17 of 17 integration tests pass on the stack (new: verify end to end; candidates and verdicts append-only for the app role); frontend 54 of 54; bandit clean.

Changes to earlier phases: `fingerprint.compared_entities` (Phase 7, refactor only); `processing_jobs` allows kind `verify`; the worker imports all models; the app factory takes `enqueue_verify`.

Known issues:
- Honest scans and photos are often Inconclusive (0.37 and 0.46 on val), and 9% of honest scans and 13% of honest photos still show a false change (names and items misread with high confidence). Phases 10, 13 and 15.
- Narrative wording, stamps, seals, signatures, annotations and page order are not compared yet (Phases 12, 14, 15); copies changed only there often come out Equivalent.
- A whole field erased from a copy gives Inconclusive, not Tampered (D114).
- 2 of 10 redacted photo copies on val were not found; white-out is not detected as redaction.
- The tuning sample has six base documents; numbers are first estimates. Test and test_unseen are untouched until Phase 27.
- No rate limit on verify yet (Phase 22).

### Phase 9: Basic UI, working demo (2026-11-03, built, exit open)

Branch `phase-09` (from `phase-08`; local, not pushed). Owner choices: the recommended options (store the copy's field map for old and new values; an opt-in Wi-Fi overlay for the phone test; the owner records the demo from a script).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Backend | Copy's field map kept with each compared verdict (`candidate_field_maps`, migration 0006, append-only); `GET /verifications/{id}/values` (old and new text, by key, page and boxes); `GET /verifications/{id}/pages/{p}` (copy page, SHA-256 checked); photo previews turned upright with `X-Pramaan-Orientation`; custody events `verdict.values_viewed`, `candidate.page_viewed` (D116, D117) | `pytest tests/app/test_change_view_api.py`; `docs/VERIFY_API.md` |
| 2 Frontend | Live Verify page (pick case and document, take a photo per page or choose files, redaction checkbox); result page (verdict in plain words, change list with old and new text and the reason for each "could not verify", boxes on the original's and the copy's pages side by side, Run again with match shown, versions and hashes); "Copies checked" on the document page; shared `BoxedPage` with EXIF box turning (`lib/orient.ts`) | `cd frontend; npx vitest run src/pages/live` |
| 3 Phone and stack | `docker/compose.phone.yml` (Wi-Fi address only, warning, D118); stack tests for values, copy pages and a sideways phone photo (EXIF 6); fixes from phone-width screenshots of the real stack (below) | `PRAMAAN_IT=1 pytest tests/integration`; `docs/DEMO_SCRIPT.md` |

Exit criteria:

| Criterion | Result |
|---|---|
| Upload, then verify a phone photo, then see the verdict and highlighted change, all in the browser | Partly met. On the real stack (nginx, API, worker, real OCR), dataset FIR-0038 was uploaded and read, then its date-changed version was checked as a 2-image simulated photo set: Tampered (Major), Date of report, original 08-10-2025, copy 09-10-2025, page 1, 27.6 s; as the digital PDF the same result in 18.8 s; the same file Identical in 0.2 s; the redacted version Not supported. Headless Chrome showed these results in the live app with the change boxed on both pages. Upload here was through the API, not the browser form (the browser upload was checked in the frontend integration). **Open: a real phone photo of a printed copy, taken and sent from the phone's browser** |
| Works on a phone screen | Partly met. Headless Chrome at 390 x 844 (touch, scale 2) on the real stack: sign-in, Verify form, Tampered result, Not supported result and document page all fit with no sideways scroll; touch targets at least 44 px. **Open: the owner's check on a real phone** |
| Demo recording saved | **Open**: the owner records from `docs/DEMO_SCRIPT.md` into `demo_recordings/` (git-ignored); add the file names, lengths and SHA-256 here |

Found on the phone-width screenshots and fixed, each with a test that fails before the fix:
- Verify jobs (Phase 8) were listed by `/documents/{id}/ocr-jobs`, so the document page took the newest job, a verify job, as its reading. `/ocr-jobs` now serves OCR jobs only.
- The document page read the field map summary from the job list, which never carries it (since the frontend integration), so on the real server the critical-field list was always empty. The fake backend in the tests had returned it; the test now matches the real API.
- Button icons sat above their labels; the redaction outline was invisible on a black bar.

Test results (2026-11-03): backend 969 passed, 19 skipped without Docker (14 new); frontend 72 of 72 (18 new), lint and build clean; doc tests 320; integration 19 of 19 (one earlier run had 1 failure that did not repeat in three later runs; its output was not kept); bandit clean.

Changes to earlier phases: `app/evidence/pages.py` previews turn photos upright and report the orientation (frontend integration); `/ocr-jobs` endpoints serve OCR jobs only (Phase 6 and 8); the document page's job summary and preview (frontend integration); the Verify demo screens are used only in demo mode; ASVS V1.1.2 Done (checked: no raw HTML insertion in the frontend); the ASVS doc test now accepts Done items from Phases 6 to 9.

Known issues:
- The two open exit items above need the owner and a phone.
- Verify of a 2-page copy took 19 to 28 s on this laptop right after a rebuild (Phase 8 measured 6.2 to 14.3 s on warm workers). Latency is measured properly in Phase 27.
- Real phone photos are untested by the system so far; on simulated val photos about half of honest copies are Inconclusive and 13% show a false change (Phase 8). The demo script says how to report that honestly.
- The demo-mode upload wizard test once ran 0.5 s over its 5 s limit while Docker was building; it passes when the laptop is idle.
- While `docker/compose.phone.yml` runs, anyone on the same Wi-Fi can use the dev identity. Demo data only, stop it after use; real sign-in is Phase 16.

### Phase 10: Real capture set and augmentation (2026-11-09, tools built, exit open)

Branch `phase-10` (from `phase-09`; local, not pushed). Owner instructions: train on the samples already in the dataset (D119), and build Claude's part (tools, pipeline, docs); the photos are the team's part.

| Step | What was built | How to run or check |
|---|---|---|
| 1 Augmentation | `ml/data/augment`: 11 operations in capture order, seeded recipes that rebuild an image byte for byte, field boxes moved through the geometry, synthetic stamps listed as added marks, OpenCV encoding (D120). Crumple and shadow redone after a visual check of 30 samples | `pytest tests/ml/test_augment.py` |
| 2 Capture tools | `ml/data/capture`: print pack (150 val and test documents, QR capture tag on every page, checklist with 450 planned captures), ingest (match by tag or `labels.csv`, conditions from the folder name, metadata removed without re-encoding, train documents and HEIC refused), check (D121). `docs/CAPTURE_GUIDE.md` | `pytest tests/ml/test_capture.py` |
| 3 Tag | 30 mm tag, two QR detectors: read on 60 of 60 augmented pages (16 mm: 23 of 60); the tag area is empty on all 5,124 val and test pages (text and pixels) | `python -m ml.data.capture.printpack --out print_pack` |
| 4 Full run | Resumable run (`rows.jsonl`); about twice as fast (1.23 s a page). Two full runs over 6,560 versions and 13,122 pages | `python -m ml.data.augment.run --out data/augment_v1`; `docs/DATASET.md` |

Exit criteria:

| Criterion | Result |
|---|---|
| At least 400 real captures labelled with condition tags | **Not met: 0.** Needs the team to print the pack and take the photos. `python -m ml.data.capture.check` reports the count |
| Augmentation runs on the full dataset reproducibly | Met. Two full runs over all 6,560 versions (13,122 pages), one resumed twice after stops and one from scratch, gave the same manifest: SHA-256 `2dec9d7511a8e5f58a29325c13f7c702e3f978254e200199c1c078b683833f73` |
| Capture set used only for test and validation, never training (record this) | Met. Recorded in D119 and `docs/DATASET.md`; the print pack and ingest refuse train-split documents (tested) |

Test results (2026-11-09): 987 passed, 19 skipped without Docker (17 new: 8 augmentation, 9 capture tools); doc tests included; bandit clean. Frontend and Docker stack unchanged in this phase.

Changes to earlier phases: none (the dataset is unchanged; augmentation and captures read it).

Known issues:
- No real captures yet, so the capture tag, the ingest rules and the condition plan are tested only on synthetic photos. Tag reading on real phone photos is still to be measured.
- The visual check of augmentation was done by Claude on 30 samples; a check by a person is open (BUILD_PLAN asks for a visual spot check of 30 images).
- A full run takes about 47 minutes on this laptop (8 cores, run 2). The images (12.1 GB) are not stored; `--write` makes them when training needs them.
- Run 1 was stopped twice by sessions ending and resumed from `rows.jsonl`; run 2 ran without a stop.

### Phase 11: Baselines (2026-11-10, done on val)

Branch `phase-11` (from `phase-10`; local, not pushed). Owner choices before building (D123): measure on val now and run test once in Phase 27; TLSH in a small Docker container (D122); the Phase 8 val sample, so no new OCR and a direct comparison with verify v1.

| Step | What was built | How to run or check |
|---|---|---|
| 1 Metrics | `ml/eval/metrics.py`: Tampered recall (all, Major, Minor), false alarm on Equivalent and on Identical, Inconclusive rate, latency per copy and per page, per condition, 95% Wilson intervals, AUC, threshold sweep and choice (balanced, or capped false alarm) | `pytest tests/ml/test_eval_metrics.py` (13 tests, toy set with hand-worked answers) |
| 2 Baselines | `ml/eval/baselines/`: data loader (Phase 8 sample, all of val, test sets refused without `--phase27`), the six methods plus ppdeep, MuRIL pinned by revision and SHA-256, `run.py score` and `evaluate`, eval container for TLSH and the reference ssdeep | `pytest tests/ml/test_baselines.py` (15 tests) |
| 3 Runs | Val sample: all six with one worker. All of val: the five that need no OCR. Three operating points, AUC per capture | `docs/RESULTS.md` section 1.8 |
| 4 Report | `report.py` writes the tables into `docs/RESULTS.md` from the results JSON; `check_ssdeep.py` compares ppdeep with the reference library (D124) | `python -m ml.eval.baselines.report` |

Exit criteria:

| Criterion | Result |
|---|---|
| All 6 baselines run on the same test set | Met on val, as the owner chose (D123): all six on the same 501 copies of the Phase 8 val sample. The test run is one recorded command for Phase 27 |
| Results table from real runs, with the run command recorded | Met. `docs/RESULTS.md` section 1: tables generated from `analysis/baselines/results/*.json`; score files with library versions, dataset hash and git commit in `analysis/baselines/scores/`; commands in section 1.8 |

Results (val sample, balanced threshold, all captures; tuned on the same copies, so best case for the baselines):

| Baseline | Tampered caught | False alarm on Equivalent | AUC |
|---|---|---|---|
| sha256 | 1.000 | 1.000 | n/a |
| ssdeep | 0.000 | 0.000 | 0.401 |
| tlsh | 0.469 | 0.423 | 0.465 |
| phash | 0.213 | 0.147 | 0.477 |
| ocr_diff | 0.559 | 0.468 | 0.525 |
| embed_cosine | 0.997 | 0.968 | 0.412 |

Verify v1 on the same copies: 0.57 to 0.64 caught, 0.02 to 0.13 false alarms (Phase 8). On digital copies most baselines rank a changed copy closer to the original than an honest reformat (AUC 0.24 to 0.50).

Test results (2026-11-10): 1,036 passed, 19 skipped without Docker (49 more than at the end of Phase 10, including 28 new tests: 13 metrics, 15 baselines); ASVS check, Bandit and gitleaks clean (Semgrep, pip-audit, npm audit and the frontend passed earlier the same day; frontend unchanged). Dataset `dataset_v3`, hash `62e59a668b8333ded9e8583d20ae8ce36e7c792b8c8787694a2efcc850f45016`.

Changes to earlier phases: `requirements-dev.txt` adds ppdeep, ImageHash, SciPy and PyWavelets (for the baseline tests); `.gitleaks.toml` allows the git-ignored eval venv and the public SHA-256 of two MuRIL files; `.gitignore` adds `data/models/` and `.venv-eval/`.

Known issues:
- Test and test_unseen are not run yet (Phase 27, D123). Thresholds were tuned and reported on the same val copies.
- Real captures: 0 of 400 (Phase 10), so there are no rows per real light, angle or condition yet; the metrics support them.
- TLSH and ssdeep were timed in the container through a Windows bind mount, the others on the host.
- The OCR time added to the two OCR baselines comes from the Phase 8 runs (worker container, three runs in parallel), so it is higher than an idle single OCR job.
- Transformers prints a warning about a tokenizer regex meant for Mistral models; MuRIL's tokens were checked and match the plain BERT tokenizer exactly.
- Not merged to `main`: waiting for the owner, as for phases 8 to 10.

### Phase 12: Narrative hash model (2026-11-12, done on val)

Branch `phase-12` (from `phase-11`; local, not pushed). Owner choices before building: train on this laptop's CPU; measure on val and run test in Phase 27; run the models in the worker as ONNX; Claude may start Docker when a step needs it.

| Step | What was built | How to run or check |
|---|---|---|
| 1 Narrative view | `app/legalhash/narrative.py`: masked sentences (entities as placeholders), 3-sentence windows, ordered alignment, the negation check. `fields.py` split into `parse` and `extract` with reusable entity finding; `extract` output unchanged (the Phase 8 val evaluation re-run gives the identical result) | `pytest tests/app/test_narrative.py` |
| 2 Training data | `ml/train/narrative_hash/select.py`: 2,444 narrative pages of train copies read by OCR in the worker image (4 groups, 0 failures, about 100 min each); `data.py`: pools and triplet sampling | `docs/MODEL_CARD.md` |
| 3 Training | `train.py` on CPU, 1,200 steps, best val AUC at step 800 (0.960), 8,628 s | `ml/train/narrative_hash/runs/muril_v1/` |
| 4 Export | `export.py`: ONNX fp32, same bits as PyTorch; int8 rejected (40% of bits differ). `app/legalhash/wordpiece.py` (same ids as Hugging Face on 3,987 texts) and `narrative_model.py` (SHA-256 checked before loading) | `pytest tests/ml/test_narrative_hash.py` |
| 5 Evaluation | `evaluate.py`, `run_eval.py`, `handmade.py`; word-swap check added (D127) | `docs/RESULTS.md` section 2 |

Exit criteria:

| Criterion | Result |
|---|---|
| Validation results: narrative edit recall and false alarm rate recorded | Met. Val sample: 74 of 80 edits caught (0.925), false alarm 2 of 159 honest copies (0.013), hash with both checks; hash alone 0.850 and 0.013 |
| Beats plain embedding cosine baseline on validation | Met. AUC 0.960 against 0.753 (plain MuRIL cosine on the same windows) and 0.412 (Phase 11, whole document); at its best point the baseline catches 0.738 with false alarm 0.031 |
| Model card written | Met. `docs/MODEL_CARD.md` |

Card tests: inference gives the same bits for the same input (and for any batch size); the hand-made set of 50 edits and 50 noisy copies scores as recorded: 48 of 50 edits caught with both checks, 2 of 50 noisy copies flagged (`tests/ml/test_narrative_hash.py`, skipped where the model files are absent).

Test results (2026-11-12): 1,071 passed, 20 skipped (Docker and model-file tests skip where those are absent); 35 more than at the end of Phase 11. ASVS check, Bandit, Semgrep and gitleaks clean.

Changes to earlier phases: `app/legalhash/fields.py` (parse and entity finding made reusable, output unchanged); `.gitignore` adds `data/narrative_hash/` and `data/field_tagger/`; `ml/requirements-eval.txt` adds onnx, onnxscript, onnx-ir and ml_dtypes.

Known issues:
- Comma changes are missed (1 of 6 on val); they were never trained on, because OCR drops commas.
- The model weights (905 MB ONNX) are not in git. Phase 15 must decide how the worker image gets them (the build needs the file in `data/models/narrative_hash/muril_v1/`).
- Training reads pools built with a pure-Python alignment, which takes about 20 minutes before the first step.
- The val narratives read cleanly (380 distinct texts in 4,299 windows); real photos may be harder.
- Valkey restarted in a loop when Docker Desktop brought the app stack back up; the stack was stopped for training. To look at in Phase 15.
- Not merged to `main`: waiting for the owner.

### Phase 13: Smarter field extraction (2026-11-12, done on val)

Branch `phase-13` (from `phase-12`; local, not pushed). Same owner choices as Phase 12 (CPU training, val now and test in Phase 27, ONNX in the worker).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Error analysis | On the val sample, 6.1% of photo field values were wrong: 3.6% missing and 2.3% misread in place. 104 of 151 missing photo values were in the OCR text but not found by the rules, so a tagger can help there; misreads it cannot fix | `docs/MODEL_CARD.md` section 2 |
| 2 Data | `ml/train/field_tagger/select.py` (839 field pages of train copies read by OCR in the worker image, 2 groups, 0 failures); `labels.py` (printed values of the clean text layer placed on OCR words, 99.6% placed); `data.py` (2,099 labelled pages, 300 labelled val pages) | `pytest tests/ml/test_field_tagger.py` |
| 3 Training | `train.py` on CPU, 900 steps, val field-word F1 0.768 (5,999 s); `export.py` ONNX (same tags as PyTorch on 48,253 val words) | `ml/train/field_tagger/runs/muril_v1/` |
| 4 Merge | `app/legalhash/tagger.py` (ONNX inference, BIO runs) and `fields.apply_tagger`: rules first, fills missing fields, a conflict keeps the rule value with `tagger_conflict` and confidence 0.5. Without a tagger the record is unchanged (Phase 8 val re-run identical) | `pytest tests/app/test_tagger_merge.py` |
| 5 Evaluation | `evaluate.py`: extraction and verify with and without the tagger; settings swept on val (cut-off 0.3, confidence the lower of OCR and tagger) | `docs/RESULTS.md` section 3 |

Exit criteria:

| Criterion | Result |
|---|---|
| Field accuracy improves over Phase 7 on the test split (both numbers recorded) | Met on val, as the owner chose (D123): 0.9753 to 0.9777 overall, 0.9393 to 0.9464 on photos, digital and scan unchanged. Test in Phase 27 |
| Conflicts between rules and tagger produce low confidence, not silent picks | Met. The rule value stays, flagged `tagger_conflict`, confidence capped at 0.5; verify then reports could not verify (tests in `tests/app/test_tagger_merge.py`) |

Card test: extraction accuracy before and after is in `analysis/field_tagger/results/muril_v1_val_sample.json` (val, not test, as above).

Test results (2026-11-12): 1,092 passed, 21 skipped (Docker and model-file tests skip where those are absent); 21 more than at the end of Phase 12. ASVS check, Bandit, Semgrep and gitleaks clean.

Changes to earlier phases: `app/legalhash/fields.py` gains an optional tagger (`extract(..., tagger=None)` unchanged without it); `.gitignore` already covered `data/field_tagger/`.

Known issues:
- The gain is small, and most conflicts (114 of 133 on photos) flag a value the rules read right; on val this added one Inconclusive and removed one false alarm on photos.
- The tagger probabilities are low (F1 0.768); a cut-off fixed before training (0.9) used nothing, so it was chosen on val (0.3).
- Another 905 MB model; Phase 15 decides whether the worker ships it (D129).
- Not merged to `main`: waiting for the owner.

### Phase 14: Stamp and signature check (2026-11-12, done on val)

Branch `phase-14` (from `phase-13`; local, not pushed).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Visual check | `app/legalhash/visual.py`: coloured ink regions, ORB alignment, template search for each region, four measures (ink left, pHash, mask overlap, ring profile for stamps), dark pixels for grey copies, new ink as added stamps or marks; measuring and deciding are separate so thresholds can be chosen on data | `pytest tests/app/test_visual.py` |
| 2 Measurement | `ml/eval/visual/run.py`: all 990 relevant val copies measured once, thresholds swept, separately for seals and signatures and for pen marks | `python -m ml.eval.visual.run measure`, then `evaluate` |
| 3 Change list | `change_items`: verify-style entries (visual_removed, visual_changed, visual_added; key stamp, signature or annotation) with the box on the original and, through the alignment, on the copy | `pytest tests/app/test_visual.py` |

How it got here (each step measured on val): a fixed saturation threshold missed thin signatures and counted a photo colour cast as ink (Lab colour against the local paper fixed it); grey scans have no colour (dark pixels instead); format-only copies move the stamp (template search); pHash cannot see the ring letters of a swapped stamp (ring profile, 0 to 7 of 21); one decision for seals and pen marks traded one against the other (two families).

Exit criteria:

| Criterion | Result |
|---|---|
| Catch rate and false alarm rate measured on validation | Met: seals and signatures 76 of 90 (0.844), false alarm 29 of 810 honest copies (0.036; digital 0.007, scan 0.019, photo 0.081); pen marks 0 of 90 (`docs/RESULTS.md` section 4) |
| Region location shown in the change list | Met: each change is an entry with its box on the original page and on the copy; a reported box overlaps the labelled box in 74 of 76 caught copies |

Card tests: stamp removal and signature swap caught; an honest copy (turned, shifted, blurred, grey or colour) not flagged; stamp swap: the ring measure separates it (0.43 against 0.95 for the same stamp) but, at the threshold chosen on val, a swap scoring like this one is missed, as 14 of 21 val swaps are. The test states this rather than passing with a hand-set threshold.

Test results (2026-11-12): 1,106 passed, 21 skipped (Docker and model-file tests skip where those are absent); 14 more than at the end of Phase 13. ASVS check, Bandit, Semgrep and gitleaks clean.

Changes to earlier phases: none.

Known issues:
- Pen marks are not caught (D131).
- Stamp swaps: 7 of 21 on val.
- Photos: 8.1% false alarm on honest copies; Phase 15 decides Tampered or warning for photos (D131).
- 13 of 990 copies could not be aligned on a page; new marks are not checked on 124 grey copies with another layout.
- Synthetic stamps and signatures only (the generator draws them); real stamps vary more.
- Not merged to `main`: waiting for the owner.

### Phase 15: Final verdict logic and model integrity (2026-11-12, done on val)

Branch `phase-15` (from `phase-14`; local, not pushed).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Verdict logic | `app/legalhash/verdict.py`: F, N and V combined as LEGAL_HASH_SPEC.md section 9; narrative changes with their sentence boxes (one box per line); negation Major, other wording Minor; seals and signatures Major | `pytest tests/app/test_verdict.py` |
| 2 Joint thresholds and ablation | `ml/eval/legal_hash/run.py` on the val sample: 48 settings, chosen by balanced accuracy (D132); ablation F, N, V, F+N, F+V, F+N+V | `docs/RESULTS.md` section 5 |
| 3 Signed registry and config | `app/legalhash/registry.py`, `model_registry.json` and `.sig`, public key committed; `ml/registry/sign.py` (key generation, build, sign); private key git-ignored (D133) | `pytest tests/app/test_registry.py` |
| 4 Worker | `app/legalhash/runtime.py`: registry check, model loading, F+N+V compare, signed fingerprint record v2 (kind `LH2`); verify job and OCR job use it; models mounted read-only from `data/models` (D134); record signing secret in `.env` | `pytest tests/app/test_runtime.py` |
| 5 UI | Change view shows narrative and stamp changes by their boxes, warnings, and an Equivalent text that names everything compared | `frontend/src/pages/live/verify.test.tsx` |
| 6 End to end | `analysis/legal_hash/stack_samples.py`: 11 dataset copies chosen before running, through nginx, the API, Valkey and the worker | `analysis/legal_hash/results/stack_samples_val.json`, `analysis/legal_hash/screens/` |

End to end on the real stack (all 8 services healthy, worker running the full Legal Hash):

| Copy | Labelled | Result | Changes found | Re-run |
|---|---|---|---|---|
| untouched, digital | Identical | Identical | | same |
| untouched, scan | Equivalent | Equivalent | | same |
| untouched, photo | Equivalent | Equivalent | | same |
| date changed (T_DATE), photo | Tampered Major | Tampered Major | date of report | same |
| negation (N_NEGATION), photo | Tampered Major | Tampered Major | narrative wording, negation flip | same |
| stamp removed, scan | Tampered Major | Tampered Major | stamp missing | same |
| signature swapped, digital | Tampered Major | Tampered Major | signature differs | same |
| modal (N_MODAL), scan | Tampered Minor | Tampered Minor | narrative wording | same |
| names in capitals (F_NAME_CASE), digital | Equivalent | Equivalent | | same |
| court stamp added, photo | Tampered Major | Tampered Major | new stamp, and a narrative detail (an OCR misread) | same |
| sentence added (N_SENTENCE_ADD), digital | Tampered Minor | Tampered Minor | sentence added, narrative wording | same |

A copy that needs reading took 12 to 18 s; the first verify after the worker starts took about 100 s (loading and hashing the two models). Each uploaded original got a signed fingerprint record v2 (3 of 3); its signature checks, and an edit makes it fail.

Exit criteria:

| Criterion | Result |
|---|---|
| Full Legal Hash runs end to end through the existing UI | Met: the 11 copies above through the real stack, results shown in the UI with their boxes (screenshots in `analysis/legal_hash/screens/`) |
| Ablation table recorded | Met: `docs/RESULTS.md` section 5 (val sample) |
| Swapped model and edited config both blocked | Met: the registry check refuses an edited threshold, an edited hash, a swapped or missing model file and another key (`tests/app/test_registry.py`), and the worker refuses to load a swapped model (`tests/app/test_runtime.py`) |

Card tests: model swap test and config tamper test as above; the full pipeline regression is the stack sample set (every re-run gives the same result) and the val ablation.

Test results (2026-11-12): 1,127 passed, 21 skipped (Docker and model-file tests skip where those are absent); 21 more than at the end of Phase 14; frontend 76 of 76; all 9 CI steps pass (tests, ASVS check, frontend tests and build, Bandit, Semgrep, pip-audit, npm audit, gitleaks).

Changes to earlier phases: verify (Phase 8) uses the full Legal Hash when the worker has a model folder (the Phase 8 rules alone otherwise, as in the tests); the OCR job (Phase 6) also stores a signed fingerprint record v2; `requirements.txt` adds cryptography 50.0.2; `.env` gets `PRAMAAN_RECORD_SIGNING_KEY` (`python tools/setup_env.py --add-missing`); compose mounts `data/models` into the worker.

Known issues:
- False alarm on honest copies goes up from 0.083 (verify v1) to 0.109 on val, mostly from the visual check on photos (D132).
- In the change list, an OCR misread of a narrative entity on a photo can show as an extra item next to the real change (seen once, on the court-stamp photo).
- The model files are not in git; another machine needs them in `data/models` (owner decides how they are shared, D134). Without them the narrative check is reported as "could not verify".
- The registry private key is in `data/keys/` on this laptop only. If it is lost, a new key and a re-signed registry are needed; keep a copy off the laptop.
- `docker compose up --build` asks for an extra permission on Docker 29.8; images are built with `docker build` (D135, README).
- Valkey's queue file was corrupted when Docker Desktop stopped; repaired with a backup in the volume (D135).
- Not merged to `main`: waiting for the owner.

### Phase 16: Authentication (2026-11-12, built, awaiting second-person review)

Branch `phase-16` (from `phase-15`; local, not pushed).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Accounts and passwords | `app/auth/models.py` (users, backup codes, sessions; migrations 0007 and 0008); `app/auth/passwords.py`: Argon2id, 12 to 128 characters, any characters, no user name or system name, offline list of the 10,000 most common passwords (D137) | `pytest tests/app/test_auth.py` |
| 2 Second factor | `app/auth/mfa.py`: TOTP (pyotp, 30 s, one step of drift, each code once), setup QR code (segno), ten single-use backup codes stored with Argon2id, TOTP secret stored with AES-256-GCM | same |
| 3 Sessions, lockout, CSRF | `app/auth/service.py`, `api.py`, `csrf.py`: 256-bit token in a `__Host-` cookie (Secure, HttpOnly, SameSite=Strict), new token after the code, 15 min idle and 8 h absolute, logout and logout everywhere, password change ends other sessions; 5 wrong passwords or codes lock for 15 min; `X-Pramaan-CSRF` header (D138, D139) | same |
| 4 Events | Every step is a custody event `auth.*`, with the user name and never a password or code | `test_no_password_or_code_reaches_the_custody_log` |
| 5 Admin tool | `app/auth/cli.py`: `create-user`, `seed-demo`, `unlock`, `reset-user`, `new-backup-codes`, `disable`, `enable`, `end-sessions` (D136) | README "Then make accounts and sign in" |
| 6 Screens | Live mode: user name and password, then the code; first sign-in sets up the app from a QR code and shows the backup codes once; session check on load; sign out on all devices; password change in Settings. The role picker stays in demo mode only | `frontend/src/pages/login/LiveLogin.test.tsx` |
| 7 Header identity | Kept for automated tests only; the stack and the phone overlay turn it off (D136) | `tests/infra/test_compose.py` |

On the real stack (all 8 services healthy, migrations at 0008, the four demo accounts made with `seed-demo`):

| Check | Result |
|---|---|
| Sign-in API through nginx (16 checks: no session gives 401; no CSRF header gives 403; wrong password and unknown user get the same 401; cookie flags; the password step alone opens nothing; the code signs in; new token after the code; the same code twice is refused; a backup code works; sign out everywhere ends both sessions) | 16 of 16 passed |
| Password step time (Argon2id, one request) | 63 and 67 ms on this laptop |
| Lockout: 5 wrong passwords on USR-AUD-3004 | attempts 1 to 4 answer 401, 5 and 6 answer 429; `auth.login_failed` x5, `auth.locked`, `auth.login_blocked`, then `auth.unlocked` after `cli unlock` |
| App role table rights on users, backup codes, sessions | UPDATE yes, DELETE no |
| Browser (headless Chrome, 11 checks): /cases sends a signed-out browser to the sign-in page; password then code; account name in the top bar; cookie not readable from scripts; still signed in after a reload; sign out returns to the sign-in page and the server answers 401; profile not left in browser storage; no sideways scroll at 390 px | 11 of 11 passed |

Exit criteria:

| Criterion | Result |
|---|---|
| MFA required for all staff roles | Met: every account needs a TOTP or backup code after the password; there is no setting to turn it off; a password-only session opens nothing (tests and stack) |
| Lockout works and is logged | Met: tests (`test_five_wrong_passwords_lock_the_account_for_15_minutes`, `test_wrong_codes_count_toward_the_lock`) and the stack run above, with the custody events |
| Auth items in ASVS checklist marked done | Mostly met: of the 45 items planned for Phase 16, 38 are Done, 1 is an accepted gap (V6.2.12 online breached-password check, D137) and 6 move on with reasons: V6.2.4 longer common-password list, V6.4.1 temporary passwords that expire, V7.5.2 list of own sessions, V14.3.1 full client storage review (Phase 22); V6.4.3 and V6.4.4 Supervisor second approval for a reset (Phase 17) |

Card tests: wrong password, wrong TOTP, lockout and unlock, session expiry (idle and absolute), replayed TOTP all in `tests/app/test_auth.py` (42 tests) and on the stack.

Test results (2026-11-12): 1,170 passed, 21 skipped (Docker and model-file tests skip where those are absent); 43 more than at the end of Phase 15; frontend 80 of 80 (4 more). The local CI run found 2 problems, both fixed and re-checked: a docs test that lists the built phases did not yet include 16, and gitleaks flagged the git-ignored `data/demo_accounts.txt` (now on its allowlist like `.env`). After the fixes: full pytest re-run as above, gitleaks clean; the other 7 CI steps (ASVS check, frontend tests and build, Bandit, Semgrep, pip-audit, npm audit) passed in that run.

Changes to earlier phases: the header identity (D82) no longer works in the stack; `current_actor` reads the session first. `.env` gets `PRAMAAN_AUTH_SECRET_KEY` and the session settings (`python tools/setup_env.py --add-missing`). `requirements.txt` adds argon2-cffi 25.1.0, argon2-cffi-bindings 26.1.0, pyotp 2.10.0, segno 1.6.6. New custody event types `auth.*`. The phone overlay now needs a demo account to sign in and sends the cookie without Secure (plain HTTP on Wi-Fi).

Known issues:
- Status "awaiting second-person review": a second person should read `app/auth/` and try the sign-in, as the security owner of this phase.
- Only 10 of the 10,000 listed common passwords are 12 or more characters long, so the list rarely refuses anything (D137).
- First-time setup of the authenticator app (QR code, backup codes) is covered by backend and frontend tests but was not clicked through in a browser on the stack: that would leave a test account in the database, which cannot be deleted.
- Saying "locked" shows that a user name exists (D139). No per-address rate limit yet (Phase 22).
- The Settings page still mixes demo tools with the live password section, and the sidebar labels it "Demo".
- The demo accounts' passwords, TOTP secrets and backup codes are in `data/demo_accounts.txt` on this laptop only (git-ignored). One of the IO backup codes there was used by the stack check.
- The phone overlay is plain HTTP: anyone on the same Wi-Fi can read the traffic, including the session cookie (warning in `docker/compose.phone.yml`).
- Not merged to `main`: waiting for the owner.

### Phase 17: Access control and insider controls (2026-11-13, done)

Branch `phase-17` (from `phase-16`; local, not pushed). Owner choices before building: approvers split by action, case members must be real accounts with their account role, approvals as an API now and the screen in Phase 26 (D140, D141).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Access gate | `require_member` raises `AccessDenied`; one error handler writes an `access.denied` custody event (route, method, IDs from the path, never content); upload and verify keep their own refusal events. Case members must be existing, enabled accounts with their account role (D140). `GET /custody/events` for Auditors only, every search logged. `/admin/users` for Admins: list (no secrets), disable (ends sessions), enable, unlock, set IO, Court Clerk or Auditor role | `pytest tests/app/test_access.py` |
| 2 Two-person rule | `app/access/approvals.py`, `/approvals`, migration 0009: ask with a reason, a different eligible person approves or rejects, the person who asked carries it out once within 24 hours. Built: grant Supervisor or Admin, reset password and second factor. Refused until built: key rotation (18), legal hold release and archive (21), bulk export (not yet planned). The admin tool can no longer grant Supervisor or Admin or reset accounts (D141, D142) | `pytest tests/app/test_approvals.py` |
| 3 Access matrix | `app/access/matrix.py` (43 routes x 5 roles, field-level rules) generates `docs/ACCESS_MATRIX.md` (`tools/access_matrix.py`); a test sends every route as every role | `pytest tests/app/test_access_matrix.py` |

On the real stack (all 8 services healthy, migrations at 0009, demo Admin `USR-ADM-0001` added with `seed-demo`; the other four demo accounts left as they were):

| Check | Result |
|---|---|
| 17 checks through nginx with signed-in demo accounts: Admin lists accounts without password data; Admin refused on a document, a case's document list and a page image, and on the custody log; Auditor reads the log and finds those 4 `access.denied` events; Auditor refused on evidence; a Supervisor outside the case refused (IDOR); role grant asked by the Admin, own approval refused, not carried out before approval, approved by the Supervisor, carried out only by the Admin, once; role put back; the three approval steps in the custody log | 17 of 17 passed |
| App role rights on `approval_requests` | UPDATE yes, DELETE no |
| The IO still reads their own cases after the change | 3 cases, documents listed |

Exit criteria:

| Criterion | Result |
|---|---|
| Every access matrix cell has a passing test | Met: `tests/app/test_access_matrix.py` sends all 33 guarded routes as all 5 roles (165 cells), every case route as an IO of another case (18 IDOR checks), every route without a session (41), and fails if a route is missing from the matrix or skips `current_actor` (229 tests) |
| Admin evidence access blocked and logged | Met: tests (`test_an_admin_opening_evidence_is_refused_and_logged`, `test_refusals_are_in_the_custody_log`) and on the stack, read back by the Auditor |
| Two-person rule enforced on all listed actions | Met for the actions that exist: role grants and account resets (`tests/app/test_approvals.py`, 24 tests, and the stack). Key rotation, legal hold release, archive and bulk export do not exist yet; they are refused through the approval module until their phases build them on it, so nobody can do them alone. The case rule (a Supervisor of the same case) is tested with a stand-in action |

Card tests: IDOR for every resource (every case route), admin content access denied and logged, one person cannot approve their own request.

ASVS: 13 of the 14 items planned for Phase 17 are Done (V2.3.1, V2.3.2, V2.3.4, V6.4.3, V6.4.4, V7.4.2, V8.1.1, V8.1.2, V8.2.1, V8.2.2, V8.2.3, V8.3.1, V16.3.2); V2.2.3 moves to Phase 21 (the legal hold and archive rule). Checklist total: Done 91, Planned 90, Not applicable 69, Accepted gap 3.

Test results (2026-11-13): 1,440 passed, 21 skipped (Docker and model-file tests skip where those are absent); 270 more than at the end of Phase 16 (229 of them the access matrix); frontend 80 of 80; all 9 CI steps pass (tests, ASVS check, frontend tests and build, Bandit, Semgrep, pip-audit, npm audit, gitleaks).

Changes to earlier phases: refused case reads now also write `access.denied`; adding a case member needs a real account with that role (tests make accounts with `Api.account`); the admin tool lost `reset-user` and `new-backup-codes` (now two-person requests) and makes only IO, Court Clerk and Auditor accounts plus the first Admin; `seed-demo` adds `USR-ADM-0001`; new setting `PRAMAAN_APPROVAL_HOURS` (24).

Known issues:
- No approvals screen yet (owner choice: Phase 26). Approvals are used through the API.
- In live mode the web app shows an Admin as an Auditor (no Admin screens yet); the Admin's actions are API only.
- When an account's role changes, its existing case memberships keep the old case role, so the user cannot act in those cases until a member adds them again with the new role. This is deliberate (a role change does not quietly widen case access) but not yet explained in the UI.
- Someone with shell access to the server or the database can go around these rules; the transparency log (Phase 20) is what detects that.
- Not merged to `main`: waiting for the owner.

### Independent review of Phases 16 and 17 (2026-11-25)

The BUILD_PLAN gate for security phases asks for a second team member's review. As an alternative (`docs/COMPLETION_CHECKLIST.md` item 1.3), a separate AI reviewer read `app/auth`, `app/access`, the migrations and the sign-in screens without being told the author's conclusions. **This is an AI review, not a team member's.** It found 7 problems. All are fixed, each with a test:

| # | Severity | Finding | Fix | Test |
|---|---|---|---|---|
| 1 | Medium | Requests sent at the same moment overwrote each other: the lockout never tripped, and one TOTP or backup code signed in twice | Row lock per sign-in step; atomic failure count; conditional updates for TOTP steps and backup codes (D144) | `tests/app/test_auth_races.py`: the 3 tests fail on the earlier code and pass now |
| 2 | Medium | A reset gave the whole temporary password to the Admin who asked, who could sign in as the user and reach their evidence | Split knowledge: one half to the approver, one to the asker; forced change at first sign-in; 24-hour expiry (D143) | `test_account_reset_splits_the_password_between_the_two_people`, `test_after_a_reset_the_only_step_is_changing_the_temporary_password`, `test_a_temporary_password_expires_after_a_day`, frontend `after a reset, asks for a new password before signing in` |
| 3 | Low | A second enrolment session could replace a finished setup; enrolment ignored the lock | Enrolment refuses an enrolled account and respects the lock | `test_a_second_enrol_session_cannot_replace_a_finished_setup`, `test_enrol_confirm_respects_the_lock` |
| 4 | Low | An unknown user name (possibly a password typed in the wrong box) was stored as typed in the custody log | Stored as a keyed 16-character hash | `test_wrong_password_and_unknown_user_get_the_same_answer` |
| 5 | Low | A cancel could overwrite a request that was just carried out | Conditional update | `test_a_cancel_cannot_overwrite_a_request_that_was_carried_out` |
| 6 | Low | One request could not be fetched once more than 500 existed | Direct lookup | `test_an_old_request_is_still_found_among_many` |
| 7 | Low | No way to get new backup codes after migration 0008 retired the old ones; stale docs | `POST /auth/backup-codes` with a fresh app code; docs fixed | `test_a_user_renews_their_own_backup_codes_with_an_app_code` |

Migration 0010 adds `users.must_change_password`, `users.temp_password_expires_at` and `approval_requests.sealed_secret`. The access matrix has one more route (`POST /auth/backup-codes`). ASVS V6.4.1 (temporary passwords) is now Done. The reviewer also confirmed the parts it found correct (session fixation, session limits, CSRF, secrets kept out of logs, the approval rules, separation of duties); its full list is summarised in D143 and D144.

Test results (2026-11-25): 1,453 passed, 21 skipped; frontend 81 of 81; all 9 CI steps pass. On the real stack (migrations at 0010, a throwaway account `USR-CHK-0002` made for the check and disabled after it): 15 of 15 checks. 10 wrong passwords sent at the same moment gave 4 x 401 then 6 x 429, with one `auth.locked` event and failure counts 1 to 5 in order; the Admin's half alone, the Supervisor's half alone and the old password were all refused; both halves passed, then app setup, then a session that opened nothing until the password was changed.

### Phase 18: Encryption and keys (2026-11-25, done)

Branch `phase-18` (from `phase-17`; local, not pushed). Owner choices before building: OpenBao on disk, and reset the dev data (D145, D148).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Envelope encryption | `app/crypto/`: a fresh 256-bit data key per stored object, AES-256-GCM, bound to its storage location, wrapped by the KEK in OpenBao Transit; `EncryptingObjectStore` (originals, verify copies) and `EncryptingDerivedStore` (cleaned page images) around the existing stores; `object_keys` and `key_usage` tables, append-only (migration 0011); reads fail closed (D146) | `pytest tests/app/test_crypto.py` |
| 2 OpenBao for real | OpenBao server with raft storage in a volume and an audit log; `openbao-init` job (initialise once, unseal at every start, KEK, named secrets, policies, one token per service); keys out of `.env` and compose (D145) | `tests/app/test_bao_bootstrap.py`, `tests/infra/test_compose.py` |
| 3 Rotation and migration | `key.rotate` through the two-person rule re-wraps every file's data key; `python -m app.crypto.migrate` encrypts files stored before Phase 18 | `tests/app/test_crypto_rotate_migrate.py` |
| 4 Content in the database | OCR text, field maps and fingerprint records encrypted per row inside their JSON columns (threat T15, D147) | `tests/app/test_crypto_dbfield.py` |
| 5 Docs | `docs/KEY_MANAGEMENT.md` (hierarchy, inventory, rotation, backup and recovery, production path); threat model status section; README; testing guide section 11b | |

Checked by hand against a real OpenBao 2.7.1 before wiring it in:
- **First run:** set everything up, then two restarts.
- **Token limits:** the worker cannot rotate the KEK or read the sign-in secret, and the API cannot read the field key.
- **Rotation:** re-wrapping works, and old wrapped keys still open.
- **Restarts:** a key wrapped before a restart opens after it.
- **Audit log:** written.

Along the way, OpenBao 2.7 turned out to have no plain "file" storage (raft is used), and to refuse audit devices through its API (declared in its config instead).

On the real stack, after the dev data reset (all 8 services healthy, 3 setup jobs exited 0, migrations at 0011, demo accounts re-created):

| Check | Result |
|---|---|
| Upload FIR-0038, recorded SHA-256 is of the file as received; page preview decrypts for an allowed reader; OCR runs in the worker on the encrypted original | All passed |
| Untouched copy; date-changed photo pair | Identical; Tampered (Major), `date_of_report` |
| Raw stored objects, read without decryption | 3 of 3 originals and copies and 2 of 2 page images encrypted; none readable as PDF, JPEG or PNG |
| Key rotation through two people (own approval refused) | Version 2 to 3, 5 data keys re-wrapped; pages still open |
| Full `docker compose down` and `up` | `openbao-init` unsealed; page opens; a re-run of the check in the worker gives the same answer; change view values and extracted fields readable for an allowed reader |
| Database dump searched for the FIR's place names | None in any table; 5 content rows encrypted (before the change: 4 tables held them) |
| `key_usage` (first run) | wrap 5, unwrap 7, rotate 1, re-wrap 5; app role cannot change or delete rows in `object_keys` or `key_usage` |
| OpenBao audit log | written (165 lines after the first run) |
| Worker temp space after jobs | `/tmp` is in memory and held 0 files |
| `.env` | no key settings left; the OpenBao bootstrap folder is git-ignored |

Exit criteria:

| Criterion | Result |
|---|---|
| All originals encrypted at rest (checked by reading raw objects) | Met: every stored object and page image on the stack starts with the encryption header and contains no readable file; the dev data was reset first, so no plaintext from before is left (D148) |
| Rotation tested with no data loss | Met: on the stack (version 2 to 3, every page still opens, again after a full restart) and in tests, where KEK version 1 is then retired and every file still opens |
| No keys in code or env files except the OpenBao bootstrap | Met: `.env` and compose hold no key or token (tests check both); the API's and worker's keys are read from OpenBao at start; only `docker/secrets/openbao/` (git-ignored) holds the unseal key, root token and service tokens |

Card tests: raw stored object not readable; decrypt round trip; rotation leaves all files readable; tampered ciphertext fails authentication (`test_a_changed_stored_object_is_refused`, `test_a_swapped_stored_object_is_refused`).

Independent AI review of the Phase 18 code (an AI reviewer that did not write it, not a team member). It found nothing high-severity and 6 issues, each confirmed by running a probe. All are now fixed or documented, with tests:
1. **Tampering read as an outage (medium).** A changed encrypted file was reported as "storage unavailable" or a 500. Now an integrity failure is its own error, and it gives the existing "original changed" answer (API 409, job failure without retries).
2. **Plain or copied database values (low to medium).** A plain value in an encrypted column was accepted. It is now refused unless `PRAMAAN_ALLOW_PLAIN_CONTENT_ROWS` is set. Copying an encrypted value between rows of the same table still opens: documented, and left to the Phase 20 log.
3. **Page images (low).** A replaced page image with no header was returned. It is now refused.
4. **Rotation during an OCR retry (low).** A page image could fail to open. Reads now fall back to the object's own header.
5. **Docs overclaimed the key-use log (low).** Corrected: database-row key uses and start-up secret reads are in OpenBao's audit log only.
6. **Smaller gaps (low).** An upload no longer fails after its file is stored if only the key row write fails. The setup job checks its folder is writable before initialising, writes private files from the start, gives tokens no default policy and revokes a replaced token. Documented: a restarted OpenBao comes back sealed, and encryption is off by default outside the stack.

ASVS: 10 of the 11 Phase 18 items Done (V11.1.1, V11.1.2, V11.2.1 to V11.2.3, V11.3.1 to V11.3.3, V13.3.1, V13.3.2); V14.2.4 moves to Phase 21 (retention and archive controls). Checklist total: Done 102, Planned 79, Not applicable 69, Accepted gap 3. Threat rows T11, T15, T27 and T50 mitigated, T23 partly (THREAT_MODEL.md section 7).

Test results (2026-11-25): 1,493 passed, 21 skipped (Docker and model-file tests skip where those are absent); 40 more than after the Phase 17 review fixes; frontend 82 of 82; all 9 CI steps pass (tests, ASVS check, frontend tests and build, Bandit, Semgrep, pip-audit, npm audit, gitleaks).

Changes to earlier phases:
- The stack's API and worker get their keys from OpenBao (the settings still exist for tests).
- `.env.example` has no key settings.
- `setup_env.py` creates `docker/secrets/openbao/`.
- Approval actions receive a context (sign-in secret, key service).
- The field maps, OCR results and fingerprints models use an encrypted JSON column type.
- The dev data was reset twice (the second time to drop rows written before content encryption), and the demo accounts have new passwords in `data/demo_accounts.txt`.

Known issues:
- **Back up the OpenBao volume and the unseal key** (`pramaan_baodata` and `docker/secrets/openbao/bootstrap/unseal.key`). If either is lost, all encrypted evidence is unreadable for good. Today both are on this laptop only.
- Database rows keep the KEK version they were written with, so old KEK versions are not retired (KEY_MANAGEMENT.md section 5).
- The sign-in secret, field HMAC key and record signing key rotate only by hand, with side effects.
- One unseal key and a kept root token are demo simplifications. OpenBao's listener is plain HTTP inside the internal Docker network, with TLS planned for Phase 22.
- Second-person review of this phase: an independent AI review only (above); a team member's review is still the BUILD_PLAN gate.
- If OpenBao restarts on its own it comes back sealed; run `docker compose up -d --wait` again (KEY_MANAGEMENT.md section 6).
- Not merged to `main`: waiting for the owner.

### Phase 19: Sealing (2026-11-26, done)

Branch `phase-19` (from `phase-18`; local, not pushed). The design came from the architect (D149 to D155).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Seals | `app/seal/`: canonical intake record (IDs, plaintext SHA-256, size, media type, uploader, time, storage place), signed through the OpenBao Transit key `pramaan-seal` inside the upload transaction (fail closed), stored in append-only `seals`; time-stamp attempts in append-only `seal_timestamps` (migration 0012) | `tests/app/test_seal.py` |
| 2 Time-stamps | RFC 3161 request and token check (`asn1crypto` and `cryptography`); Celery task `pramaan.seal_timestamp` with backoff and "timestamp pending"; `python -m app.seal.requeue`; local test TSA container `tsa` (`docker/tsa/`, OpenSSL makes the replies); optional `docker/compose.freetsa.yml` | `tests/app/test_seal.py`, `tests/infra/test_compose.py` |
| 3 Verify | Pure functions in `app/seal/verify.py`; offline tool `tools/verify_seal.py`; live check in the seal endpoint (signature, record matches the stored version, token against the TSA certificate) | `python tools/verify_seal.py --help` |
| 4 API and UI | `GET /documents/{id}/versions/{n}/seal` and `GET /seal/public-keys` (no sign-in); access matrix and its document regenerated; custody events `seal.created`, `seal.timestamped`, `seal.viewed`; "Seal" box on the live document page | `tests/app/test_access_matrix.py`, frontend tests |
| 5 Keys | `pramaan-seal` made by `openbao-init`; the API policy may sign, read and rotate it, the worker has no access; `key.rotate` accepts target `pramaan-seal`; TSA key and certificates made by `tools/setup_env.py` | `tests/app/test_bao_bootstrap.py` |
| 6 Fingerprints | Every kind the worker writes is signed: kind F is now stored in the same signed envelope as kind LH2 (D154) | `test_the_fingerprint_record_is_signed_like_the_other_kind` |
| 7 Docs | `docs/KEY_MANAGEMENT.md` (inventory, rotation, backup, section 10), threat model rows T10, T47, T52, ASVS items, README, testing guide section 11c, licences | |

Libraries added (pinned; licences in `docs/LICENCES.md`):
- `asn1crypto` 1.5.1 (MIT, no dependencies) in `requirements.txt`: reads and builds the DER of RFC 3161 requests and tokens.
- OpenSSL (Apache-2.0) is already in the `python:3.12-slim` image; the local TSA calls `openssl ts -reply`. Nothing was added to the API or worker image for it.
- `rfc3161ng` (listed as chosen in Phase 1) was rejected: it needs pyasn1, pyasn1-modules, python-dateutil and requests (D151).

On the real stack (9 services healthy, migrations at 0012, OpenBao key `pramaan-seal` created on `docker compose up`):

| Check | Result |
|---|---|
| New upload (FIR-0038, type FIR): seal and signature | Sealed at once; signature check OK, Ed25519, key `pramaan-seal` version 1 |
| Time-stamp | "timestamp pending" right after the upload; stamped by the worker within seconds; check OK; label "local test TSA, not a trusted authority" |
| Token checked outside our code | `openssl ts -verify` on the stored token: `Verification: OK` |
| Offline tool, good seal (public key and TSA certificates from `/seal/public-keys`, no sign-in) | `signature OK`, `time-stamp OK`, `OK`, exit 0 |
| Offline tool, one number in the record changed | `FAILED: the signature does not match the record`, exit 1 |
| `tsa` container stopped, then a new upload | Upload accepted (201); "timestamp pending", 3 failed attempts in 25 s, last error "the TSA could not be reached"; signature check still OK |
| `tsa` started again | The same seal was stamped by the worker's retry; check OK |
| Two-person rotation of `pramaan-seal` | Own approval refused (403); a Supervisor approved; execute gave version 1 to 2; the earlier seal still verifies (live and offline with the version 1 key); a new upload is signed with version 2; `/seal/public-keys` lists versions 1 and 2; a version 1 seal fails with the version 2 key |
| Key limits in OpenBao | Worker token: sign, read and rotate `pramaan-seal` all 403; its own KEK use 200. Seal key: `exportable` false; export of the private key 403 |
| Database | `seals` and `seal_timestamps` exist; the app role is refused UPDATE, DELETE and TRUNCATE (`permission denied`); `key_usage` has `sign` and `rotate` rows for `pramaan-seal`; the custody log has `seal.created`, `seal.timestamped`, `seal.viewed` and `key.rotated`; the stored record holds IDs, hash, size, uploader, time and storage place and no document text |
| A document stored before Phase 19 | Shows "Not sealed (stored before sealing existed)" |
| Access | Auditor 403, a Clerk who is not a member 403, no session 401 |
| `tsa` container | read-only root, `cap_drop` ALL, only the backend network, no published port; the API and the worker see only `ca.pem` and `tsa.pem` (no key) |
| Web page | The built frontend image contains the new seal text (checked in the bundle); the box itself is tested with vitest. I did not look at it in a browser |
| `docker/compose.freetsa.yml` | `docker compose config` merges it as intended (the worker and the API change; the worker gets `egress`). **Not tried against freetsa.org** |

Exit criteria:

| Criterion | Result |
|---|---|
| Every new document has a signed intake record and a timestamp token | Met on the stack for new uploads (before and after the key rotation, and after a TSA outage). When the TSA is down the record is signed at once and the token follows (pending state, D153) |
| Tampered seal detected in tests | Met: `tests/app/test_seal.py` changes one byte or field of the record, the signature, the stored record in the database, a signed record for another file, and the token (its signed part and its signature); every one fails |

Card tests: valid seal verifies (`test_a_valid_signature_verifies_and_one_changed_byte_fails`); one changed byte fails (also `test_every_byte_of_the_canonical_record_is_covered`); a token verifies against the TSA certificate (`test_a_token_verifies_against_the_tsa_certificate`).

Test results (2026-11-26): 1,528 passed, 21 skipped (Docker and model-file tests skip where those are absent); 35 more than after Phase 18 (1,493), 23 of them in the new `tests/app/test_seal.py` and the rest in the compose, access matrix, bootstrap and migration tests; frontend 86 of 86 (4 new); all 9 CI steps pass (tests, ASVS check, frontend tests and build, Bandit, Semgrep, pip-audit, npm audit, gitleaks).

ASVS: V1.3.6, V9.2.4, V11.6.1, V15.3.2 and V16.5.2 are Done (the 5 items planned for Phase 19). Checklist total: Done 107, Planned 74, Not applicable 69, Accepted gap 3. Threat rows T10 and T47 partly, T52 mitigated (THREAT_MODEL.md section 7).

Changes to earlier phases:
- Kind F fingerprint records are signed and stored in the envelope `{record, signature, public_key, algorithm}` when the worker has the signing key (D154). Records written before stay as they were.
- `key.rotate` accepts the target `pramaan-seal` as well as `pramaan-kek` (D149); the access matrix text changed with it.
- The upload now also signs, queues a time-stamp job and may answer 503 `sealing_unavailable` (only when `PRAMAAN_SEAL_AT_INTAKE` is on, which the stack sets; tests leave it off unless they ask).
- The API's OpenBao policy gained the seal key paths; `openbao-init` creates the key. `docker-compose.yml` has the `tsa` service (9 long-running services now); `tools/setup_env.py` also makes the TSA key and certificates (an older `.env` needs `--add-missing` once).
- `tests/app/conftest.py` `make_api` accepts `key_service`.

Known issues:
- **The default time-stamp authority is a local test TSA.** A token from it shows when that container's clock said the record existed. It is not independent proof of time, and the record, API, UI and docs all say so.
- FreeTSA is optional and was not tried. TODO: verify its address and certificates before relying on it.
- Documents stored before Phase 19 are not sealed and there is no backfill (D155).
- If the TSA is down for more than about 5 hours the worker stops retrying; run `python -m app.seal.requeue`. The same command re-queues pending seals if the queue is lost.
- An attempt row is kept for every retry (a long outage makes up to 60 rows for one seal).
- The seal proves what was recorded at intake. It cannot prove the file was original before upload. The seal endpoint rechecks the stored version row, not the stored file bytes: re-hashing stored files on a schedule is not built (threat T10 partly).
- Old versions of the seal key are never retired. Save the public keys with each backup (KEY_MANAGEMENT.md section 10), or old seals cannot be checked if the OpenBao volume is lost.
- On a Linux host the TSA key file is written with owner-only rights; the container user (10001) may need it to be readable by that user.
- The seal tests that make tokens need the `openssl` program (found on the PATH or in a usual Git for Windows folder; otherwise those tests are skipped). A first CI run on this machine skipped all 23 seal tests because of a module-wide skip; this was fixed so that only the token tests depend on it.
- Not merged to `main`: waiting for the owner.

### Phase 20: Transparency log (2026-11-27, done)

Branch `phase-20` (from `phase-19`; local, not pushed). Design from the architect (D156 to D161). Details: `docs/TRANSPARENCY_LOG.md`.

| Step | What was built | How to run or check |
|---|---|---|
| 1 Tree | `app/ledger/merkle.py`: RFC 6962 hashes, any tree size, inclusion and consistency proofs and their checks | `tests/app/test_ledger_merkle.py` |
| 2 Log | Sequencer (worker task, every 10 s, settle window 5 s, late entries), signed entries (one Transit batch call) and a signed tree head per batch; `ledger_leaves`, `tree_heads`, `ledger_alerts` (migration 0013, append-only for the app role) | `tests/app/test_ledger.py` |
| 3 Checker | `app/ledger/checker.py`: flags an edited or deleted custody row, an edited or missing leaf, bad signatures, wrong roots, inconsistent heads; alerts written once; every 5 minutes and `POST /ledger/check` | `tests/app/test_ledger.py` |
| 4 API | Auditor routes under `/ledger/` and public `GET /ledger/public-keys`; access matrix regenerated | `tests/app/test_access_matrix.py` |
| 5 Verifier | `tools/verify_ledger.py`, no imports from `app/` | `python tools/verify_ledger.py --help` |
| 6 Export | Daily `sth_YYYY-MM-DD.json` in `data/sth_exports` | real stack below |
| 7 Keys | `pramaan-ledger` made by `openbao-init`; worker signs, API reads and rotates; `key.rotate` accepts it | `tests/app/test_bao_bootstrap.py` |

No new libraries (licences unchanged). Celery beat runs inside the worker (`-B`).

Real stack (9 services healthy, migration 0013):

| Check | Result |
|---|---|
| Backfill | First sequencer run added 103 earlier events: tree size 103, signed head |
| New actions | An IO action reached the log in about 14 s (settle 5 s plus the 10 s schedule); a head is signed per batch |
| Proofs with `tools/verify_ledger.py` | Inclusion (entries 0, 57, 131 of 132): OK. Consistency 103 to 132: OK. Root rebuilt from all 132 leaves: OK. Head signature: OK |
| Changed proof, changed leaf data, shortened consistency proof | All FAIL (exit 1) |
| Export | `data/sth_exports/sth_2026-11-26.json` written by the worker; `verify_ledger.py export` OK |
| Two-person rotation of `pramaan-ledger` | Own approval 403; Supervisor approved; version 1 to 2; next head signed with version 2; all 6 heads verify with keys 1 and 2; consistency across the rotation OK; 165 leaves rebuild OK; the old export file still verifies |
| Key rights | API sign `pramaan-ledger`: 403 (can read public keys); worker sign: OK; worker on `pramaan-seal`: 403 |
| Attack 1: edit custody event 20 in PostgreSQL as the admin | Worker check logged `ledger.alert` `row_edited`; `POST /ledger/check` as Auditor: `ok=false`, `row_edited` with leaf 19 and both hashes |
| Attack 2: delete custody event 25 | `ok=false`, `row_deleted` (leaf 24); `ledger_alerts` has 2 rows |
| App login on those tables | UPDATE, DELETE and TRUNCATE on `custody_events`, `ledger_leaves`, `tree_heads`, `ledger_alerts`: all `permission denied`; SELECT works |
| After restoring both rows as the admin | Check `ok=true`; **the 2 alerts stay** (append-only). This is expected |
| Access | IO and no-session routes: 403 and 401; public keys need no sign-in |

Exit criteria: direct DB edits and deletes detected: met (tests and real stack). Proofs verify with a standalone script: met. Daily export runs: met (task, file written on the real stack; the schedule is hourly and writes once a day).

Test results (2026-11-27): 1,620 passed, 21 skipped (92 more than after Phase 19: 1,528); frontend 86 of 86; all 9 CI steps pass.

ASVS: V16.1.1, V16.2.1, V16.2.3 and V16.4.2 are Done. Checklist total: Done 111, Planned 70, Not applicable 69, Accepted gap 3. Threat rows T03, T20, T21, T23 mitigated; T14, T18, T19 with limits (THREAT_MODEL.md section 7).

Changes to earlier phases: new custody event types `ledger.viewed`, `ledger.checked`; `key.rotate` accepts `pramaan-ledger`; the worker now starts with `-B`; the worker and API policies gained the log key paths; the worker mounts `./data/sth_exports`; the rotate result note is generic.

Known issues and limits:
- No UI: left for Phase 26.
- Only custody events are in the log. Fingerprint and verdict rows are signed (Phase 7, 19) but not logged.
- An event can be edited in the settle window before it is sequenced; an insider with full database and key access could re-sign the whole log. Only the exported heads the Auditor keeps outside catch that.
- Each sequencer run and proof request reads all leaf hashes (fine at this scale).
- No published Certificate Transparency test vectors are used. TODO: verify with authoritative vectors.
- The first export at worker start finds no head on a fresh install; the hourly job writes it within the hour.
- Not merged to `main`.

### Verify when Docker is on (running list)

One session with Docker clears these. Phase 4 adds nothing to this list. Phase 5 adds five rows.

| From | Check | Command |
|---|---|---|
| Phase 3 | All 8 services healthy | `python tools/setup_env.py`, `docker compose up -d --build --wait`, `docker compose ps` |
| Phase 3 | `/health` OK against real services | `docker compose exec api python -m app.health_cli` (exit code 0) |
| Phase 3 | GitHub CI green | Re-enable git, commit, push, check the Actions run |
| Phase 3 | Fresh clone runs from README | Clone on a second machine and follow README only |
| Phase 5 | Migration 0002 on real PostgreSQL; the app role cannot UPDATE or DELETE evidence rows or create tables | `PRAMAAN_IT=1 pytest tests/integration/test_postgres_real.py -v` (with the integration overlay up) |
| Phase 5 | `storage-init` creates the bucket with versioning and a COMPLIANCE lock | `docker compose logs storage-init` shows the bucket ready; `test_bucket_has_versioning_and_compliance_lock` |
| Phase 5 | SeaweedFS refuses overwrite and delete of a locked original | `PRAMAAN_IT=1 pytest tests/integration/test_storage_seaweedfs.py -v` |
| Phase 5 | Full upload through nginx, API, PostgreSQL and SeaweedFS stores the SHA-256 | `PRAMAAN_IT=1 pytest tests/integration/test_upload_stack.py -v` |
| Phase 5 | SeaweedFS accepts the boto3 checksum settings, Content-MD5 and If-None-Match | Covered by the two tests above; if a PUT fails, check D86 and the API log |

### Phase 21: Chain of custody, legal hold, archive (2026-11-27, done)

Branch `phase-21` (from `phase-20`; local, not pushed). Design from the architect (D162 to D167). Details: `docs/CUSTODY.md`.

| Step | What was built | How to run or check |
|---|---|---|
| 1 Backend | Timeline `GET /documents/{id}/custody`; labels for every event type; legal hold (`POST /documents/{id}/legal-hold`); release and archive executors on the two-person approvals; archive blocks new versions; hold and archive status in document responses; tables `legal_holds`, `legal_hold_releases`, `archive_records` (migration 0014, append-only for the app role) | `tests/app/test_custody_phase21.py` |
| 2 Access | Two routes added to `app/access/matrix.py`; `docs/ACCESS_MATRIX.md` regenerated (56 routes) | `tests/app/test_access_matrix.py` |
| 3 UI | `CustodyPanel.tsx`: timeline, hold form, ask to release or archive, hold and archived badges (document page and case list) | `frontend/src/pages/live/live.test.tsx` |
| 4 Docs | `docs/CUSTODY.md`, ASVS, threat model, checklist, testing guide | |

No new libraries (licences unchanged).

Real stack (9 services healthy, migration 0014; images rebuilt with plain `docker build`; no volumes touched):

| Check | Result |
|---|---|
| Upload `FIR-0038.pdf` (FIR) in a new case | 201. Timeline (IO): `document.uploaded` (log 196), `seal.created` (197), `seal.timestamped` by worker (198), each with its label. Auditor (not a member): 200. Admin: 403 |
| Place a hold (IO, with reason) | 201; detail shows `legal_hold_active: true` |
| Archive request while the hold is active | 409 `legal_hold_active` |
| Release asked by the IO, approved by the IO | 403 `own_request` |
| Release carried out without approval | 409 `not_approved` |
| Release approved by an Admin | 403 (not a case member) |
| Release approved by USR-SHO-1002 (Supervisor member), carried out by the IO | 200; hold released |
| Archive request, then a new hold while it is open | 409 `archive_request_open` |
| Archive carried out before approval | 409 `not_approved` |
| Archive approved by the Supervisor, carried out by the IO | 200; detail `archived: true`; list shows it |
| Archived document: page image, seal check, verification list | 200, 200 (signature OK), 200 |
| Archived document: new version | 409 `document_archived` (an `upload.rejected` event) |
| Archived document: send a copy for checking | 201 (still allowed) |
| DELETE, PUT, PATCH on `/documents/{id}` | 405 each |
| App login on the new tables (`SET ROLE pramaan_app`) | DELETE, UPDATE and TRUNCATE: `permission denied`; SELECT works |
| Timeline after the run | 23 of 23 events had a log index after the sequencer ran; `POST /ledger/check`: `ok: true` |

Exit criteria: custody view complete for every action type: met (label test over `EVENT_TYPES`, timeline on the real stack). Evidence cannot be deleted through any route: met for the API (route tests, 405 on the real stack). Legal hold enforced and tested: met (tests and real stack).

Earlier-phase changes: `document.archive` and `legal_hold.release` now have executors (the old "not available yet" tests and the stand-in executor test were replaced by real-flow tests; `export.bulk` is still refused). Approval events for these actions now carry the document id. `app/evidence/documents.py` and `api.py` return hold and archive status. `add_version` refuses an archived document.

Test results (2026-11-27): 1,675 backend tests collected (34 more than after Phase 20: 1,641) and the CI pytest step passed (the per-test pass and skip counts were not printed by the CI summary; Phase 20 had 21 skipped); frontend 90 of 90 (4 new); all 9 CI steps pass (pytest, asvs-checklist, frontend-tests, frontend-build, bandit, semgrep, pip-audit, npm-audit, gitleaks).

ASVS: V1.2.9, V2.2.3 and V14.2.4 are Done; V5.4 moves to Phase 22 (no download route exists yet). Checklist total: Done 114, Planned 67, Not applicable 69, Accepted gap 3. Threat rows T45 (partly) and T17 (partly) in THREAT_MODEL.md section 7.

Known issues and limits:
- There is no un-archive in this version, and no screen for deciding approvals (API only until Phase 26).
- "No delete" is proved for API routes and for the three new tables. Someone with database owner or shell access can still go around it; the Phase 20 log is what detects a changed custody row. The S3 delete refusal comes from Object Lock (Phase 5); it was not re-run in this phase.
- The timeline is capped at 1,000 items per page (default 500); there is no query timeout yet (Phase 22).
- A hold does not stop new versions or reading. It blocks archive only (REQUIREMENTS.md 4.2).
- Secure cookies: over plain http on 127.0.0.1 a script has to send the session cookie by hand (browsers do it on their own).

### Phase 22: App hardening (2026-11-27, done)

Branch `phase-22` (from `phase-21`; local, not pushed). Design from the architect (D168 to D178).

| Step | What was built | How to run or check |
|---|---|---|
| 1 Backend | `app/evidence/scan.py` (clamd INSTREAM client, quarantine, fail closed); PDF decompression and page-pixel guards in `filetypes.py`; `client_ip` behind trusted proxies (`app/deps.py`); `GET /auth/sessions` and `POST /auth/sessions/{id}/end`; `Clear-Site-Data` on logout; wider log redaction; `no-store` on every API response; second common-password list (5,000 entries of 12 or more characters) | `tests/app/test_hardening.py` (30 tests) |
| 2 Web server | `frontend/nginx.conf`: HTTPS (TLS 1.2 and 1.3, ECDHE only), 301 from 8080, security headers on every response, CSP, TRACE refused, rate limits, forwarding headers replaced; certificate made by `tools/setup_env.py` into `docker/secrets/tls/` (`--lan-ip` for the phone); phone overlay now HTTPS with the Secure cookie kept | `tests/infra/test_compose.py` (6 new tests) |
| 3 Stack | clamd `StreamMaxLength` 128M; `storage-init` makes the locked `pramaan-quarantine` bucket; new settings in `.env.example` | `docker compose up -d --wait` |
| 4 Docs | ASVS, threat model, decisions, README (certificate, real certificate, limits, scan), testing guide section 11f, demo script, key management | |

New library: none. Data added: `app/auth/common_passwords_12plus.txt` (SecLists, MIT; `docs/LICENCES.md`).

Real stack (9 services healthy; images rebuilt with plain `docker build`; no volumes touched; `setup_env.py --add-missing` added 6 settings and the certificate, existing values kept). Run with a script that reads the demo accounts itself and prints no secret:

| Check | Result |
|---|---|
| `http://127.0.0.1:8080/some/page?x=1` | 301 to `https://127.0.0.1:8443/some/page?x=1`; `/healthz` 200; `/api/...` 421 (no silent redirect) |
| TLS handshakes | TLS 1.3 (`TLS_AES_256_GCM_SHA384`) and TLS 1.2 (`ECDHE-ECDSA-AES256-GCM-SHA384`) accepted; TLS 1.1 and 1.0 refused |
| Headers on `/`, `/cases`, `/api/auth/me` (401), `/api/health/live` | CSP, HSTS, nosniff, Referrer-Policy, Permissions-Policy, COOP all present; API answer `Cache-Control: no-store`; no CORS header; `/api/health` 404; TRACE 405; no `/api/docs` |
| Request with both Content-Length and Transfer-Encoding | 400 from nginx |
| CSP report-only first, then enforced, headless Chrome over HTTPS with `--ignore-certificate-errors` | Sign-in page, sign-in to dashboard, cases, a case, a document (page image shown), a verification result (2 page images), upload, verify form: 0 violations in both modes. A deliberate canary (fetch and image from another site) was logged in report-only mode and blocked when enforced, so the detector works |
| Sign-in over HTTPS | 200, cookie `__Host-pramaan_session`, `/auth/me` 200 |
| Rate limit | 16 wrong sign-ins from one address: 9 times 401, then 429 (burst 8 plus the first); 429 body `{"error":"rate_limited",...}` with the security headers |
| Real client address | Custody events of the IO hold `172.20.0.1`, the Docker gateway. nginx is `172.20.0.3`. On Docker Desktop for Windows the gateway is what Docker shows nginx for a connection from the laptop, so this is the nearest real address available here |
| Clean upload `dataset_v3/base_docs/FIR-0038.pdf` | 201, SHA-256 matches, seal 200 |
| EICAR (68 bytes, built in memory, placed as the page content stream of a valid PDF) as an upload | 422 `virus_found`; signature `Eicar-Signature` |
| Same bytes as a verify copy | 422 `virus_found` |
| Custody (Auditor) | Two `upload.quarantined` events (`source` upload and verify) with signature, SHA-256, size, bucket `pramaan-quarantine`, key; no content |
| Quarantine bucket, read with the app key | 2 objects, both start with the encryption header `PRMENC1`, EICAR text not found in the stored bytes, Object Lock COMPLIANCE |
| Truncated PDF, random bytes after `%PDF-` | 422 `malformed` each, no trace |
| PDF of 398 KB that expands to 400 MB | 422 `decompressed_too_large` in 0.16 s; a 20,000-point page: 422 `image_too_large`; `/health/live` 200 and the worker stayed healthy |
| Session list; end another session | list shows 2; ending with a wrong password 401; with the password 200; the ended session got 401 |
| Logout | `Clear-Site-Data: "cache", "storage"` |
| Containers | API and worker run as user 10001; writing to `/srv/app` fails (read-only file system) |
| ClamAV | `StreamMaxLength 128M`, `MaxFileSize 128M`, `MaxScanSize 256M` read from `clamd.conf` |

Exit criteria: ASVS Level 2 items for this scope marked Done or justified: met (43 items, below). EICAR quarantined: met (real stack, test). Security scanners in CI clean or documented: met (Bandit, Semgrep, pip-audit, npm audit, gitleaks all pass).

Earlier-phase changes: the integration tests use `https://127.0.0.1:8443` and accept the local certificate; `tests/app/conftest.py` gives apps a clean scanner stand-in (a real scan attempt waited about 4 seconds per upload for a refused connection) and sets `PRAMAAN_CLAMAV_REQUIRED=false`; page previews changed from `private, max-age=300` to `no-store`; `docker/compose.phone.yml` no longer publishes plain HTTP or turns the Secure cookie off; the two new session routes are in the access matrix (58 routes).

Test results (2026-11-27): 1,714 backend tests collected (39 more than after Phase 21: 1,675); `pytest`: 1,693 passed, 21 skipped (the skips are the Docker-only integration tests). CI run 1: 8 of 9 steps passed (frontend tests 90 of 90, frontend build, Bandit, Semgrep, pip-audit, npm audit, gitleaks, ASVS check) and pytest failed on 2 tests that still expected the old `private, max-age=300` header on page previews; they were updated to `no-store` (D175) and the `pytest` and ASVS steps were run again: both passed (the other 7 steps were not run a second time because nothing they check changed). npm audit prints 6 moderate findings in dev-only packages (`@typescript-eslint`); the step is set to fail on high, so it passes, and these are not fixed here.

ASVS: of the 43 items planned for Phase 22, 37 are Done (V1.3.3, V2.4.1, V3.4.1 to V3.4.6, V3.5.1, V3.5.2, V4.1.1 to V4.1.3, V4.2.1, V5.2.3, V5.4.3, V6.2.4, V7.5.2, V12.1.1, V12.1.2, V12.2.1, V13.2.1, V13.2.4, V13.2.5, V13.4.2 to V13.4.5, V14.2.2, V14.3.1, V14.3.2, V15.2.2, V15.3.4, V15.3.7, V16.2.5, V16.3.3, V16.3.4), 2 are Not applicable with a reason (V5.4.1, V5.4.2: no route serves a user-named file) and 4 are an Accepted gap (V12.3.1 to V12.3.4: hops inside Docker are plain HTTP, D169). None moved. Checklist total: Done 151, Planned 24, Not applicable 71, Accepted gap 7. Threat rows T08, T25, T55 (mitigated), T26, T32, T22, T54 (partly) in THREAT_MODEL.md section 7.

Known issues and limits:
- Hops inside the Docker network are plain HTTP (D169); OpenBao TLS was not built.
- The certificate is self-signed: the browser warns until it is trusted. The HTTP to HTTPS redirect names port 8443; change it in `frontend/nginx.conf` if HTTPS is published on another host port.
- Custody events and rate limits see the Docker gateway address on Docker Desktop for Windows, not the laptop's own address.
- The public verify page does not exist yet (Phase 23); it needs its own rate limit there. Rate-limited requests are in the nginx access log, not in the custody log.
- PDF streams with filters other than Flate are not counted in the 200 MB limit (the page and pixel limits still apply). ClamAV found the EICAR text only inside a PDF stream, not as a trailing comment: a scan is a second line, not a guarantee.
- The session list has no screen (API only). No query timeout on custody searches yet. No test with a script tag inside OCR text (T54 is partly met).
- Quarantined files are locked for 30 days (COMPLIANCE) and cannot be removed earlier. My first real-stack try put the EICAR text after the end marker of a PDF; ClamAV did not flag that, so it was stored as normal evidence (a document titled "eicar", encrypted at rest). Two documents titled "FIR-0038 clean upload" and the test cases are also in the demo database. None can be deleted, by design (Object Lock).

### M4 review fixes (2026-11-27, done)

Branch `m4-fixes` (from `phase-22`; local, not pushed). An independent review of Phases 19 to 22 found 8 problems. Decisions D179 to D186. Every new test was also run against the unfixed `phase-22` code and failed there (the files were copied into a worktree of `phase-22`; where a test needs a new name, a stub of that name was added so the test could run and fail on behaviour, not on an import error). The reviewer's probe scripts, run on the unfixed code, showed the problems: the checker said OK after the tail of the log was cut and a row edited (`REWRITTEN` stayed in a signed leaf), and one future-dated row left none of the 51 later rows sequenced.

| # | Finding | Fix | Tests (fail before, pass after) | Real stack |
|---|---|---|---|---|
| 1 High | Log cut short in the database, edited rows signed again by the sequencer, checker says OK | Checkpoint (size, root, last event id, signature) in OpenBao KV `ledger_checkpoint` (worker policy only) and one line per head in `data/sth_exports/heads.jsonl`; the sequencer, late sequencing and the worker's checker compare the database with it and stop with `log_truncated` or `log_rewritten` (D179, `app/ledger/checkpoint.py`) | `tests/app/test_ledger_m4.py`: `test_truncating_the_log_and_editing_rows_halts_the_sequencer_and_raises_an_alert` and 9 more | Checkpoint written after each head: OpenBao KV size 386 and root equal the database head and the last line of `heads.jsonl`; API token read and write of the path: 403 |
| 2 Medium | One future-dated custody row stops the sequencer for good | Settle by id: a run takes events up to the highest id the previous run saw, kept in `ledger_state` (migration 0015); `future_timestamp`, `sequencer_stalled`, `signing_failed` alerts; "seconds" corrected to 10 to 20 seconds (D180) | `test_a_future_dated_row_is_sequenced_like_any_other_and_raises_an_alert`, `test_the_previous_maximum_is_kept_in_the_database_so_a_restart_is_safe`, `test_the_checker_alerts_when_events_stay_unsequenced`, `test_the_checker_alerts_when_signing_keeps_failing` | Migration 0015 applied; `ledger_state` row advances each run (`prev_max_id` 370, then 386); sequencer and checker ran: 386 leaves, 48 heads, no problems |
| 3 Medium | PDF guard skipped streams whose first byte was not 0x78 | Every stream is measured: any valid zlib header, raw deflate, ASCIIHex, ASCII85, RunLength, chains; unfiltered streams counted; unmeasurable filters refused as `unsupported_pdf_feature`; image filters let through; `stream` inside `endstream` no longer matches; `config.py` comment corrected (D181) | `tests/app/test_pdf_guard_m4.py` (21 tests) | `FIR-0038.pdf` upload 201, seal check OK |
| 4 Medium | `/api//auth/login` and `/api/auth/log%69n` bypassed the nginx limit | Maps key on `$api_path` (`set $api_path $uri;` before the location rewrite); `%2f`, `%5c`, `%00` in an `/api/` path refused with 400 (D182) | `tests/infra/test_compose.py`: `test_every_spelling_of_the_sign_in_path_lands_in_the_sign_in_limit` and 4 more | Real stack, 14 wrong sign-ins from one address per spelling, bucket full each time: `/api/auth/login` first 429 at try 10; `/api//auth/login` first 429 at try 10; `/api/auth/log%69n` first 429 at try 10; `/api/auth%2Flogin` 400 on all 14 (refused). (My first run of the plain path started with 2 tokens already used by my own sign-in, so it showed 429 at try 8; run again with a full bucket it is 10.) |
| 5 Medium-low | `verify_ledger.py` could not pin to a kept head | `--kept`, `--kept-size`, `--pubkey`; `--use-embedded-key` explicit; `--keys` warns (D183) | `test_a_resigned_rewritten_log_passes_the_servers_own_consistency_answer_but_fails_the_kept_head` and 2 more | not needed |
| 6 Low | Old tokens checked with the current TSA certificate | Certificate chosen by stored hash from current or `known/`; `setup_env` keeps old public certificates named by hash; "TSA certificate not available" instead of failed (D184) | `tests/app/test_seal_m4.py`: 6 tests (5 for this finding) | Existing stamped seal: signature OK, time-stamp check OK, certificate available |
| 7 Low | Archive and new version could race | `SELECT ... FOR UPDATE` on the document in new version, hold, release and archive, then re-check (D185) | `tests/app/test_custody_m4.py`: 5 tests | n/a (SQLite tests check the order of lock and check, and the PostgreSQL statement) |
| 8 Low | Seal live check ignored bucket and storage version | Both compared (D186) | `test_the_live_check_notices_a_changed_bucket_or_storage_version` | seal check OK on unchanged data |

PDF filters in the dataset (all 13,350 PDFs scanned: `dataset_v3/base_docs` 230, `dataset_v3/captures/scan_sim` 6,560, `dataset_v3/tampered` 6,560): 40,132 streams, none without a `/Filter`. Chains: `[/ASCII85Decode /FlateDecode]` 26,704; `[/ASCII85Decode /DCTDecode]` 13,428. No other filter. All are in the allowed list, so no dataset PDF is refused for an unmeasurable filter; the full intake check (`inspect`, 405 sampled files) refused none. The old guard measured none of these streams (they start with ASCII85 text, not 0x78); the new guard measures all of them.

Real stack (images rebuilt with plain `docker build`, `docker compose up -d --wait`, no volumes touched; the truncation and future-dated-row attacks were NOT run on the stack, only in tests):

- `openbao-init` rewrote the policies; the worker wrote the checkpoint (POST 200 to `pramaan-kv/data/ledger_checkpoint`); API token: 403 for read and write.
- Sequencer, late sequencing and checker with the checkpoint: `ok = True`, 386 leaves, 48 heads, no problems; database head 386, OpenBao checkpoint 386, `heads.jsonl` last line 386, same root.
- Upload of `dataset_v3/base_docs/FIR-0038.pdf`: 201; seal `signature_check.ok` true; time-stamp pending at that moment (the worker stamps it on its own).
- An older stamped seal: signature OK, time-stamp check OK, `certificate_available` true.

Known issues and limits after the fixes:
- The checkpoint is checked by the worker, not by the API's `POST /ledger/check` (the API has no access to it).
- An attacker who controls the database, OpenBao and the host folder together is not caught by the checkpoint; the Auditor's kept heads and `verify_ledger.py --kept` are the remaining check. A change within the first 10 to 20 seconds after an event is written, before it is sequenced, is not caught.
- JPX, CCITT and JBIG2 image filters are let through the decompression guard because of the pixel limits, but the pixel limit counts page size, not each embedded image.
- The row lock cannot be exercised on SQLite; it is checked by order of calls and the PostgreSQL statement, not by two real connections.
- `PRAMAAN_LEDGER_SETTLE_SECONDS` was removed (replaced by `PRAMAAN_LEDGER_STALL_MINUTES`). On the first run after the upgrade the sequencer only learns the highest id; events are taken from the second run.

Test results (2026-11-27): one full CI run from PowerShell, 9 of 9 steps passed: pytest 1,754 passed, 21 skipped (the Docker-only integration tests); ASVS checklist; frontend tests 90 of 90; frontend build; Bandit; Semgrep; pip-audit; npm audit; gitleaks. New tests in this change: 17 in `test_ledger_m4.py`, 21 in `test_pdf_guard_m4.py`, 6 in `test_seal_m4.py`, 5 in `test_custody_m4.py`, 12 in `tests/infra/test_compose.py`.

### Phase 23: QR-sealed copy (2026-11-27, done except the real phone, which is pending the owner)

Branch `phase-23` (from `m4-fixes`; local, not pushed). Design from the architect (D187 to D193). Built by the primary builder.

| Step | What was built | How to run or check |
|---|---|---|
| 1 Tables | Migration 0016: `qr_copies`, `qr_copy_requests`, `qr_copy_decisions`, `public_checks`, `public_check_results`, all insert-only for the app role (a status is the presence of a second row) | `tests/app/test_worker_and_migrations.py` |
| 2 QR and copies | `app/verify/qr.py` (payload, signature, stamp, OpenCV reader, paint-over), `app/verify/copies.py` and `copies_api.py` (request, decline, issue, list, download), `app/seal/live.py` (live check of the stored original before any copy), `app/verify/scratch.py` | `tests/app/test_qr_copy.py` |
| 3 Public check | `app/verify/public.py` and `public_api.py` (`POST /public/checks`, `GET /public/checks/{token}`), the worker task `pramaan.public_check` (`public_task.py`), nginx zones `pramaan_public` and `pramaan_public_poll` | `tests/app/test_qr_copy.py`, `tests/app/test_qr_copy_real.py` |
| 4 Web app | Public page `/check` (phone first, camera input, several pages, one fixed message), "QR-sealed copies" panel on the document page (issue, ask, decline, download, public checks with a link to the full change list) | `frontend/src/pages/public/PublicCheckPage.test.tsx` (8 tests), `frontend/src/pages/live/QrCopiesPanel.test.tsx` (4 tests) |
| 5 Docs and stack | Access matrix (9 new rows), threat model rows T29 to T34 and T48, decisions D187 to D193, testing guide 11g, README, licences (pyzbar and ZBar not used), `tools/demo_qr_copy.py` | `python tools/demo_qr_copy.py` |

New library: none (segno, pypdfium2, Pillow and OpenCV were already pinned). pyzbar and ZBar are no longer planned (D187). Policy change: the worker may read the public keys of `pramaan-seal` (D188).

QR size: the payload is 182 characters of upper-case letters and digits, QR version 8 (49 x 49 modules), error correction M, printed 32 mm wide (0.65 mm a module). The BUILD_PLAN fallback was not needed.

Real stack (images rebuilt with plain `docker build`, `docker compose up -d --wait`, no volumes touched; Docker Desktop was started for this; `PRAMAAN_HTTP_PORT=8081` was set for the compose commands because another program on this laptop, Steam's web helper, holds 127.0.0.1:8080; the app is on 8443 as always). `python tools/demo_qr_copy.py` makes a new demo case as the demo IO (a dataset FIR, 2 pages), adds the demo Supervisor and Court Clerk, and then:

| Step | Result |
|---|---|
| Seal of the M4 upload FIR-0038.pdf | signature OK (key version 2), time-stamped 2026-11-26T19:16:13Z by the local test TSA, token check OK, TSA certificate available |
| Supervisor issues a QR-sealed copy | 201 `QC-9N9S-NWUH`; PDF 41,594 bytes, 2 pages; QR text 182 characters, QR version 8 |
| First run on the stack | answered 500: the code updated a row of an insert-only table (`permission denied for table qr_copies`). SQLite does not enforce that, so the tests did not see it. Fixed (the event ID is written first and the copy row once) and a test now fails any change to a row of these tables. The failed issue left one stored PDF with no row, recorded as `storage.orphaned` (D83) |
| The issued PDF itself sent to the public page | `match`: "This copy matches the sealed record." |
| Pen edit of the FIR number on page 1 (white-out and a new number), phone-like capture of both pages (perspective, light, blur, noise, JPEG), sent to the public page | `critical_change`: "A critical field was changed." and no field name |
| Court Clerk, full change list of that check | `[('fir_number', 'field_changed')]`: the edited field |
| Forged QR (right shape, signed by another key) | `qr_invalid`: "This QR code is not valid." |
| Replayed QR (the real QR on another document's page) | `critical_change`: "A critical field was changed." |
| A blank page | `no_qr`: "No QR code was found on this page." |
| Phone-like photos of the untouched copy | `unreadable`: "We could not check this copy. Please take a clearer photo of the whole page." The Legal Hash could not verify two narrative entities (a number and an amount) in the photographed text, so the verdict was Inconclusive. This is the Phase 15 behaviour on a phone-like capture of this document, not a QR problem; the same kind of capture of another FIR matched in the tests |
| Rate limit | 12 quick posts: 5 answered 422 (a text file), 7 answered 429; 90 quick polls: 21 answered 404, 69 answered 429 |
| Auditor, `public.verified` events | 11, all with `client_ip` null, actor `public` (role `PUBLIC`), a 16-character keyed address hash, the outcome, the copy ID and the verification ID; refused uploads carry `not_accepted` and a short code |
| Photos left in short-lived storage | 0 keys in Valkey after the checks |
| Worker time | the first check after a start took 210 s (the models load once), the next ones 19 s to 60 s |

Exit criteria: **print, pen edit, phone photo: public page says "A critical field was changed."; a clerk sees the correct field**: met with a simulated print and phone photo ([C, alt]; a real printout is the [T] item below). **Forged and replayed QR handled**: met (rows above, and tests). **Works end to end on a real phone**: pending owner (steps are in `docs/TESTING_GUIDE.md` section 11g, item 10).

Tests added: `tests/app/test_qr_copy.py` 44 (forged QR, edited payload fields, unknown key version, a seal signature used as a QR signature, a QR of another kind, a QR of a copy never issued, a valid copy matches, a changed critical field gives the fixed message while staff see the field, a QR on other content, every closed outcome, a walk over every public route and outcome that fails on any field name, value, file name, case number, title, document ID or UUID in a body or header, virus and scanner-down answers, the file is kept only until the check ends, a staff re-run of a public check, custody events with a keyed address hash, app and nginx limits, roles for issue, request, decline and download, a stored original that fails its check gets no copy, an insert-only guard), `tests/app/test_qr_copy_real.py` 4 (real OCR and Legal Hash on a dataset FIR: the QR is read in a phone-like photo, the untouched copy matches, a pen edit gives the critical-change message and the Clerk sees `fir_number`, the QR printed on a tampered dataset FIR gives it too and the Clerk sees `date_of_report`; about 4 minutes; needs `python app/legalhash/ocr_models.py fetch .tools/ocr-models` once and is skipped without the models), 9 more access matrix routes, the migration test, the worker policy test, the nginx zone test, 12 front end tests.

Known issues and limits:
- **Real phone not tested** (pending owner). Real-photo reading of the QR is tested only on simulated captures.
- A phone-like photo can come back "take a clearer photo" when the Legal Hash cannot verify some text (see the table). One photo of each page is needed; a page whose QR cannot be read is not painted over and shows a "new stamp".
- **A staff verify of the QR-sealed PDF itself shows the QR block as a new stamp** (Tampered, Major). The paint-over (D191) is done only for the public check. Staff should check a QR-sealed copy on the public page, or check a clean copy; making the staff path do the same is a small change that was not made in this phase.
- Content under the painted-over block (the 32 mm QR and about 62 pt of text beside it, bottom right) cannot be checked; 73 of 13,582 dataset pages (0.5 %) have some content next to it (D191).
- The check is slow on a laptop: 20 to 60 s once the models are loaded, and 3 to 4 minutes for the first check after the worker starts.
- Files of a public check wait in Valkey (password, internal network) for up to 15 minutes and are not encrypted there (D189).
- The real OCR and models test needs files that are not in git; it is skipped on a machine without them.

Test results (2026-11-27): one full CI run from PowerShell, 9 of 9 steps passed: pytest 1,851 passed, 21 skipped (the Docker-only integration tests), 12 min 29 s; ASVS checklist; frontend tests 102 of 102; frontend build; Bandit; Semgrep; pip-audit; npm audit; gitleaks. A first CI run was stopped early after it showed 2 failures that were fixed before the run above: the worker policy test (it said the worker must not mention the seal key at all; it now says it may read the public keys but never sign or rotate), the licence status test, the nginx zone test, and two front end tests that found two reason fields on the document page (the copies panel label was changed). Intermediate checks: `test_qr_copy.py` 44 passed in 69 s, `test_qr_copy_real.py` 4 passed in 221 s, frontend 102 of 102.

### Phase 24: Tamper window (2026-11-27, done)

Branch `phase-24` (from `phase-23`; local, not pushed). Design from the architect (D194 to D197). Built by the primary builder.

| Step | What was built | How to run or check |
|---|---|---|
| 1 Checkpoints | Migration 0017 `integrity_checkpoints` (insert-only for the app role), `app/investigate/models.py` and `checkpoints.py`; a checkpoint is written with the custody event of every staff verify (the worker now also writes `verify.completed`), public check, QR-sealed copy issue (also a refused one) and download | `tests/app/test_tamper_window.py` |
| 2 Periodic re-check | `app/investigate/recheck.py`, the worker task `pramaan.integrity_recheck` (Celery beat, hourly, bounded batch), settings `PRAMAAN_INTEGRITY_RECHECK_*`, on in the stack | `docker compose exec worker python -c "from app.worker import celery_app; celery_app.send_task('pramaan.integrity_recheck')"` |
| 3 Window finder | `app/investigate/tamper_window.py` (the rule is D195), `api.py`: `GET /documents/{id}/tamper-window[?copy_id=]` and `.../proofs/{event_id}` (inclusion proof in the shape of the Auditor's proof route, with the server's own check) | `tests/app/test_tamper_window.py`, `tests/app/test_access_matrix.py` |
| 4 Web app | "Tamper window" panel on the document page: window start and end, the checks at each end, people, events with their log status and a "Check log proof" button, a chooser for one copy | `frontend/src/pages/live/TamperWindowPanel.test.tsx` (5 tests) |
| 5 Docs and stack | Access matrix (2 new routes), decisions D194 to D197, testing guide 11h, README, `PHASES.md` brought in line with `BUILD_PLAN.md`, `tools/demo_tamper_window.py` | `python tools/demo_tamper_window.py` |

New library: none. New settings: `PRAMAAN_INTEGRITY_RECHECK_ENABLED` (false; true in the stack), `..._BATCH` (25), `..._HOURS` (24). New custody event types: `verify.completed`, `integrity.rechecked`, `tamper_window.viewed`.

Real stack (images rebuilt with plain `docker build`, `docker compose up -d --wait`, no volumes touched; `PRAMAAN_HTTP_PORT=8081` for compose because Steam's web helper holds 127.0.0.1:8080). `python tools/demo_tamper_window.py` made a new demo case and worked only through the API as the demo users (no row edited by hand):

| Step | Result |
|---|---|
| IO uploads a dataset FIR (FIR-0012.pdf) and waits for the reading; Supervisor issues copies A `QC-ZYBG-4WQN` and B `QC-34HQ-W5FY`; Clerk downloads A | each issue and download is a checkpoint (`copy_issue`, `download`: equivalent) |
| IO checks a clean rendering of the original | Equivalent (a `staff_verify` checkpoint, with a `verify.completed` event by the worker) |
| Public check of copy A as issued | `match` (a `public_verify` checkpoint, equivalent) |
| Clerk opens the document; IO reads the custody timeline | two events |
| Public check of copy B after a pen edit of `fir_number` | `critical_change` (a `public_verify` checkpoint, tampered) |
| Window of the document (read by the Clerk) | from the public check of copy A (the last good check) to the public check of copy B (the first bad one), 17.6 seconds wide; people: Court Clerk 1 event, IO 1 event; public: 1; members of the case by then: Clerk, IO, Supervisor; 3 events, each with a log index and tree size |
| Window of copy A | none: no check of copy A found a change |
| Window of copy B | from its last good check (a download) to the same bad check: Clerk 2 events, IO 8 events (the script polling the result), public 2, worker 1; 13 events |
| Log proof of each of the 3 events in the document window, through the new proof route | 3 of 3 checked out (leaf hash, path to the root, signed tree head); events not yet sequenced showed "not yet in the log" for a few seconds and then a proof |
| Periodic re-check run by hand | `14 checked: 13 equivalent, 0 tampered, 1 inconclusive`; the one inconclusive version has no seal (it was stored before sealing existed), reason "the version has no seal"; 14 `integrity.rechecked` events by `worker` (role `SYSTEM`) |
| `/check` in headless Chrome over HTTPS with the enforced CSP | page text rendered ("Check a paper copy", the camera and file buttons) without signing in |

Exit criteria: **demo scenario shows the correct window and users**: met on the real stack (table) and in the scripted test with exact times (3 people, 2 copies, 9 checkpoints: the window of the document is 25 to 40 minutes, copy B 11 to 40, copy A 20 to 45; users and events asserted exactly). **Every event in the window has a verifiable log proof**: met (test: every event in the window gets `proof_available` and its proof checks out after the sequencer runs; stack: 3 of 3).

Tests added: `tests/app/test_tamper_window.py` 31 (every kind of check records a checkpoint and points at its custody event; Identical and declared-redacted copies; a refused issue; the exact window and people of the document and of each copy; no good check before the first bad one starts the window at the seal; only bad checks end at the first; no bad check gives no window; the bounds rule on 8 sequences, including inconclusive never bounding and a later good check not closing a window; events outside the window excluded; `not_yet_in_the_log` before the sequencer and `proof_available` after, with the proof route checking every one; a proof only for an event of this document or case; who may read; reading is a custody event; the re-check, its bound, its minimum age and a storage outage being inconclusive; the beat schedule and settings), 2 more access matrix routes, the migration test, 5 front end tests.

Known issues and limits:
- A window is only as narrow as the checks around it. A document that is never opened still gets a check once a day from the re-check; before that its window reaches back to its sealing.
- Checks of a copy name the copy only for public checks, issues and downloads. A staff verify names no copy, so it bounds the document window only.
- The re-check reads each stored original once a day (hash and seal); it does not re-read QR-sealed copy PDFs. It never reports a storage or key service outage as tampering.
- `export` is a checkpoint kind that nothing writes yet; no route exports evidence (the Phase 26 reports will).
- The window lists up to 500 events and 200 checks; it says so when events are cut. Log status of each event needs the list of signed tree heads, which grows with the log (every 10 s of activity); fine for a demo, to be indexed for a large log.
- The Phase 23 limit about staff verifying the QR-sealed PDF itself (a "new stamp") also means such a staff check can produce a false `tampered` checkpoint. Use the public page for QR-sealed copies until the staff path paints over the QR block too.
- Times are the server's clock; the window is as trustworthy as the log and the clock. The default TSA is a local test TSA (Phase 19).

Test results for Phase 24 (2026-11-27): one full CI run from PowerShell: 8 of 9 steps passed (frontend tests 107 of 107, frontend build, Bandit, Semgrep, pip-audit, npm audit, gitleaks, ASVS check) and pytest had 1,893 passed, 21 skipped, 1 failed. The failure was a flaky assertion in `tests/app/test_qr_copy.py` (it looked for "77" in a body that holds a random request ID); the assertion was changed to look for the file name and the test passed 3 of 3 times afterwards. The full CI was not run again, by the owner's request to save time; the other 1,893 tests passed in that run.

### Phase 26: Reports and UI polish (2026-12-01, done except the real phone, which is pending the owner)

Branch `phase-26` (from `phase-24`; local, not pushed). Design from the architect (D198 to D204); extra decisions D205 to D210. Built by the primary builder.

| Step | What was built | How to run or check |
|---|---|---|
| 1 Branch | `phase-26` from `phase-24`; the untracked `data/cca.docx`, `docs/cca.zip`, `docs/cca/`, `start.cmd`, `start.ps1` were never added | `git log --oneline` |
| 2 Backend | Migration 0018 `reports` (insert-only for the app role); `app/reports/` (`sign.py` manifest and domain-separated Ed25519 signature, `render.py` ReportLab forensic report and Section 63 draft, `service.py`, `api.py`, `error_rates.json`); live check before a report, custody events `report.generated`, `report.downloaded`, `report.refused`, checkpoint kind `export`; hourly limit `PRAMAAN_REPORTS_PER_HOUR`; `tools/verify_report.py`; 10 new routes in the access matrix, plus `GET /admin/health`; `log_index` on the custody search | `tests/app/test_reports.py` (52 tests), `tests/app/test_access_matrix.py` |
| 3 Frontend | Live dashboards for the 5 roles, Approvals, Accounts, Audit log (with an in-browser inclusion proof check, `src/lib/merkle.ts`), Settings (sessions, backup codes), Reports, Investigation tools, report buttons on the document and result pages, `LiveRoleGuard` and the real backend role in the session; `DemoNotice` removed | `frontend/src/pages/live/phase26.screens.test.tsx` (35 tests), `phase26.roles.test.tsx` (5 tests, one per role) |
| 4 Docs | D198 to D210, access matrix, threat model T56, ASVS V1.3.7 Done, testing guide 11i, README, walkthrough, completion checklist | `python tools/access_matrix.py --check`, `python tools/asvs_checklist.py --check` |
| 5 Real stack | `tools/demo_reports.py` and `tools/ui_check.py` (+ `ui_check.mjs`); screenshots and the saved reports in `analysis/phase26/` | `python tools/demo_reports.py`, `python tools/ui_check.py` |

New library: ReportLab 5.0.1 moved into `requirements.txt` (with `charset-normalizer` 3.5.2). New setting: `PRAMAAN_REPORTS_PER_HOUR` (30). New custody event types: `report.generated`, `report.downloaded`, `report.refused`. Docker Desktop was started for this phase; the stack was brought up with plain `docker build` images and `docker compose up -d --wait`. No volume or secret was touched.

Real stack (migration 0018 applied; `python tools/demo_reports.py` made a new demo case and worked only through the API as the demo users):

| Step | Result |
|---|---|
| IO uploads FIR-0012 (2 pages) and waits for the reading; an edited copy and a re-drawn copy are sent as page images | edited copy: Tampered (Major); re-drawn copy: Equivalent |
| Forensic report of each check (IO and Court Clerk) and Section 63 draft (IO) | `RP-LW7V-98XP` 15,954 bytes (6 pages), `RP-A6C3-CXTM` 15,544 bytes, `RP-D5XG-UYV9` 7,414 bytes (3 pages); asking again for the first answered 200 with the same ID |
| `GET /reports/{id}/verify` for each | 3 of 3 `ok` (PDF hash and signature) |
| `tools/verify_report.py` for each, with the PDF, the JSON of `GET /reports/{id}` and `GET /seal/public-keys` | 3 of 3 exit 0 ("signature OK ... OK") |
| One byte of `RP-LW7V-98XP.pdf` changed | exit 1: "FAILED: the PDF does not match the SHA-256 in the manifest" |
| Auditor and Admin ask for a forensic report and for a Section 63 draft; the Court Clerk asks for the draft and reads it | 6 of 6 refused with 403; the Auditor reads 7 `access.denied` events about them in the custody log |
| Custody events of the reports | `report.generated`, `report.downloaded` |
| `python tools/ui_check.py` logic: every page each role can reach, in headless Chrome over HTTPS with the enforced CSP, at 1280 px and at 390 px (emulated phone) | 62 views, 0 with sideways scroll, 0 CSP violations, 0 script errors, 0 "demo data" notices (`analysis/phase26/ui_check.json`); 18 screenshots in `analysis/phase26/` |

Exit criteria: **report and Section 63 draft generate and verify**: met (route, offline tool, failing byte test, on the stack and in `tests/app/test_reports.py`). **Every role completes its main task in the UI**: met in the 5 role tests (IO uploads, checks a copy and makes the report; Supervisor issues a requested QR-sealed copy and approves; Clerk checks a copy and downloads the report; Auditor reads the log and checks a proof; Admin unlocks a user and asks for a role change) and by opening every screen on the stack. **The demo looks clean on laptop and phone**: met for a 1280 px window and an emulated 390 px phone; a real phone is the owner's.

Test results for Phase 26: __CI__

Known issues and limits:
- The forensic report is built from the stored verdict record. A "narrative wording" or stamp change shows its boxes only (the record holds no text for them, by design), as on the screen.
- The error rates in each report are the validation-sample numbers from `docs/RESULTS.md` section 5 with the sentence that they are not final test results. Phase 27 replaces them.
- The PDF font cannot draw Indian scripts: such characters print as `[U+XXXX]` (D209).
- The Section 63 draft uses only the confirmed headings. `TODO: verify` the full Schedule text before any use beyond a demo (D203).
- The signing key of reports is the seal key `pramaan-seal`. The default TSA is still the local test TSA, and the report says so.
- The inclusion proof on the Audit screen is checked in the browser for the Merkle path only. The tree head signature is checked with `tools/verify_ledger.py` (D210).
- The headless run uses a stored session and a placeholder user for the first paint, so the Clerk, Auditor and Admin dashboards first drew the IO dashboard for a moment and got a few 403 answers (recorded as `access.denied`). A real sign-in sets the user before the first paint. The 403 lists are in `analysis/phase26/ui_check.json` (`api_errors`).
- The dashboards read at most the newest 8 to 50 rows. There is no paging on the dashboard lists.
- Backdating checks were added later in Phase 25 (see its entry).
- `tools/ui_check.py` needs Chrome or Edge and Node 22 or newer.

### Phase 25: Backdating checks (2026-12-03, done; full CI and the real stack were not run)

By the owner's choice for this phase the full CI and the real stack (Docker) were not run. Only the tests named below were run. Nothing was tried against a live stack, so the panel, the route on the real database and the report section are covered by unit tests and the access matrix tests only.

Built: `app/investigate/backdating.py` (rules L1, L2, T1, T2, T3, T4, S1), `app/investigate/law_dates.json` (BNS, BNSS, BSA start dates with sources, from the Gazette notifications read from archived copies; `TODO: verify` against a live download and for any later start of BNS 106(2)), route `GET /documents/{id}/backdating` (read roles, custody event `backdating.viewed`, access matrix row), `PRAMAAN_BACKDATING_MAX_DAYS`, the Date checks panel on the document page, the Investigation tools text, and a Date checks section in the forensic report. Computed on read, no migration. Decisions D211 to D217.

How to run: open a document as an IO, Supervisor or Clerk; `docs/TESTING_GUIDE.md` section 11j.

Tests run: `tests/app/test_backdating.py` (13 passed), `tests/app/test_access_matrix.py` (every role and the other-case check for the new route passed; 447 passed with the backdating file), `tests/app/test_reports.py` (65 passed with the backdating file), front end `BackdatingPanel.test.tsx`, `TamperWindowPanel.test.tsx` and the live page tests (`phase26.screens`, `phase26.roles`, `live`, `verify`) all passed. `tests/docs` (359 passed).

False flag rate: 0 of 230 clean base documents (`analysis/backdating/false_flags.py`, `docs/RESULTS.md` section 6). It does not show much for L1 and L2 (all dates after July 2024, only BNS cited). T2 could not be measured (no statement matches a base FIR). T3 used the charge sheet's own printed date of report. S1 was not measured. The rate of real backdated documents caught was not measured.

Known issues and limits:
- Only the 3 templates' fields are read. A date field the reader did not find is "could not check", not a flag.
- If a case holds more than one FIR, T2 and T3 compare with the earliest FIR date.
- L2 does not cover the Indian Evidence Act (not parsed by `normalize.py`).
- The law start dates are from archived copies, not a live download (`TODO: verify`).

### Phase 27: Evaluation and security testing (2026-12-04, done; real captures cut, false alarms worse on test)

**Freeze.** Frozen commit `e05bb28ac619424d5518c9253060cbfbbbced2be` on branch `phase-27` (D219). Models and thresholds are the ones in the signed `app/legalhash/model_registry.json` (min_conf 0.7, t_n 0.05078125, a visual change on a photo is Tampered, tagger on); the script checks the signature and every model file hash first. Nothing was tuned on test. The test sample was run once; no rerun was needed.

**Freeze CI run** (Phases 25 and 26 had skipped one; run once on 2026-12-03 and 04 from `C:\ANSH\...`): Python tests 2039 passed, 21 skipped; ASVS check, frontend build, Semgrep, pip-audit, npm audit and gitleaks passed. Bandit failed only on my new Phase 27 scripts (SQL text in `tools/attack_demo.py`, a container path in `tools/phase27_eval.py`); fixed with reasoned notes and re-run alone: pass. Frontend tests: 5 timeouts (5 s) in 4 files while three OCR jobs, a long evaluation and two CI runs shared the CPU (I had started one CI run twice by mistake); the 4 files re-run alone: 18 of 18 passed. No test was changed for this. Not re-run as a whole (owner's instruction).

**Real capture set: cut** (D218). 0 of 400 real captures exist. Every scan and photo number says "simulated". The owner may add a small real set later; `LIMITATIONS.md` comes in Phase 28.

**Test results** (`docs/RESULTS.md` section 7; one command: `python tools/phase27_eval.py run`, then `tables`). The test sample is 6 test bases, 168 versions, 504 copies, 1002 pages (OCR 504 pages in the worker image, 3 containers; redaction check of 1050 pages in 3 containers; visual measures, one worker).

| Measure (F+N+V) | Val | Test |
|---|---|---|
| Tampered caught | 0.846 (274 of 324) | 0.873 (288 of 330) |
| Major / Minor caught | 0.864 / 0.767 | 0.894 / 0.750 |
| False alarm on Equivalent | 0.109 (17 of 156) | 0.301 (47 of 156) |
| Inconclusive on Equivalent | 0.372 | 0.237 |
| False alarm, digital / scan / photo | 0.062 / 0.111 / 0.148 | 0.146 / 0.315 / 0.426 |
| Field localisation | 0.915 | 0.894 |

Latency (test, one worker, this laptop's CPU, candidate side): median 4.0 s per page, 95th percentile 5.5 s; with the stored OCR time 10.6 s and 23 s. Ablation on test (caught / false alarm): F 0.682 / 0.147, N 0.312 / 0.154, V 0.061 / 0.038, F+N 0.842 / 0.282, F+V 0.724 / 0.186, F+N+V 0.873 / 0.301. Baselines on test at the val balanced thresholds (caught / false alarm): SHA-256 1.000 / 1.000, ssdeep 0 / 0, TLSH 0.458 / 0.359, pHash 0.188 / 0.154, OCR diff 0.461 / 0.449, MuRIL cosine 0.994 / 0.949. Where test is worse than val: false alarms, in scan and photo copies, font and spacing changes, and in both F and N; the cause per document was not analysed (D223). The report's error rates file now holds the test numbers (D224).

**Adversarial tests** (`docs/RESULTS.md` section 8): homoglyph in a critical field 30 cases, 12 caught (names, places), 18 flagged Inconclusive (numbers, dates), 0 missed. Zero-width character 30 cases: all Equivalent with the flag `zero_width_removed`. One dark pixel 6 cases: 6 not reported (changes no character). Digit edit on the page image 10 cases: 5 caught, 5 Inconclusive, 0 missed. Simulated screen photo of an unchanged page 6 cases: 3 Equivalent, 3 false alarms (all on one FIR); with a digit edit 6 cases: 4 caught, 2 Inconclusive. QR replay 8 of 8 caught on the public page.

**Attack demo** (`tools/attack_demo.py`, `docs/ATTACK_DEMO.md`, `analysis/attack_demo/run_output.txt`): A direct database edit of a custody row: the checker reported `row_edited`. B stored file: Object Lock refused the delete (AccessDenied) and a retention change; new bytes under the same key were allowed (a newer version; the locked one unchanged) and a changed pointer was refused by the live check (409 `original_check_failed`). C Admin opens evidence: 403 three times and three `access.denied` events. D model swap and a changed threshold: refused by the signed registry (temporary copy; `data/models` untouched). E forged QR: "This QR code is not valid." All caught. Smoke check on the live stack: the Phase 25 date checks route answered 200 with one low S1 flag (the dataset FIR is dated 2024, sealed 2026), the served web app has the Date checks text (the panel was not opened in a browser), and a Phase 26 Section 63 draft was made and passed the server check. Docker Desktop and the stack were started by me for this phase (after Docker restarted the API and worker crash-looped until `docker compose up -d --wait` unsealed OpenBao again); images were rebuilt with plain `docker build` (worker, api, frontend).

**ZAP** (`docs/RESULTS.md` section 9, `analysis/zap/`): baseline scan of the web app and a passive API scan from the OpenAPI file, both without sign-in: 0 High, 0 Medium, 2 Low each (COEP and CORP headers missing; an unexpected content type on a 404). Nothing fixed (no High). No authenticated scan and no active scan. ASVS: 6 items completed (V1.2.1, V1.2.3, V1.2.5, V1.3.10, V14.2.3, V15.3.1), V3.5.4 moved to Accepted gap (public page on the same hostname), 6 left Planned for Phase 28; `docs/ASVS_CHECKLIST.md` regenerated. The doc test that lists allowed phases for Done items was extended.

**Tests run at the end:** `tests/ml/test_phase27_eval.py` (3 passed), `tests/app/test_reports.py` (52 passed), `tests/docs` (passed), the 4 frontend files above. New code tests: the test-set gate, the error rates file made from a result, the error rates file loader. The evaluation runs and the attack demo are their own evidence.

**How to run:** `python tools/phase27_eval.py run` (hours), `python tools/phase27_eval.py tables`, `python tools/attack_demo.py`, `python analysis/adversarial/text_attacks.py`, `python analysis/adversarial/image_attacks.py`.

**Not done / known issues:**
- `test_unseen` was not run (D220). No real captures. No authenticated or active ZAP scan.
- Baseline latency on test was not reported (shared CPU). The text of the Date checks panel was found in the served files but the panel was not opened in a browser.
- False alarms on honest copies are about 30 in 100 on new documents (simulated captures); the cause per document was not analysed and no re-tuning was done.
- A stray, unlocked "attacker" object version remains in the demo bucket under the key of the demo case (storage refused to delete it); alerts from the attack demo (`row_edited`) stay in the append-only alerts table. Both are demo data of the cases made by the script.
- `docs/ATTACK_DEMO.md` B: the hourly re-check was not run in the demo.
- The ZAP Low findings (COEP, CORP) are left for Phase 28.
- The latency covers a narrative model run on the original side as well, which the real system stores.
