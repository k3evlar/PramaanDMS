# 10. Testing and Results

Every number in this chapter comes from a recorded run in the repository (`docs/RESULTS.md`, `docs/OCR_BENCHMARK.md`, `docs/VERIFY_RESULTS.md`, `docs/ATTACK_DEMO.md`, `PROGRESS.md`). Rates are given as a share with the counts behind them, so they can be checked.

## 10.1 Test strategy

The project was tested at four levels.

Table: Levels of testing

| Level | What is tested | How |
|---|---|---|
| Unit and integration | Code, security rules, verdict rules, cryptography | 2,039 Python tests (pytest) and the frontend tests (Vitest), run by `tools/ci.py` |
| Component | Each part of the Legal Hash on its own | OCR benchmark, field extraction, narrative hash, field tagger, visual check, each on val |
| Whole method | The full Legal Hash against existing methods | One run on the held-out test sample at frozen settings, with an ablation |
| Security | The running system under attack | Adversarial inputs, the five-attack demo, OWASP ZAP scans, the access matrix, static and dependency scanners |

**Security tests are real tests.** For example, the tests change one byte of a report and check that its signature fails, walk every public route and fail if any content leaks, and send every API route as every role.

## 10.2 Evaluation protocol

The final evaluation followed rules that were fixed before the run:
- **Thresholds were chosen only on validation data.** The settings are min_conf 0.7 for F, t_n 0.0508 (13 of 256 bits) for N, a visual change on a photo counts as Tampered, and the field tagger is on.
- **The settings were frozen and signed.** They are read from the signed model registry. The evaluation script checks the registry signature and every model file hash before it runs.
- **The test sample was run once,** at the frozen commit `e05bb28`. Nothing was re-tuned after seeing test results.
- **The test sample:** 6 test documents (2 FIRs, 2 charge sheets, 2 statements). Every version of each, every page, in 3 captures. In total **330 changed copies** and **156 honest copies**.
- **Labels:** a "false alarm" is an honest (Equivalent) copy reported as Tampered.
- **Confidence intervals** are 95% intervals on the share.
- **All scan and photo captures are simulated** (section 9.4).

## 10.3 Headline results

Table: The full Legal Hash (F+N+V), all captures

| Measure | Validation | Test |
|---|---|---|
| Changed copies caught | 0.846 (274 of 324) | **0.873** (288 of 330; CI 0.83 to 0.90) |
| Major changes caught | 0.864 (228 of 264) | **0.894** (252 of 282; CI 0.85 to 0.92) |
| Minor changes caught | 0.767 (46 of 60) | **0.750** (36 of 48; CI 0.61 to 0.85) |
| False alarm on honest copies | 0.109 (17 of 156) | **0.301** (47 of 156; CI 0.23 to 0.38) |
| Inconclusive on honest copies | 0.372 (58 of 156) | **0.237** (37 of 156; CI 0.18 to 0.31) |
| Changed field correctly located | 0.915 (216 of 236) | **0.894** (244 of 273) |

**In plain words:**
- On new test documents, the system caught about **87 in 100** changed copies, and about **89 in 100** serious (Major) ones.
- When it caught a changed field, it named that field in the change list about **89 times in 100**.
- About **30 in 100** honest test copies raised a false alarm. On validation it was 11 in 100. The two confidence intervals do not overlap, so this is a real gap, not noise. Section 11.2 discusses it.

**Redaction check:** on test, 27 of 30 redacted copies were found, with 1 false alarm on 498 other copies.

## 10.4 Results by capture type

Table: Results by capture type (test)

| Capture | Changed caught | Major | Minor | False alarm | Inconclusive on honest |
|---|---|---|---|---|---|
| Digital PDF | 0.855 (94 of 110) | 0.872 | 0.750 | 0.146 (7 of 48) | 0.188 |
| Simulated scan | 0.900 (99 of 110) | 0.936 | 0.688 | 0.315 (17 of 54) | 0.278 |
| Simulated photo | 0.864 (95 of 110) | 0.872 | 0.812 | 0.426 (23 of 54) | 0.241 |

Catch rates are similar across captures. False alarms rise from digital to scan to photo copies.

## 10.5 Comparison with existing methods

Six baselines were run on the same test copies, each at the threshold chosen on validation for the best balance.

Table: Baselines against the Legal Hash (test)

| Method | Changed caught | False alarm on honest copies | What it means |
|---|---|---|---|
| SHA-256 | 1.000 (330 of 330) | **1.000** (156 of 156) | Flags every copy, honest or not |
| ssdeep (fuzzy hash) | 0.000 | 0.000 | Cannot link a photo or scan to a PDF at all |
| TLSH (fuzzy hash) | 0.458 (151 of 330) | 0.359 (56 of 156) | Close to guessing |
| pHash (whole page) | 0.188 (62 of 330) | 0.154 (24 of 156) | Misses most changes |
| OCR text difference | 0.461 (152 of 330) | 0.449 (70 of 156) | A misread word counts like a changed digit |
| MuRIL embedding similarity | 0.994 (328 of 330) | **0.949** (148 of 156) | Flags almost everything |
| **Legal Hash (F+N+V)** | **0.873** (288 of 330) | **0.301** (47 of 156) | Best balance, and it says what changed and where |

