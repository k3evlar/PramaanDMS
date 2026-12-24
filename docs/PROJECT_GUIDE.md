# Pramaan DMS: The Complete Project Guide

This guide explains the whole project from zero. You do not need to know anything about it before reading. Part A explains what Pramaan is, what it does and how it does it. Part B is a step-by-step plan for presenting it.

Every number in this guide comes from the project's own measured results (`docs/RESULTS.md`, `PROGRESS.md`). Nothing is estimated.

---

# PART A: UNDERSTAND THE PROJECT

## 1. Pramaan in one minute

**Pramaan** (Sanskrit/Hindi for "proof") is a secure system for storing and checking police documents: FIRs, witness statements and charge sheets.

Its main idea is simple. When someone shows you a copy of a police document (a printout, a scan, a phone photo), Pramaan can tell you:

- **Is this copy honest?** Same content, just photographed or reprinted.
- **Or was something changed?** And if so, **what** changed (for example, "the date of report was 08-10-2025, now it is 09-10-2025"), and **how serious** it is.
- **When** the change probably happened, and **who** had access at that time.

Around this idea it builds a full secure evidence store: login with two-factor codes, encryption, write-once storage, digital seals, a tamper-evident log of every action, and protection against insiders (even the system admin cannot read evidence).

- **Built for:** Smart India Hackathon problem **SIH26190** (Ministry of Home Affairs): "Secure Digital Document Management System for Legal and Investigation Documents".
- **Built as:** a final-year capstone project (BE, AI and ML, BMSIT&M Bengaluru), aimed at an industry panel and a research paper.
- **Status:** 27 of 28 build phases done. Phase 28 (paper, report, final clean-up) is next.

---

## 2. The problem, explained with an example

Today, digital documents are usually protected with a **cryptographic hash** such as SHA-256. A hash is a "digital fingerprint" of a file: change one byte and the fingerprint changes completely.

Imagine an FIR is stored on a police server. Later a lawyer brings a printed copy to court. Someone takes a phone photo of it to check it.

| What happened to the copy | What SHA-256 says | What is actually true |
|---|---|---|
| Nothing. It is the same file. | Same | Same |
| Printed and photographed. Nothing changed. | **Different** | Same content |
| Printed with a different font. Nothing changed. | **Different** | Same content |
| The date of report changed from 08 to 09. | **Different** | **Changed!** |

So SHA-256 has two problems:

1. **Too strict.** Any rescan, reprint or photo gives a different fingerprint, so honest copies look "tampered". In our tests SHA-256 called **100% of honest copies** different.
2. **Says nothing useful.** It can only say "different". It cannot say *what* changed or whether it matters.

Two more gaps exist in today's systems:

3. **Insiders.** Someone with access (an officer, an admin) can quietly edit a record. Most systems trust their own admins.
4. **Outside checking.** A person outside the police (a court clerk, a lawyer, a citizen) cannot easily check a paper copy without being given the original file.

---

## 3. The solution: the "Legal Hash"

Pramaan adds a new kind of fingerprint called the **Legal Hash**. It ignores harmless changes (scan, photo, font, spacing) but catches real content changes and explains them.

Think of it as three experts checking the copy, each looking at a different thing:

| Part | Nickname | What it looks at | How it works | Catches |
|---|---|---|---|---|
| **F** | The fact checker | Critical fields: FIR number, dates, names, places, law sections, amounts, officer ID and so on (31 fields), plus the dates, names and numbers inside the story text | Reads each value, puts it in a standard form, and makes an exact keyed fingerprint (HMAC-SHA-256) | Any change to a key fact, even one digit |
| **N** | The story checker | The free-text narrative (what happened) | An AI model (MuRIL, trained by us) turns each 3-sentence window into a 256-bit code. Similar wording gives similar codes | Wording changes, "not" added or removed, words swapped |
| **V** | The stamp checker | Stamps and signatures (the coloured ink) | Finds the ink regions, aligns the copy to the original, compares with perceptual hashes | Removed, swapped or added stamps and signatures |

Plus **S**, plain SHA-256, which is still used for one thing: if the copy is the exact same file, the answer is "Identical" instantly.

**Why three parts and not just AI?** A learned AI model is "smooth" by design: it thinks "12/03/2026" and "13/03/2026" are almost the same. But in a legal document that one digit is the most important change. So exact facts are checked by exact rules (F), and only the flowing text is checked by AI (N). Each part covers the others' weak spots.

---

## 4. The four verdicts

Every check ends in one of four answers:

| Verdict | Meaning | Example |
|---|---|---|
| **Identical** | Exactly the same file (same SHA-256) | The original PDF uploaded again |
| **Equivalent (Format)** | Same content. Only the capture or format differs | A phone photo of an unchanged printout |
| **Tampered** | Content changed. Severity is **Major** or **Minor**. The change list shows what changed and where | The date of report changed (Major); a punctuation change in the narrative (Minor) |
| **Inconclusive** | No clear change found, but some critical fields could not be read clearly. Sent to a human | A blurry photo where the FIR number is unreadable |

A fifth outcome, **Not supported**, is given for redacted (blacked-out) copies. They are not handled in version 1.

**Major vs Minor:**
- **Major:** a critical field changed; a date, name, number or section inside the story changed; a "not" was added or removed (negation flip); a page added, removed or reordered; a stamp or signature changed; a pen mark over a critical field.
- **Minor:** wording or punctuation changed, name order changed, a non-critical field changed, a pen mark outside critical fields.

**Three important rules** (from `docs/TAMPERING_DEFINITION.md`, with 51 worked examples):
1. **A reworded statement with the "same meaning" is Tampered, not Equivalent.** In legal documents, the exact words matter.
2. **A clear edit always wins over an unreadable field.** Blur cannot be used to hide an edit.
3. **The verdict is advice for an officer**, never a legal ruling.

---

## 5. How the Legal Hash works, step by step

When a copy is checked, it goes through this pipeline (`LEGAL_HASH_SPEC.md`):

```
Copy (PDF, scan or photo)
  1. SHA-256 of the exact bytes       -> same as original? answer "Identical", stop
  2. Clean the image                  -> straighten, fix perspective, remove noise, split pages
  3. OCR (read the text)              -> words + their boxes on the page + a confidence score
  4. Redaction check                  -> blacked-out copy? answer "Not supported", stop
  5. Find the critical fields         -> rules and patterns first, then an AI tagger fills gaps
  6. Normalize the values             -> put every value into one standard form
  7. F: fingerprint each field        -> HMAC-SHA-256 with a secret key
  8. N: hash the narrative            -> AI model gives a 256-bit code per 3-sentence window
  9. V: hash stamps and signatures    -> perceptual hash per ink region
 10. Compare with the stored original -> list of changes -> verdict + severity
```

### 5.1 OCR (reading the text)
- Engine: **PP-OCRv5 mobile** (PaddleOCR models, run through RapidOCR). It was chosen over Tesseract by a benchmark on our dataset (`docs/OCR_BENCHMARK.md`): 0.966 against 0.942 on the selection measure.
- Each word comes with its position (box) and a confidence score. Low-confidence words are never called "changed"; they go to the "could not verify" list.

### 5.2 Normalization (the secret of ignoring harmless changes)
The same value can be written many ways. Normalization turns each into one standard form so formatting never looks like a change:

| Written as | Becomes |
|---|---|
| "12/03/2026", "12-03-2026", "12 March 2026", "12th Mar 2026" | `2026-03-12` |
| "5,00,000", "500000", "5 lakh" | `500000` |
| "u/s 303(2) BNS", "Section 303 (2) of BNS" | `BNS:303(2)` |
| "Shri R. Kumar", "R KUMAR" | same name (honorifics and case removed for matching) |

Some things are **flagged, not fixed**, because they are attack tricks:
- **Homoglyphs:** a letter from another alphabet that looks the same (Cyrillic "а" vs Latin "a").
- **Zero-width characters:** invisible characters hidden inside a value.

The "equivalence traps" test (1,860 format-only changes) produced **0 false changes** at the rule level.

### 5.3 F: Field fingerprints
`F = HMAC-SHA-256(secret key, field_name : normalized_value)`

- HMAC is a hash with a secret key. It is used instead of a plain hash because dates and numbers are short and easy to guess. Without the key, nobody can guess the value from the fingerprint.
- The key lives in the key vault (OpenBao), not in code.
- One-character test: **1,175 of 1,175** single-character field edits were caught (Phase 7).

### 5.4 N: The narrative hash (the AI part)
- **Model:** MuRIL base (Google, Apache-2.0 licence), plus a small layer that outputs 256 bits.
- **Training idea (contrastive / triplet learning):** show the model three texts at a time:
  - *Anchor:* the clean original sentence window.
  - *Positive:* the same text after OCR noise from a scan or photo. "Pull these close."
  - *Negative:* the same text with a real wording edit. "Push these apart."
- Dates, names and numbers are replaced by placeholders like `<DATE>` before the model sees the text, because F already checks them exactly.
- **Threshold:** a window is "changed" if more than **13 of 256 bits** differ (chosen on the validation set).
- **Two simple rules beside the model** (so a model miss cannot hide them):
  - **Negation check:** counts words like "not", "never", "no" in each matching sentence. A different count is a Major change.
  - **Word-swap check:** a real English word replaced by another real word. OCR mistakes almost always make non-words, so this catches true swaps the model lets through.
- Trained on a laptop CPU (about 2.4 hours), shipped as an ONNX file. The file's SHA-256 is checked before every load.
- **Result on validation:** caught 74 of 80 narrative edits (0.925) with 2 false alarms in 159 honest copies (0.013). Plain MuRIL similarity without training reached only 0.738.

### 5.5 Field tagger (the second AI model)
A MuRIL token tagger that finds fields the rules missed. Rules always come first. If the tagger disagrees with the rules, the rule value is kept and the field is flagged as low confidence. The gain is small (field accuracy 0.9753 to 0.9777 on validation), mostly on photos.

### 5.6 V: Stamps and signatures
1. Find the coloured ink regions (stamps, signatures) on the original.
2. Align the copy to the original (ORB features and RANSAC, standard computer vision).
3. Find each region on the copy and compare: how much ink is left, a 64-bit perceptual hash, mask overlap, and for round stamps the ring pattern.
4. New ink outside known regions means an added stamp or mark.

Validation results: stamp removed 24/24, court stamp added 24/24, signature swapped 21/21, stamp swapped only 7/21. **Pen marks are not caught** (0 of 90): honest copies show the same amount of stray ink as a thin pen note.

### 5.7 The verdict logic
```
if SHA-256 matches:           Identical
if redacted copy:             Not supported
changes  = clear field changes + story changes + negation flips + stamp changes + page changes
unreadable = critical fields read with low confidence
if changes:                   Tampered (Major or Minor), plus the "could not verify" list
else if unreadable:           Inconclusive
else:                         Equivalent
```

Every verdict stores the model version, OCR version, rules version, thresholds and code version. Running the same check again **must give the same answer** (repeatability, a forensic rule). This was tested.

The final thresholds are kept in a **signed config file**. If anyone changes a threshold or swaps a model file, the system refuses to run.

### 5.8 A worked example
- Original FIR-0038 (stored): date of report **08-10-2025**.
- A printed copy where the date was changed to **09-10-2025** is photographed on a phone.
- Steps: SHA-256 differs, so continue. OCR reads both pages. The "date of report" field normalizes to `2025-10-09`. Its HMAC differs from the stored one.
- Verdict: **Tampered (Major)**. Change list: "Date of report: original 08-10-2025, copy 09-10-2025", with a red box on the same spot in both page images.

---

## 6. Security: the five layers