**Separation without a threshold.** On validation, no baseline could separate changed from honest copies: every area under the ROC curve (AUC) was between 0.40 and 0.53. An AUC of 0.50 is a coin toss.

**Reading the table.** Two baselines catch more changed copies than the Legal Hash, but only because they flag nearly every copy. Among the rest, the Legal Hash catches far more. Its false alarm rate is lower than TLSH, OCR difference, SHA-256 and the embedding. It is higher than pHash (which catches only 0.188) and ssdeep (which catches nothing). None of the baselines can say which field changed.

## 10.6 Ablation: what each part adds

The same frozen settings were used with parts switched off.

Table: Ablation on test (validation in brackets)

| Parts used | Changed caught | Minor caught | False alarm |
|---|---|---|---|
| F only | 0.682 (0.617) | 0.250 (0.150) | 0.147 (0.077) |
| N only | 0.312 (0.256) | 0.708 (0.700) | 0.154 (0.013) |
| V only | 0.061 (0.077) | 0.042 (0.017) | 0.038 (0.026) |
| F + N | 0.842 (0.790) | 0.750 (0.767) | 0.282 (0.083) |
| F + V | 0.724 (0.682) | 0.271 (0.167) | 0.186 (0.103) |
| **F + N + V** | **0.873 (0.846)** | **0.750 (0.767)** | **0.301 (0.109)** |

**What it shows:**
- **F is the backbone for Major changes.** Alone it catches 0.682 of changed copies.
- **N catches the Minor wording changes.** Minor caught rises from 0.250 to 0.750 when N is added to F.
- **V adds stamp and signature changes,** which no other part can see.
- **Each part adds catches, and each adds some false alarms.** On test, the false alarm of N alone rose from 0.013 to 0.154, and of F alone from 0.077 to 0.147.

## 10.7 Results by kind of change

Table: Changed copies caught by kind of change (test, all captures)

| Kind of change | Caught | Notes |
|---|---|---|
| Field change | 161 of 174 | The other 13 were Inconclusive, none were called Equivalent |
| Narrative change | 87 of 96 | 5 called Equivalent, 4 Inconclusive |
| Page change | 16 of 18 | 1 Equivalent, 1 Inconclusive |
| Stamp or signature change | 14 of 18 | 1 Equivalent, 3 Inconclusive |
| Pen annotation | 4 of 18 | 3 Equivalent, 11 Inconclusive. Pen marks are a known gap |
| Blur with an edit | 6 of 6 | |
| Redacted copies | 6 of 6 Not supported | As designed |

**Honest copies by kind.** Font changes were the hardest: 13 of 18 font-changed honest copies were flagged on test (4 of 15 on validation). Spacing changes: 6 of 18 (1 of 15). The untouched original in a scan or photo: 5 of 12 (1 of 12).

## 10.8 Component results (validation)

These were measured during the build, on validation data, to choose each part.

**OCR (Phase 6).** Critical-field exact match on 120 pages (1,549 field values):

Table: OCR benchmark (train and val pages)

| Engine | All | Digital | Simulated scan | Simulated photo | Seconds per page |
|---|---|---|---|---|---|
| **PP-OCRv5 mobile, with clean-up** | **0.966** | 0.972 | 0.982 | **0.946** | 3.4 to 4.0 |
| Tesseract 5, with clean-up | 0.942 | 0.984 | 0.975 | 0.871 | 1.9 to 2.5 |

On the held-out test_unseen pages, run once: PP-OCRv5 0.932, Tesseract 0.938, and simulated photos 0.828. PP-OCRv5 was kept because it was clearly better on photos, the hardest case.

**Field extraction and F (Phase 7).**
- On clean text, extraction accuracy was 1.0 on all four splits (over 160,000 field values).
- Through OCR, on test_unseen pages: digital 0.992, scan 1.0, photo 0.922.
- **Every one-digit change** to a critical field on clean input was caught: **1,175 of 1,175**.
- No change was reported on any format-only version: 0 of 1,140 (train), 240 (val), 240 (test) and 240 (test_unseen). All 228 zero-width traps passed.

**Verify v1 (Phase 8)**, the rule-based first version with F only, caught 0.611 of changed validation copies (198 of 324), with 0.083 false alarms (13 of 156).

**Narrative hash (Phase 12).** On 80 narrative wording edits and 159 honest copies (validation):

Table: Narrative hash against plain embedding similarity

| Method | AUC | Edits caught | False alarm |
|---|---|---|---|
| Plain MuRIL cosine on narrative windows | 0.753 | 59 of 80 | 5 of 159 |
| Narrative hash alone | 0.960 | 68 of 80 | 2 of 159 |
| Narrative hash with negation and word-swap checks | | **74 of 80** | **2 of 159** |