| Layer | What it does | How |
|---|---|---|
| **1. Lock** (who can enter) | Only real staff sign in, and only see their own cases | Argon2id password hashing, TOTP 6-digit codes from an authenticator app (cannot be switched off), backup codes, lockout after 5 wrong tries for 15 minutes, sessions end after 15 idle minutes or 8 hours, role-based plus case-level access on every route |
| **2. Protect** (keep it secret) | Stolen disks or databases reveal nothing | Every file gets its own AES-256-GCM key. That key is wrapped by a master key that never leaves the key vault (OpenBao). Document text in the database is encrypted too |
| **3. Seal** (prove it at intake) | Prove what was received and when | At upload: SHA-256 of the exact bytes, an Ed25519 digital signature over the intake record, and an RFC 3161 trusted timestamp. Originals go to write-once storage (S3 Object Lock, COMPLIANCE mode): cannot be overwritten or deleted, not even by the admin |
| **4. Track** (record every action) | Nobody can secretly rewrite history | Every action (upload, view, verify, download, refused access) is a custody event. Events go into a **Merkle tree transparency log** (the same idea as Certificate Transparency, RFC 6962). Signed "tree heads" are exported daily outside the system. Editing or deleting a log row is detected |
| **5. Verify and investigate** | Check copies and find out what happened | The Legal Hash, the tamper window, date checks, forensic reports |

### 6.1 Insider protection (the highest priority threat)
- **The Admin cannot read evidence.** Admins manage accounts only. Every refused attempt is logged.
- **Two-person rule:** risky actions need a second person to approve, and nobody can approve their own request. These include: rotating keys, releasing a legal hold, archiving, giving someone Supervisor or Admin role, resetting a password or phone.
- **No delete.** There is no DELETE, PUT or PATCH route for evidence. Only archive, and archive is blocked by a legal hold.
- **The log does not depend on trusting the admin.** Tree heads are signed and copied outside.

### 6.2 Application hardening
HTTPS with security headers and a Content Security Policy, CSRF protection, rate limits (sign-in, uploads, public check), ClamAV virus scan on every upload (infected files go to an encrypted quarantine), file type checked by its real bytes, PDF bomb protection, no secrets in code or logs.

Built against the **OWASP ASVS Level 2** checklist and a **STRIDE threat model** with 59 threats, each with a phase and a test (`docs/THREAT_MODEL.md`, `docs/ASVS_CHECKLIST.md`).

### 6.3 Attacks on the AI
- **Model swap:** the model files and thresholds are listed in a signed registry. A changed file or threshold is refused.
- **Adversarial text:** homoglyphs and zero-width characters are flagged.
- **Training data poisoning:** every dataset split has a recorded SHA-256 hash.

---

## 7. Investigation features

### 7.1 QR-sealed copy and the public check page
- A **Supervisor** issues an official copy: a PDF of the original with a **signed QR code** (bottom right) and a copy ID like `QC-XXXX-XXXX`. An IO can request one.
- **Anyone** (no login) opens the `/check` page, photographs the pages with the QR in view, and presses "Check this copy".
- The public page shows **one fixed message** and nothing else. For example: "This copy matches the sealed record." or "A critical field was changed." It **never** shows names, values or where the change is. This protects private case data.
- Officers of the case see the full change list on the document page.
- **Forged QR:** "This QR code is not valid."
- **Real QR stuck on a different page (replay):** caught, because the check compares the photographed content, not just the QR signature (8 of 8 caught).
- The photos sent to the public page are deleted when the check ends.

### 7.2 Tamper window
When a change is found, the obvious question is "when, and who?". Pramaan records a **checkpoint** at every staff check, public check, copy issue and download, plus an hourly re-check of stored originals. When a check finds a change, the system shows:
- the time between the **last check that found nothing changed** and the **first check that found a change**,
- the people who acted in that time,
- each event with its proof from the transparency log.

This narrows the suspects from "everyone who ever touched the file" to "these people in this window".

### 7.3 Date checks (backdating)
Simple rules that look for impossible dates, shown as advice for the officer:
- **L1, L2 (law dates):** BNS, BNSS and BSA came into force on 1 July 2024. A document dated earlier that cites BNS sections is suspicious.
- **T1 to T4 (timeline):** for example, an incident dated after the report, or a statement dated before its FIR.
- **S1 (seal time):** the document's date compared with when it was actually sealed.

On 230 clean documents: 0 false flags. Flags never change a verdict and never reach the public page.

### 7.4 Forensic report
One click makes a **signed PDF** for a finished check: verdict, each change with old and new value, the "could not verify" list, hashes, seal and timestamp, custody history, tool and model versions, thresholds, and the **known error rates**. Anyone can check the report offline with `tools/verify_report.py`. Changing one byte fails the check.

### 7.5 Section 63 draft
The Bharatiya Sakshya Adhiniyam (BSA) 2023 Section 63 deals with certificates for electronic records, which include hash values. Pramaan generates a **draft only**, marked on every page "DRAFT FOR OFFICER REVIEW. NOT A CERTIFICATE." It fills in only facts the system stores (hash, IDs, times, seal facts). Every declaration, name and signature is left blank for the officer.

---

## 8. Users and roles

| Role | Demo user | What they can do |
|---|---|---|
| Investigating Officer (IO) | USR-IO-4491 | Create cases, upload, verify, request QR-sealed copies |
| Supervisor (SHO) | USR-SHO-1002 | All IO actions, plus approve requests and issue QR-sealed copies |
| Court Clerk | USR-CLK-8821 | Verify copies only, see the change list for their cases |
| Auditor | USR-AUD-3004 | Read the custody log and transparency log. **No document content** |
| System Admin | USR-ADM-0001 | Manage accounts. **No evidence access** |
| Public (no login) | none | The QR check page only. Sees one fixed message |

Each role has its own dashboard. The app screens are: role dashboards, case and document pages, Verify and the result page with the change view, Approvals, Accounts, the Audit log (with an in-browser proof check of any entry), Reports, Investigation tools (tamper window and date checks), Settings (sessions and backup codes), and the public `/check` page. Passwords and TOTP secrets for the demo accounts are in `data/demo_accounts.txt` (on the laptop only, never committed).

---

## 9. Architecture

### 9.1 The big picture
It is a **modular monolith**: one FastAPI backend with clear modules, plus one background worker. Everything runs with Docker Compose.

```
                    Browser / Phone
                          |
                     HTTPS :8443
                          |
               +----------------------+
               |  frontend (nginx)    |  React app, rate limits, security headers
               +----------------------+
                          |
               +----------------------+         +-----------+
               |  api (FastAPI)       |-------->|  clamav   |  virus scan
               +----------------------+         +-----------+
                 |      |       |    \
                 |      |       |     \----------> openbao  (keys, signing)
                 |      |       |
          postgres  seaweedfs  valkey (job queue)
          (records) (write-once      |
                     files)          v
                          +----------------------+
                          |  worker (Celery)     |  OCR, Legal Hash, reports,
                          +----------------------+  log sequencing, re-checks
                                     |
                                    tsa  (RFC 3161 timestamps)
```

Only the frontend port is published. Every other service is on an internal network.

### 9.2 The containers

| Container | Job |
|---|---|
| frontend | React + TypeScript app, served by nginx over HTTPS |
| api | FastAPI backend: all routes and rules |
| worker | Celery background jobs: OCR, Legal Hash, reports, log, hourly re-check |
| postgres | Database (PostgreSQL 16) |
| seaweedfs | File storage with S3 Object Lock (write-once) |
| valkey | Job queue |
| openbao | Key vault: master keys, signing keys, HMAC key |
| clamav | Virus scanner |
| tsa | Local timestamp service (a test authority, not a trusted one) |
| migrate, storage-init, openbao-init | Short start-up jobs |

### 9.3 Backend modules (`app/`)

| Module | Does |
|---|---|
| auth | Sign-in, TOTP, sessions, lockout |
| access | Roles, case access, two-person approvals |
| cases | Cases and members |
| evidence | Upload, storage, encryption, legal hold, archive |
| crypto | Key management (OpenBao), hashing |
| seal | Intake seal and timestamps |
| ledger | Merkle transparency log, proofs, exports |
| custody | Chain of custody views |
| legalhash | Image cleaning, OCR, fields, normalization, F, N, V, verdict |
| verify | Verify API, QR copies, public check |
| investigate | Tamper window, date checks |
| reports | Forensic PDF, Section 63 draft |
| admin | User management (no evidence access) |

`ml/` holds the dataset generator, training code, evaluation code and the signed model registry.

### 9.4 Main data flows

**Upload (intake):** file -> check real file type and size -> virus scan -> SHA-256 -> encrypt with a new key -> store write-once -> sign intake record -> timestamp -> log event -> background job: OCR and Legal Hash -> fingerprint stored and logged.

**Verify (staff):** copy -> SHA-256 compare -> Legal Hash on the copy -> compare with stored fingerprint -> verdict and change list -> stored with all versions -> log event.

**Verify (public, QR):** phone photo -> read QR -> check signature -> fetch the sealed record -> Legal Hash on the photo -> one fixed message -> log event -> photo deleted.

### 9.5 Technology stack and why

| Area | Choice | Why |
|---|---|---|
| Backend | Python, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Same language as the ML code, automatic API docs |
| Database | PostgreSQL 16 | Reliable, append-only grants for log tables |
| Storage | SeaweedFS (S3 API, Object Lock) | Write-once originals. MinIO was not used: its community repository is archived |
| Queue | Valkey + Celery | Background jobs. Valkey used instead of Redis because of Redis's licence change |
| Keys | OpenBao | Same API as HashiCorp Vault, but open licence (Vault moved to the Business Source License) |
| OCR | PP-OCRv5 via RapidOCR | Won our benchmark. Surya excluded: its model weights restrict commercial use |
| AI | PyTorch (training), ONNX Runtime (running), MuRIL | All licences allow commercial use |
| Images | OpenCV, imagehash | Alignment and perceptual hashes |
| Crypto | `cryptography`, `argon2-cffi`, `pyotp` | Well-known libraries. No home-made crypto |
| Frontend | React, TypeScript, Vite, Tailwind | Fast, works on phones |
| CI | pytest, Bandit, Semgrep, pip-audit, npm audit, gitleaks | One script (`tools/ci.py`) runs them all |

Every library and model is listed with its licence in `docs/LICENCES.md`. No non-commercial licences.

---

## 10. The dataset: FIR-Tamper

Real police documents cannot be used (privacy and law). So the project built its own **synthetic** dataset. All names, places and case details are invented.

| Item | Value |
|---|---|
| Original documents | 230 (92 FIRs, 69 witness statements, 69 charge sheets) |
| Versions (changed and honest copies) | 6,560 |
| Samples (each version in 3 captures: digital PDF, simulated scan, simulated phone photo) | 19,680 |
| Splits | train 140, val 30, test 30, test_unseen 30 (a different template family) |
| Reproducible | The same seed rebuilds byte-identical files. Every split has a recorded SHA-256 |

**What kinds of copies it contains:**
- **Tampered:** field edits (date, name, amount, section), narrative edits (word swap, negation, sentence added or removed), page changes, stamp and signature changes, pen annotations.
- **Equivalence traps (honest):** number and date formats, separators, honorifics, reflowed layout, different fonts, spacing.
- **Others:** blurred copies (should be Inconclusive), redacted copies (should be Not supported).

Labels are checked by a validator that encodes each tampering rule.

**Honest note:** the real phone capture set (400 photos of printed pages) was planned but cut (decision D218). Every "scan" and "photo" result is from **software-simulated** captures.

---

## 11. Results (real numbers from real runs)

### 11.1 How the testing was done
- Thresholds were chosen **only** on the validation set.
- The test set was run **once**, at a frozen code commit (`e05bb28`), with thresholds read from the signed config. Nothing was re-tuned after seeing test results.
- Test sample: 6 test documents, every version, 3 captures each: 330 changed copies and 156 honest copies.

### 11.2 The headline (full Legal Hash F+N+V)