**Field tagger (Phase 13).** Extraction accuracy rose from 0.9753 to 0.9777 overall, and on simulated photos from 0.9393 to 0.9464. Digital and scan results did not change.

**Visual check (Phase 14)**, on 990 validation copies:
- Seals and signatures: **76 of 90** caught (0.844). Stamps removed 24 of 24, court stamps added 24 of 24, signatures swapped 21 of 21, stamps swapped only 7 of 21.
- Pen marks: **0 of 90**. Honest copies show stray ink of the same size as a thin pen note, so no threshold finds them at 5% false alarm or below.
- False alarm on honest copies: 29 of 810 (0.036); 22 of them on photos.

**Date checks (Phase 25):** 0 false flags on 230 clean documents.

## 10.9 Adversarial tests

Small scripted tests, each run once, on validation documents so that the test run stays a single use. "Caught" means Tampered (or a change or an invalid QR on the public page). "Flagged" means Inconclusive or a warning. "Missed" means reported as unchanged with no flag.

Table: Adversarial tests

| Attack | Cases | Caught | Flagged | Missed |
|---|---|---|---|---|
| Look-alike letter (homoglyph) in a critical field | 30 | 12 | 18 | 0 |
| Zero-width character inside a critical value | 30 | 0 | 30 | 0 |
| One digit painted over on the page image | 10 | 5 | 5 | 0 |
| Screen re-photo of a page with a digit edit (simulated) | 6 | 4 | 2 | 0 |
| Real QR copied onto a different FIR (replay) | 8 | 8 | 0 | 0 |
| One dark pixel next to a value | 6 | 0 | 0 | 6 |

**Notes:**
- Homoglyphs in names and places were Tampered. In numbers and dates they were Inconclusive, because the value no longer reads as a number or date. Every case carried the `homoglyph` flag.
- A zero-width character cannot be seen on a page, so by design it is removed before comparison and flagged. Whether a flag alone is enough is a policy question.
- One pixel changes no character, so by design it is not reported.
- A screen re-photo of an **unchanged** page (simulated moire, glare and blur) gave Equivalent 3 times and a false alarm 3 times.

## 10.10 Attack demo on the live system

`tools/attack_demo.py` runs five attacks against the running system (4 December 2026). All five were caught.

Table: Attack demo results

| Attack | Result |
|---|---|
| A. Edit a custody log row directly in the database | The log checker reported `row_edited` |
| B. Delete or overwrite a stored original, then point the database at new bytes | Delete and retention change refused by Object Lock; the live hash and seal check refused to issue a copy (409) |
| C. The Admin tries to open evidence | Refused (403) three times; three `access.denied` events logged |
| D. Swap the narrative model file, or raise a threshold | Refused: "does not match the signed registry" and "signature does not check" |
| E. A QR code signed with another key | "This QR code is not valid." |

The script works on its own demo case and puts back every row it changes. Full steps are in `docs/ATTACK_DEMO.md`.

## 10.11 Security scans and checks

- **OWASP ZAP 2.17.1:** a passive baseline scan of the web app and a passive API scan from the OpenAPI file (76 paths, 80 endpoints). Result: **0 High, 0 Medium**, 2 Low on each scan (missing Cross-Origin-Embedder-Policy and Cross-Origin-Resource-Policy headers). Both scans ran without a sign-in, so pages behind the login were not crawled, and no active attack scan was run.
- **Automated tests:** 2,039 Python tests passed, 21 skipped (they need Docker test services).
- **Static and dependency scans in CI:** Semgrep, Bandit, pip-audit, npm audit (6 moderate findings, all in development-only lint tools) and gitleaks passed.
- **Access matrix:** every API route was sent as every role, and each result matched the table.
- **ASVS Level 2:** of 253 items, 158 are done, 16 planned, 71 not applicable and 8 accepted gaps (Appendix D).

## 10.12 Speed

Measured on the development laptop (Intel Core i5-12450H, no GPU), one worker, nothing cached.

Table: Time per page (test sample, 491 copies timed)

| Capture | Legal Hash only, median | With OCR, median | With OCR, 95th percentile |
|---|---|---|---|
| All | 4.0 s | 10.6 s | 23.2 s |
| Digital | 3.8 s | 11.8 s | 22.7 s |
| Simulated scan | 4.0 s | 9.8 s | 24.3 s |
| Simulated photo | 4.2 s | 10.2 s | 21.1 s |

The first check after a start loads the models: about 100 seconds for a staff check and about 3.5 minutes for a public check.

## 10.13 Requirements check

The final status of every requirement is in Chapter 3:
- **Met:** the core verdicts, every one-digit field change caught on clean input, every security requirement except TLS between containers, the investigation features and the reports.
- **Partly met:** the public check time (only once models are loaded), custody export (no separate file), phone-width layout (not tried on a real phone).
- **Not met:** the false alarm targets for scans (5%) and photos (10%), the 5-second target for digital PDFs with OCR, and pen annotation detection (FR-20).
- **Not yet tested:** restore from backup (Phase 28).