| Measure | Validation | **Test** |
|---|---|---|
| Changed copies caught | 0.846 | **0.873** (288 of 330) |
| Major changes caught | 0.864 | **0.894** |
| Minor changes caught | 0.767 | **0.750** |
| False alarm on honest copies | 0.109 | **0.301** (47 of 156) |
| Inconclusive on honest copies | 0.372 | **0.237** |
| Changed field correctly located | 0.915 | **0.894** |

**In plain words:** on new test documents, the system caught about 87 in 100 changed copies. But about 30 in 100 honest copies were wrongly flagged as changed, much worse than the 11 in 100 seen on validation. The thresholds chosen on 6 validation documents did not carry over perfectly to 6 new documents, mostly on font and spacing changes in simulated scans and photos.

### 11.3 Compared with existing methods (test set)

| Method | Changed caught | False alarm on honest copies | What it means |
|---|---|---|---|
| SHA-256 | 1.000 | **1.000** | Flags every copy, honest or not |
| ssdeep (fuzzy hash) | 0.000 | 0.000 | Cannot compare a photo with a PDF at all |
| TLSH (fuzzy hash) | 0.458 | 0.359 | Near chance |
| pHash (whole page) | 0.188 | 0.154 | Misses most changes |
| OCR text diff | 0.461 | 0.449 | One misread word counts the same as one changed digit |
| MuRIL similarity (plain AI) | 0.994 | **0.949** | Flags almost everything |
| **Legal Hash (F+N+V)** | **0.873** | **0.301** | Best balance; also says what changed and where |

On validation, no baseline could separate changed from honest copies (all AUC values between 0.40 and 0.53, where 0.50 is a coin toss).

### 11.4 What each part adds (ablation on test)

| Parts used | Changed caught | False alarm |
|---|---|---|
| F only (facts) | 0.682 | 0.147 |
| N only (story) | 0.312 | 0.154 |
| V only (stamps) | 0.061 | 0.038 |
| F + N | 0.842 | 0.282 |
| F + V | 0.724 | 0.186 |
| **F + N + V** | **0.873** | **0.301** |

N adds the most for Minor wording changes (on validation, Minor caught went from 0.150 with F alone to 0.767 with F+N). Each part adds catches, and each adds some false alarms.

### 11.5 Adversarial tests

| Attack | Cases | Caught | Flagged (Inconclusive or warning) | Missed |
|---|---|---|---|---|
| Homoglyph in a critical field | 30 | 12 | 18 | 0 |
| Zero-width character in a value | 30 | 0 | 30 (flagged by design) | 0 |
| One digit painted over on the page image | 10 | 5 | 5 | 0 |
| QR replay on a different page | 8 | 8 | 0 | 0 |
| One dark pixel near a value | 6 | 0 | 0 | 6 (by design: no character changed) |

### 11.6 Attack demo (live system, 4 December 2026)
`tools/attack_demo.py` runs five real attacks. All five were caught:

| Attack | Result |
|---|---|
| A. Edit a custody log row directly in the database | Log checker reported `row_edited` |
| B. Delete or overwrite a stored original, then repoint the database to fake bytes | Delete refused by Object Lock; the live hash and seal check refused to issue a copy (409) |
| C. Admin tries to open evidence | Refused (403) three times, three `access.denied` events logged |
| D. Swap the AI model file, or raise a threshold | Refused: "does not match the signed registry" |
| E. Forged QR code | "This QR code is not valid." |

### 11.7 Security scans and tests
- **OWASP ZAP** (passive baseline and API scans, without sign-in): 0 High, 0 Medium, 2 Low findings.
- **Automated tests:** 2,039 Python tests passed (21 skipped), plus frontend tests, Bandit, Semgrep, pip-audit, npm audit and gitleaks in CI.

### 11.8 Speed
About **4 seconds per page** for the Legal Hash on one laptop CPU (no GPU), and about **10.6 seconds per page** including OCR. The first check after a start is slow (models load: about 100 seconds for a staff check, about 3.5 minutes for a public check).

---

## 12. Research contributions

These are the points for the paper (`docs/NOVELTY.md`). The building blocks (SHA-256, HMAC, Ed25519, Merkle trees, MuRIL, triplet loss, perceptual hashing) all exist already. What is new is how they are defined, combined and applied to legal documents:

1. **C1: A legal tampering definition.** Four verdicts that separate format changes from content changes, with Major/Minor severity, "reworded is Tampered", and "a clear edit beats an unreadable field".
2. **C2: The hybrid Legal Hash.** Exact keyed fingerprints for facts, a learned binary hash for the story, perceptual hashes for stamps, returning which part changed and where.
3. **C3: The FIR-Tamper dataset.** Synthetic English FIRs, statements and charge sheets with labelled changes and equivalence traps.
4. **C4: Tamper window detection.** Linking check results to a transparency log to show when a change happened and who had access.
5. **C5: A benchmark with published error rates** against six existing methods.

**Research questions:**
- RQ1: Can the Legal Hash separate format changes from content changes better than existing methods? (Section 11.3)
- RQ2: Does a trained binary narrative hash catch small wording edits while ignoring OCR noise, and what does each part add? (Sections 5.4 and 11.4)
- RQ3: Can linking checks to a transparency log narrow when a change happened and who had access? (Section 7.2; shown correct in scripted scenarios in Phase 24)

---

## 13. Known limits (say these openly)

1. **False alarms on new documents:** about 30 in 100 honest copies flagged on the test set (11 in 100 on validation). A Tampered verdict means "an officer should look", not "someone changed it".
2. **No real phone photos measured.** All scan and photo results are software-simulated.
3. **Many Inconclusive answers on photos.** About a quarter of honest test copies. This is by design: when unsure, the system says so instead of guessing.
4. **Pen marks are not caught** by the visual check, and stamp swaps are caught only 7 of 21 times.
5. **English only**, typed or printed. No Hindi, no handwriting, no redacted copies.
6. **Staff verify of a QR-sealed PDF** reads the QR block as a new stamp. Use the public check page for QR-sealed copies.
7. **Speed:** about 10 seconds per page with OCR on a laptop CPU. Slow for large cases.
8. **Demo-grade infrastructure:** the timestamp service is a local test authority, OpenBao stands in for a real hardware security module, and there is no integration with real police systems (CCTNS, e-Sakshya, ICJS). The API is ready for such systems to call.
9. **No authenticated or active ZAP scan** was run.
10. **No legal standing is claimed.** The system is "designed in line with" ISO/IEC 27037, NIST SP 800-86 and BSA Section 63. No certification is claimed, and it gives no legal ruling.

---

## 14. What is left (Phase 28)

Research paper draft, project report, `docs/LIMITATIONS.md`, user guide, final demo data, a backup and restore test, and a clean install on a fresh machine. The real-phone demo runs (Phases 9, 23, 26) are also still open for the owner.

The optional stretch phase (Phase S, a contradiction check between statements) was not started. Say "future work" if asked.

---

## 15. Glossary

| Term | Simple meaning |
|---|---|
| Hash / SHA-256 | A fixed-length fingerprint of a file. One changed byte gives a totally different hash |
| HMAC | A hash that also uses a secret key, so nobody without the key can make or guess it |
| OCR | Optical Character Recognition: reading text from an image |
| Normalization | Writing every value in one standard form so format differences disappear |
| Perceptual hash (pHash) | A fingerprint of how an image looks, so small lighting changes give a similar hash |
| Triplet loss | Training that pulls similar examples together and pushes different ones apart |
| Hamming distance | How many bits differ between two codes |
| AES-256-GCM | Strong standard encryption that also detects changes to the encrypted data |
| Envelope encryption | Each file has its own key; that key is itself encrypted by a master key |
| Ed25519 | A fast, modern digital signature algorithm |
| RFC 3161 timestamp | A signed statement from a time authority: "this data existed at this time" |
| Merkle tree | A tree of hashes where changing any entry changes the root. Used to prove a log was not rewritten |
| Signed tree head (STH) | The signed root of the Merkle tree at a moment in time |
| Inclusion proof | Proof that one event is in the log |
| Consistency proof | Proof that the log only grew and nothing was rewritten |
| Object Lock (COMPLIANCE) | Storage setting that makes a file impossible to change or delete until a date |
| TOTP | The 6-digit code from an authenticator app that changes every 30 seconds |
| Argon2id | A slow, memory-hard password hashing method that resists cracking |
| RBAC | Role-based access control |
| IDOR | A bug where changing an ID in a URL shows someone else's data. Tested on every case route |
| STRIDE | A threat-modelling checklist: Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege |
| OWASP ASVS | A checklist of web application security requirements |
| BNS, BNSS, BSA | The new Indian criminal laws (replacing IPC, CrPC, Evidence Act), in force from 1 July 2024 |
| Ablation | Switching parts off one at a time to see what each contributes |
| False alarm | An honest copy wrongly called changed |
| Recall / catch rate | Share of changed copies that were caught |

---

## 16. Where to find things

| You want | Look at |
|---|---|
| The idea in one place | `PROJECT_BRIEF.md` |
| How the Legal Hash works | `LEGAL_HASH_SPEC.md` |
| The verdict rules with examples | `docs/TAMPERING_DEFINITION.md` |
| All results | `docs/RESULTS.md` (section 7 is the final test) |
| The AI models | `docs/MODEL_CARD.md` |
| Security threats | `docs/THREAT_MODEL.md`, `SECURITY_FORENSICS.md` |
| The attack demo | `docs/ATTACK_DEMO.md` |
| Feature tour | `docs/WALKTHROUGH.md` |
| Every decision and why | `DECISIONS.md` (227 decisions) |
| What was done each phase | `PROGRESS.md` |
| Diagrams (architecture, DFD, sequence, state) | `docs/cca/diagrams/` |

---
---

# PART B: HOW TO PRESENT THE PROJECT

## 17. The story you are telling

Keep one simple story in mind. Everything you show supports it:

> "A hash can tell you a copy is different. It cannot tell you if the difference matters. Pramaan tells an honest photo from a real edit, shows exactly what changed, and shows when and who. And it protects the evidence even from its own administrators."

## 18. Before the day (checklist)

**One day before:**
1. Start the app: double-click `start.cmd` (or run `.\start.cmd` in PowerShell). It starts Docker Desktop if needed, builds images if missing, and opens the browser. Or: `docker compose up -d --wait`.
2. Open https://127.0.0.1:8443 and accept the certificate warning (Advanced, then Continue).
3. Check every demo account signs in. Codes come from the authenticator app on your phone, or `.venv\Scripts\python tools\demo_code.py USR-IO-4491` on the laptop.
4. Run `.venv\Scripts\python tools\demo_tamper_window.py` (about 10 minutes). It builds a case with a tamper window ready to show.
5. Run `.venv\Scripts\python tools\attack_demo.py` once to confirm all five attacks show "caught".
6. **Record a backup video** of the full demo (Win + Alt + R). If the live demo fails, play it.
7. Take screenshots of: the verdict page, the change view, the public check result, the tamper window, the audit log.

**On the day, 15 minutes before:**
1. Start the stack.
2. **Warm up the models:** run one staff verify and one public check. The first check after a start takes about 100 seconds (staff) and 3.5 minutes (public). Never let the panel wait for this.
3. Open tabs ready: the IO dashboard, a private window on `/check`, the Auditor's audit log.
4. Have these files ready in a folder:
   - `dataset_v3\base_docs\FIR-0038.pdf` (the original)
   - `dataset_v3\captures\photo_sim\FIR-0038\FIR-0038-ce452679d8_p1.jpg` and `_p2.jpg` (changed copy, photo)
   - `dataset_v3\captures\scan_sim\FIR-0038\FIR-0038-8bc99b3355.pdf` (honest copy, scan)
5. **Never run `docker compose down -v`.** It deletes all data.

## 19. The presentation flow (about 20 minutes)

| # | Section | Time | Show |
|---|---|---|---|
| 1 | The problem | 2 min | Slides |
| 2 | The idea: Legal Hash and the 4 verdicts | 3 min | Slides |
| 3 | Live demo: upload and verify | 5 min | App |
| 4 | Live demo: QR copy and public check | 2 min | App (and phone if ready) |
| 5 | Security and the insider | 3 min | App + attack demo |
| 6 | Results | 3 min | Slides |
| 7 | Limits, future, close | 2 min | Slides |

### Section 1: The problem (2 minutes)
**Slide:** a stored FIR and a phone photo of it, side by side. SHA-256 says "different".

**Say:**
- "Police store FIRs and statements digitally. Today they are protected with a hash like SHA-256."
- "But if you scan or photograph a document, the hash changes, even if nothing changed. In our tests, SHA-256 flagged 100% of honest copies."
- "And when it says 'different', it cannot say what changed, or if it matters."
- "Two more gaps: insiders with access can quietly edit records, and outsiders cannot check a paper copy without the original file."

### Section 2: The idea (3 minutes)
**Slides:** the F, N, V table (section 3 of this guide) and the four verdicts table (section 4).

**Say:**
- "We built the Legal Hash. Think of three experts checking every copy."
- "F, the fact checker: reads the 31 critical fields like FIR number, dates, law sections, and fingerprints each one exactly. One digit changed is always a change."
- "N, the story checker: an AI model we trained reads the narrative. It learned to ignore scanning noise but notice real wording changes. Next to it, simple rules catch a 'not' added or a word swapped."
- "V, the stamp checker: compares stamps and signatures."
- "Why not just AI? Because AI thinks 12 March and 13 March are almost the same. In a legal document, that digit is everything. So facts get exact rules, and AI handles only the flowing text."
- "The result is one of four answers: Identical, Equivalent, Tampered with Major or Minor severity, or Inconclusive when the system cannot read something clearly. It never guesses."

### Section 3: Live demo, upload and verify (5 minutes)

| Step | Do | Say |
|---|---|---|
| 1 | Sign in as **USR-IO-4491** (password + 6-digit code) | "Every account needs a password and a code from an authenticator app. There is no way to turn this off." |
| 2 | Open or create a case. Upload `FIR-0038.pdf` as an FIR | "On upload, the file is virus-scanned, hashed, encrypted with its own key, stored write-once, signed and timestamped." |
| 3 | Show the document page: SHA-256, lock mode, "retain until" date, seal | "This lock means nobody can change or delete the original, not even the admin." |
| 4 | Show the fields boxed on the page | "OCR read the page and found the critical fields. Each is boxed where it was found." |
| 5 | Verify the scan copy `FIR-0038-8bc99b3355.pdf` | "This is an honest scan. SHA-256 would call it tampered." Result: **Equivalent**. |
| 6 | Verify the two photos `..._p1.jpg` and `..._p2.jpg` | "This is a phone photo of a printout where one date was changed." Result: **Tampered (Major)**. |
| 7 | Click the change | "It says exactly what changed: date of report, 08-10-2025 became 09-10-2025, boxed on both pages." |
| 8 | (Optional) Make the forensic report | "One click gives a signed PDF report with the verdict, the changes, the hashes, the custody history and our known error rates." |

### Section 4: QR copy and public check (2 minutes)

| Step | Do | Say |
|---|---|---|
| 1 | Sign in as **USR-SHO-1002** (Supervisor). Issue a QR-sealed copy of FIR-0038. Download the PDF | "A Supervisor issues an official copy with a signed QR code." |
| 2 | In a private window, open `/check`. Upload the copy PDF | "Anyone, a lawyer or a citizen, can check it. No login." |
| 3 | Show the result: "This copy matches the sealed record." | "The public sees one fixed message. Never names, values or locations. Private case data stays private." |
| 4 | (Say, or show from screenshots) | "A forged QR gives 'This QR code is not valid.' A real QR stuck on a different document is also caught, because we check the content, not only the QR. 8 of 8 in our tests." |

Use the **PDF** of the copy for the live public check. Do not run a staff verify on the QR-sealed PDF (known limit: it reads the QR as a new stamp).

### Section 5: Security and the insider (3 minutes)

**Say:** "The most dangerous attacker is an insider. So we assumed even the admin could be bad."

| Show | Say |
|---|---|
| Sign in as **USR-ADM-0001**. Try to open a case document. Refused | "The admin manages accounts but cannot read evidence. And the attempt is logged." |
| Sign in as **USR-AUD-3004**. Open the audit log. Filter `access.denied` | "The Auditor sees the admin's attempt. The Auditor reads logs but cannot read documents either." |
| In the audit log, check one entry's proof | "Every action goes into a Merkle tree log, like Certificate Transparency. If anyone edits or deletes a log row, the checker finds it." |
| Open the prepared tamper window case | "When a change is found, the tamper window shows when it happened, between the last good check and the first bad one, and exactly who acted in that time." |
| Show the attack demo output (`analysis/attack_demo/run_output.txt`) or run one attack (`--only d`, it is quick) | "We ran five real attacks on the live system: a database edit, a file swap, the admin reading evidence, a model swap and a forged QR. All five were caught." |

Also mention, in one sentence each: two-person rule for risky actions, no delete anywhere, encryption with keys in a vault, OWASP ZAP scan with 0 High and 0 Medium findings, over 2,000 automated tests.

### Section 6: Results (3 minutes)
**Slide 1:** the comparison table (section 11.3).

**Say:**
- "We compared against six existing methods on the same test copies."
- "SHA-256 flags everything. The plain AI similarity flags 95% of honest copies. Fuzzy hashes are near chance."
- "Our Legal Hash caught 87% of changed copies, 89% of Major ones, and it says what changed. It found the right field 89% of the time."

**Slide 2:** the ablation table (section 11.4).
- "Each part adds something. Facts alone catch 68%. Adding the story model takes it to 84%, adding stamps to 87%."

**Slide 3:** honest error rates.
- "Here is our known error rate. On new test documents, about 30 in 100 honest copies raised a false alarm. On validation it was 11. The thresholds did not carry over fully to new documents, mostly on font and spacing changes in simulated photos."
- "That is why a Tampered verdict means 'an officer should look', not a finding. Every forensic report prints these error rates."
- "We report this number openly because a forensic tool must state its known error rate."

### Section 7: Limits, future and close (2 minutes)
**Say limits briefly:** simulated photos only (real phone set is future work), English only, pen marks not caught, about 10 seconds per page on a laptop CPU, demo-grade timestamp service and key vault.

**Future work:** real phone capture set, Hindi and other Indian languages (MuRIL already covers them), lower false alarms by re-tuning on more documents, GPU for speed, integration with CCTNS / e-Sakshya through our API, a contradiction check between witness statements.

**Close:**
> "Pramaan turns 'different or not' into 'what changed, how serious, when, and who'. It is a tamper-evident evidence system, designed in line with forensic standards, that protects evidence even from its own administrators. Thank you."

## 20. Questions the panel may ask (with simple answers)

**Q: Why not use blockchain?**
A: We need tamper evidence, not a shared currency. A Merkle transparency log (the method behind Certificate Transparency) gives the same "nobody can rewrite history" proof, with signed tree heads copied outside the system, without running a blockchain network.

**Q: Is the data real?**
A: No. Real FIRs cannot be used for privacy and legal reasons. We built a synthetic dataset: 230 documents, 19,680 labelled samples, reproducible from a seed.

**Q: Your false alarm rate is 30%. Is that usable?**
A: Not as an automatic judge, and we never use it that way. It is a triage tool: it tells an officer which copies to look at and exactly where. On validation it was 11%; the gap on new documents is the main thing to fix next with more data. Compared with SHA-256 (100%) and plain AI similarity (95%), it is far lower, and it also locates the change.

**Q: Why so many Inconclusive answers?**
A: By design. If a critical field cannot be read clearly, we say "could not verify" instead of guessing. A wrong "Equivalent" on a changed document would be much worse.

**Q: What if someone edits the database directly?**
A: We did exactly that in the attack demo. The transparency log checker reported `row_edited`. Stored files are write-once, and a changed file pointer is caught by the live hash and seal check.

**Q: What if the admin is corrupt?**
A: The admin cannot read evidence, cannot delete anything, cannot grant high roles alone (two-person rule), and cannot rewrite the log without detection.

**Q: Can someone fool the AI model?**
A: The model is only one of three parts. Facts are checked by exact rules, and "not" or word swaps by rules beside the model. Model files and thresholds are in a signed registry; a swapped file is refused. Homoglyph and zero-width tricks are flagged (tested: 0 missed).

**Q: Can its output be used as evidence in court?**
A: We make no legal claim. It is designed in line with ISO/IEC 27037, NIST SP 800-86 and BSA Section 63. The Section 63 output is a draft for officer review, not a certificate.

**Q: Why MuRIL?**
A: It was one of four candidates with licences that allow commercial use, and it was the encoder used in Phase 12. It is also trained on Indian languages, which helps when Hindi is added.

**Q: Why these tools (OpenBao, SeaweedFS, Valkey) instead of Vault, MinIO, Redis?**
A: Licences. Vault and Redis moved to licences that are not fully open; MinIO's community repository is archived. We checked every component's licence.

**Q: How fast is it?**
A: About 4 seconds per page for the Legal Hash and about 10 seconds with OCR, on a laptop CPU with no GPU.

**Q: How does a public user check without the original?**
A: The QR carries a signed reference to the stored fingerprint, not the document. The server compares the photo with that fingerprint and returns one fixed message.

**Q: Can it handle handwriting or Hindi?**
A: Not in version 1. Both are future work.

**Q: How is it different from existing document management systems?**
A: Existing systems store files and check exact hashes. Pramaan checks copies in any format, explains changes in terms of legal fields, links changes to who had access (tamper window), and gives a public check that leaks nothing.

## 21. Words to use and to avoid

The exact list of banned words is in `CLAUDE.md` (Honesty rules). Never use them, in slides or in speech.

| Avoid | Say instead |
|---|---|
| Any word claiming it can never be broken or is fully secure | tamper-evident |
| Any claim that its output is accepted in court or has legal force | designed to support officers; no legal claim |
| Any claim of certification or of meeting a standard | designed in line with |
| certificate (for Section 63) | draft for officer review |
| "detects all tampering" | "caught 87% of changed copies in our test, with a known error rate" |

## 22. If something goes wrong in the live demo

| Problem | Do |
|---|---|
| Check is taking very long | It is the first check (models loading). Say so, and switch to the backup video for that step |
| Result is Inconclusive instead of Tampered | Read the "could not verify" list aloud: "It could not read this field clearly, so it refused to guess." This is a feature |
| App will not start | Run `docker compose up -d --wait` again (it unseals the key vault). If still down, use the backup video and screenshots |
| Sign-in code rejected | Wait for the next code (30 seconds). Check the laptop clock is correct |
| Browser certificate warning | Advanced, then Continue to 127.0.0.1. It is a self-signed local certificate |

## 23. One-page summary card (keep this next to you)

- **What:** secure evidence system for FIRs, statements, charge sheets (SIH26190, MHA).
- **Core idea:** Legal Hash = F (exact facts) + N (AI story hash) + V (stamps), plus SHA-256.
- **Verdicts:** Identical, Equivalent, Tampered (Major/Minor), Inconclusive.
- **Security:** Lock (Argon2 + TOTP), Protect (AES-256-GCM + OpenBao), Seal (Ed25519 + RFC 3161 + write-once), Track (Merkle log), Verify.
- **Insider:** admin cannot read evidence, two-person rule, no delete.
- **Features:** QR-sealed copy + public check, tamper window, date checks, signed forensic report, Section 63 draft.
- **Data:** 230 synthetic documents, 19,680 samples.
- **Test results:** 87.3% changed caught, 89.4% Major, 30.1% false alarm, 89.4% field located. SHA-256: 100% false alarm. Plain AI: 94.9% false alarm.
- **Attacks:** 5 of 5 caught live. ZAP: 0 High, 0 Medium. 2,039 tests passed.
- **Limits:** simulated photos only, English only, false alarms on new documents, pen marks missed, ~10 s per page.
