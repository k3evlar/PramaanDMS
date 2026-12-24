# Document 1: Pramaan DMS Project Handbook

**What this is:** the complete explanation of the project, from start to end. Read it if you know nothing about Pramaan. When you finish, you should be able to explain every part of it: what it is, what each feature does, why it is useful, how it works inside, and how to use it.

**The three documents:**
1. **This handbook:** what the project is and how every part works.
2. `2_WORKFLOW_AND_DEMO_GUIDE.md`: the complete workflow, and how to run the live demo click by click.
3. `3_PRESENTATION_PLAN.md`: the order in which to present to the panel, slide by slide, with what to say.

**Where the facts come from:** every number here comes from the project's own measured results (`docs/RESULTS.md`, `PROGRESS.md`, `docs/MODEL_CARD.md`). Nothing is estimated.

---

## Contents

1. Pramaan in one page
2. The problem it solves
3. Basic ideas you need first (a short primer)
4. Who uses it: the six roles
5. The core idea: the Legal Hash
6. Every feature: what, why, how it works, how to use it
7. The security design
8. The architecture: how the system is built
9. The data and the AI models
10. The results: what was measured
11. Research contributions
12. Known limits (say these openly)
13. What is left and future work
14. Glossary
15. Where to find things in the repository

---

## 1. Pramaan in one page

**Pramaan** means "proof". It is a secure system for storing and checking police documents: **FIRs, witness statements and charge sheets**.

**Its main job:** someone shows you a copy of a police document (a printout, a scan or a phone photo). Pramaan compares it with the original stored at intake and tells you:

| Question | Pramaan's answer |
|---|---|
| Is this copy honest? | **Identical** (same file) or **Equivalent** (same content, only the format differs) |
| Was something changed? | **Tampered**, with **Major** or **Minor** severity |
| What exactly changed? | A list: "Date of report: original 08-10-2025, copy 09-10-2025", with a red box on both pages |
| Can it be sure? | If a key field could not be read clearly, it says **Inconclusive** and does not guess |
| When did the change happen, and who had access? | The **tamper window** |

**Around this job it builds a full secure evidence store:**
- sign-in with a password and a 6-digit code;
- encryption of every file;
- write-once storage, so nobody can delete or overwrite an original;
- a digital seal and timestamp on every upload;
- a log of every action that cannot be secretly rewritten;
- strong protection against insiders: even the system admin cannot read evidence.

| Item | Value |
|---|---|
| Built for | Smart India Hackathon problem **SIH26190**, Ministry of Home Affairs: "Secure Digital Document Management System for Legal and Investigation Documents" |
| Built as | Final-year capstone, BE AI and ML, BMSIT&M Bengaluru. For an industry panel and a research paper |
| Domain | Digital forensics and cybersecurity, with applied AI |
| Status | 27 of 28 build phases done. Phase 28 (paper, report, final clean-up) is left |
| Size | One FastAPI backend, one background worker, a React web app, 8 services in Docker. 2,039 automated Python tests passed |

**The one-line pitch:**
> "A hash can tell you a copy is different. Pramaan tells you whether the difference matters, what changed, and when and who."

---

## 2. The problem it solves

### 2.1 How documents are protected today

Digital documents are usually protected with a **cryptographic hash** such as SHA-256. A hash is a short "fingerprint" of a file. Change one byte of the file and the fingerprint changes completely.

Now imagine an FIR stored on a police server. Later, a printed copy turns up in court. Someone photographs it to check it.

| What happened to the copy | What SHA-256 says | The truth |
|---|---|---|
| Nothing. The same file | Same | Same |
| Printed, then photographed. Nothing changed | **Different** | Same content |
| Re-typed in a different font. Nothing changed | **Different** | Same content |
| The date of report changed from 08 to 09 | **Different** | **Changed** |

### 2.2 The four gaps

1. **Too strict.** Any scan, reprint or photo gives a new fingerprint, so honest copies look "tampered". In our test, SHA-256 called **100% of honest copies** different.
2. **Says nothing useful.** It only says "different". Not *what* changed, not *where*, not whether it matters.
3. **Insiders.** A person with access (an officer, a clerk, an admin) can quietly change a record. Most systems trust their own admins fully.
4. **Outside checking.** A court clerk, a lawyer or a citizen cannot easily check a paper copy without being given the original file.

### 2.3 Why it matters

- FIRs and statements decide arrests, bail and trials. One changed date or name can change a case.
- Under the Bharatiya Sakshya Adhiniyam (BSA) 2023, **Section 63** deals with certificates for electronic records, which include hash values. Officers need a reliable, explainable way to show a record was not changed.
- Copies move between police stations, courts and lawyers on paper and as photos all the time. Exact-byte checks cannot follow them.

### 2.4 Pramaan's answer, in one table

| Gap | What Pramaan does |
|---|---|
| Too strict | The **Legal Hash** ignores harmless changes (scan, photo, font, spacing) |
| Says nothing useful | It names **what** changed, **where** on the page, and **how serious** it is |
| Insiders | Admin cannot read evidence, two-person rule, no delete, a log that shows any rewrite |
| Outside checking | A **QR-sealed copy** that anyone can check on a public page, which shows one safe message |

---

## 3. Basic ideas you need first (a short primer)

Read this once. Every feature uses some of these ideas.

| Idea | Plain meaning | Everyday comparison |
|---|---|---|
| **Hash (SHA-256)** | A fixed-length fingerprint of a file. One byte changed gives a totally different hash | A person's fingerprint |
| **HMAC** | A hash that also uses a secret key. Without the key, nobody can make it or guess what was hashed | A fingerprint only the police lab can take |
| **OCR** | Optical Character Recognition: reading text out of an image | A person reading a photo aloud |
| **Normalization** | Writing every value in one standard form, so "12/03/2026" and "12 March 2026" look the same | Converting all prices to rupees before comparing |
| **Learned (AI) hash** | An AI model turns text into a short code. Similar wording gives similar codes | Two summaries of the same story sound alike |
| **Perceptual hash (pHash)** | A fingerprint of how an image *looks*, so a slightly brighter photo gives a similar hash | Recognising a face in a different light |
| **Digital signature (Ed25519)** | Proves who made a record and that it has not changed since | A wax seal on a letter |
| **Trusted timestamp (RFC 3161)** | A signed statement from a time service: "this data existed at this time" | A post office date stamp |
| **Encryption (AES-256-GCM)** | Turns data into unreadable bytes. Only the key opens it. GCM also detects changes | A locked safe that also shows if someone forced it |
| **Merkle tree** | A tree of hashes. Change any entry and the top hash (the root) changes | A sealed register where tearing out a page breaks the seal |
| **Write-once storage (Object Lock)** | Storage that refuses to delete or overwrite a file until a set date | A bank locker with a time lock |
| **TOTP** | The 6-digit code from an authenticator app that changes every 30 seconds | A one-time password on your phone |

---

## 4. Who uses it: the six roles

| Role | Demo account | Can do | Cannot do |
|---|---|---|---|
| **Investigating Officer (IO)** | `USR-IO-4491` | Create cases, add members, upload documents, read text, verify copies, ask for a QR-sealed copy, place a legal hold, make reports and Section 63 drafts | Issue a QR-sealed copy alone, approve risky actions |
| **Supervisor (SHO)** | `USR-SHO-1002` | Everything an IO does in their cases, plus approve requests and **issue QR-sealed copies** | Create a case (an IO creates it and adds the Supervisor), approve their own request |
| **Court Clerk** | `USR-CLK-8821` | Verify copies, see the change list and reports of their cases | Upload, issue copies, make Section 63 drafts |
| **Auditor** | `USR-AUD-3004` | Read the custody log and the transparency log of all cases, run the log checker, check proofs, read tamper windows | Read any document content |
| **System Admin** | `USR-ADM-0001` | Manage accounts: unlock, disable, enable, ask for role changes; see service health | **Read any evidence**, join a case, grant high roles alone |
| **Public (no sign-in)** | none | Use the public check page only | See any name, value, page or case detail |

**Two rules that apply to everyone:**
- **Case membership.** You only see cases you are a member of. The IO who creates a case becomes its first member and adds others. A member is always added with their real account role.
- **Deny by default.** Every request is checked for role and case membership. Every refusal is written to the log as `access.denied`.

The demo passwords and TOTP secrets are in `data/demo_accounts.txt` on the laptop. This file is never committed to git.

**A naming note:** the app calls the Supervisor "Station House Officer" in the menu, the top bar and Settings, and "Supervisor" on the dashboard and case pages. It is the same role. The demo people in the "Add a member" list are: "Insp. K. Rao" (IO, `USR-IO-4491`), "SHO M. Patel" (Supervisor, `USR-SHO-1002`), "A. Mehta" (Court Clerk, `USR-CLK-8821`) and "R. Nair" (Auditor, `USR-AUD-3004`).

---

## 5. The core idea: the Legal Hash

### 5.1 The big idea

The Legal Hash is a new kind of fingerprint for legal documents. It **ignores harmless changes** and **catches real content changes, and explains them**.

Think of **three experts** checking each copy, each looking at something different:

| Part | Nickname | Looks at | How | Catches |
|---|---|---|---|---|
| **F** | The fact checker | 31 critical fields (FIR number, dates, names, places, law sections, amounts, officer ID and so on), plus the dates, names, numbers and sections inside the story text | Reads each value, normalizes it, makes an exact keyed fingerprint (HMAC-SHA-256) | Any change to a key fact, even one digit |
| **N** | The story checker | The free-text narrative ("what happened") | A trained AI model (MuRIL) turns each 3-sentence window into a 256-bit code. Two simple rules sit beside it | Wording changes, a "not" added or removed, words swapped, sentences added or removed |
| **V** | The stamp checker | Stamps and signatures | Finds the ink regions, lines the copy up with the original, compares perceptual hashes | Stamps or signatures removed, swapped or added |

Plus **S**, plain SHA-256 of the exact bytes. If the copy is the very same file, the answer is **Identical** at once.

### 5.2 Why three parts and not just AI?

An AI model is "smooth" by design. It thinks "12/03/2026" and "13/03/2026" are almost the same. In a legal document, that one digit can be the most important change in the whole page.

So:
- **exact facts** are checked by **exact rules** (F);
- only the **flowing text** is checked by **AI** (N);
- **images** (stamps, signatures) are checked by **image methods** (V).

Each part covers the others' weak spots. The results prove it: F alone caught 68% of changed test copies; F plus N caught 84%; all three caught 87% (section 10.4).

### 5.3 The verdicts

| Verdict | Meaning | Example |
|---|---|---|
| **Identical** | The same file (same SHA-256) | The original PDF uploaded again |
| **Equivalent (Format)** | Same content. Only the capture or format differs | A phone photo of an unchanged printout |
| **Tampered: Major** | A serious content change | The date of report changed |
| **Tampered: Minor** | A smaller content change | A comma changed in the narrative |
| **Inconclusive** | No clear change found, but a critical field could not be read clearly. Sent to a person | A blurry photo where the FIR number is unreadable |
| **Not supported** | A redacted (blacked-out) copy. Not handled in version 1 | A copy with a victim's name blacked out |

**What makes a change Major:** a critical field changed; a date, name, number or section inside the story changed; a negation flip ("did" became "did not"); a page added, removed or reordered; a stamp or signature changed; a pen mark over a critical field.

**What makes a change Minor:** wording or punctuation changed; the order of names changed; a non-critical field (like the complainant's address) changed; a pen mark outside the critical fields.

**Three important rules** (`docs/TAMPERING_DEFINITION.md` has 51 worked examples):
1. **A reworded statement with the "same meaning" is Tampered, not Equivalent.** In a legal document, the exact words matter.
2. **A clear edit always wins over an unreadable field.** Blur cannot be used to hide an edit.
3. **The verdict is advice for an officer.** It is never a legal ruling.

### 5.4 The pipeline, step by step

When a copy is checked, it goes through these steps (`LEGAL_HASH_SPEC.md`):

```
Copy (PDF, scan or phone photo)
  1. SHA-256 of the exact bytes        same as the original? -> "Identical", stop
  2. Clean the image                   straighten, fix perspective, remove noise, split pages
  3. OCR                               words, their boxes on the page, a confidence for each
  4. Redaction check                   blacked-out areas? -> "Not supported", stop
  5. Find the critical fields          label rules first, then an AI tagger fills gaps
  6. Normalize every value             one standard form for each value
  7. F: fingerprint each field         HMAC-SHA-256 with a secret key from the vault
  8. N: hash the narrative             a 256-bit code for every 3-sentence window
  9. V: hash stamps and signatures     a perceptual hash for each ink region
 10. Compare with the stored original  list of changes -> verdict and severity
```

The original goes through the same steps once, at upload. Its fingerprints are stored (encrypted). A check then only processes the copy.

### 5.5 OCR: reading the text

- **Engine:** PP-OCRv5 mobile (the PaddleOCR models, run through RapidOCR).
- **Why this engine:** it won a benchmark on our own dataset (`docs/OCR_BENCHMARK.md`): 0.966 against Tesseract's 0.942 on the selection measure.
- **Each word** comes with its box on the page and a confidence score.
- **Low-confidence words are never called "changed".** They go to the "could not verify" list. This is why the system says Inconclusive instead of guessing.

### 5.6 The 31 critical fields

Defined in `docs/CRITICAL_FIELDS.md`. The main ones:

| Group | Fields |
|---|---|
| Identity of the case | FIR number with year, police station, district, charge sheet number and date, court name |
| When and where | Date and time of report, date and time of incident, place of incident, date of statement, date of seizure |
| People | Complainant, father's or husband's name, accused names (with father's name and age), victims, witnesses |
| Law | Law sections cited (BNS, BNSS, BSA, IPC and others) |
| Property | Amounts, property items, exhibit IDs, vehicle numbers |
| Contact | Phone numbers |
| Officer | Officer name, rank and ID |
| Evidence trail | Chain of custody entries (holder and date) |
| Not critical | Complainant address (a change is Minor) |

**Narrative entities:** the dates, times, names, amounts, vehicle numbers and law sections *inside* the story text are fingerprinted exactly too, like fields. So "on 12 March" changed to "on 13 March" in the story is caught by F as a Major change.

### 5.7 Normalization: how harmless changes disappear

The same value can be written many ways. Normalization turns every way into one standard form:

| Written as | Becomes |
|---|---|
| "12/03/2026", "12-03-2026", "12 March 2026", "12th Mar 2026" | `2026-03-12` |
| "2:30 PM", "14.30 hrs" | `14:30` |
| "Rs 5,00,000/-", "500000", "5 lakh" | `500000` |
| "u/s 303(2) BNS", "Section 303 (2) of BNS" | `BNS:303(2)` |
| "FIR No. 0142/2026" | `142/2026` |
| "+91 10879 32910" | `1087932910` |
| "Shri R. Kumar", "R KUMAR" | the same name (titles and capitals removed for matching) |
| "Sub-Inspector", "SI" | `SUB_INSPECTOR` |

**Lists:** law sections are compared as a set (order does not matter; a section added or removed is Major). Names are compared as a group; a change of order is Minor.

**Tricks are flagged, never silently fixed:**
- **Homoglyphs:** a letter from another alphabet that looks the same (a Cyrillic "а" inside a Latin word).
- **Zero-width characters:** invisible characters hidden inside a value.

On 1,860 format-only changes ("equivalence traps"), the rules produced **0 false changes**.

### 5.8 F: the field fingerprints

```
F = HMAC-SHA-256( secret key , field_name : normalized_value )
```

- **Why HMAC and not plain SHA-256?** Dates and numbers are short and easy to guess. With a plain hash, someone could try every date and find the value. With a secret key, they cannot.
- **The key** lives in the key vault (OpenBao), never in code.
- **Test:** a one-character change to a field was caught **1,175 of 1,175** times (Phase 7).

### 5.9 N: the narrative hash (the AI part)

**The model:**
- **Base:** MuRIL (Google, Apache-2.0 licence), a language model trained on Indian languages and English.
- **Added layer:** a small layer that turns MuRIL's output into 256 bits.
- **Trained by us** on a laptop CPU in about 2.4 hours (8,628 seconds). Shipped as an ONNX file. Its SHA-256 is checked before every load.

**How it was trained (triplet learning):** the model sees three texts at a time:

| Text | What it is | What the model learns |
|---|---|---|
| Anchor | The clean original 3-sentence window | |
| Positive | The same text after OCR noise from a scan or photo | "Pull these close together" |
| Negative | The same text with a real wording edit | "Push these apart" |

So the model learns to **ignore OCR noise** but **react to real edits**.

**Placeholders:** dates, names and numbers are replaced by tags like `<DATE>` before the model sees the text. F already checks them exactly.

**Threshold:** a window is "changed" if more than **13 of its 256 bits** differ. This was chosen on the validation set only.

**Two simple rules sit beside the model,** so a model miss cannot hide these edits:
- **Negation check:** counts "not", "never", "no" and similar words in each matching sentence. A different count is a **Major** change.
- **Word-swap check:** a real English word replaced by another real word. OCR mistakes almost always create non-words, so a real-word swap is almost always a real edit.

**Result on validation:** caught 74 of 80 narrative edits (0.925) with 2 false alarms in 159 honest copies (0.013). Plain MuRIL similarity without our training caught only 59 of 80 (0.738).

### 5.10 The field tagger (the second AI model)

- A MuRIL model that tags each OCR word as part of a field value or not.
- **Rules always come first.** The tagger only fills a field the rules missed.
- If the tagger disagrees with the rules, the rule value is kept, but it is marked low confidence. Then the field goes to "could not verify" instead of being guessed.
- **Gain is small:** field accuracy 0.9753 to 0.9777 overall, mostly on photos (0.9393 to 0.9464).

### 5.11 V: stamps and signatures

1. Find the coloured ink regions (stamps and signatures) on the original.
2. Line the copy up with the original (ORB features and RANSAC, standard computer vision).
3. Find each region on the copy and compare: how much ink is left, a 64-bit perceptual hash, how much the shapes overlap, and for round stamps the ring pattern.
4. New ink outside the known regions means a stamp or mark was added.

**Validation results:** stamp removed 24 of 24, court stamp added 24 of 24, signature swapped 21 of 21, stamp swapped only 7 of 21. **Pen marks are not caught** (0 of 90): honest copies show as much stray ink as a thin pen note.

### 5.12 The verdict logic

```
if SHA-256 matches the original:     Identical
if the copy is redacted:             Not supported
changes    = field changes + story changes + negation flips
             + stamp or signature changes + page changes
unreadable = critical fields read with low confidence
if there are changes:                Tampered (Major or Minor), plus the "could not verify" list
else if there are unreadable fields: Inconclusive
else:                                Equivalent
```

**Repeatability:** every verdict stores the model version, OCR version, rules version, thresholds and code version. Running the same check again gives the same answer. The app has a **Run again** button that shows this.

**Model integrity:** the model files and thresholds are listed in a **signed registry** (`app/legalhash/model_registry.json` and its signature). If anyone swaps a model file or edits a threshold, the system refuses to run.

### 5.13 A worked example

- **Stored original:** FIR-0038, date of report **08-10-2025**.
- **The copy:** a printout where the date was changed to **09-10-2025**, photographed on a phone (two page photos).
- **What happens:**
  1. SHA-256 differs, so continue.
  2. The photos are cleaned and straightened.
  3. OCR reads both pages.
  4. No redaction found.
  5. The "date of report" field is found and normalized to `2025-10-09`.
  6. Its HMAC differs from the stored one.
- **Verdict:** **Tampered (Major)**.
- **Change list:** "Date of report: original 08-10-2025, copy 09-10-2025", with a red box on the same spot on both page images.

---

## 6. Every feature: what, why, how it works, how to use it

Each feature below has four parts:
- **What:** what it is.
- **Why:** why it is useful.
- **How it works:** what happens inside.
- **How to use:** who uses it and where it is in the app.

The exact click-by-click steps for the demo are in Document 2.

### 6.1 Sign-in with two-factor codes

- **What:** every account needs a password and a 6-digit code from an authenticator app.
- **Why:** a stolen password alone is not enough to get in.
- **How it works:**
  - Passwords are stored with **Argon2id**, a slow, memory-hard hashing method that resists cracking.
  - The code is **TOTP**. It changes every 30 seconds, and each code works only once.
  - Two-factor sign-in cannot be switched off.
  - The first sign-in sets up the authenticator app and gives **backup codes**.
  - **5 wrong tries lock the account for 15 minutes.**
  - A session ends after **15 idle minutes** or **8 hours**.
  - The 5,000 most common passwords are refused.
  - Every sign-in step is a custody event.
- **How to use:** open `https://127.0.0.1:8443`, enter the user name and password, then the code.
  - The code comes from the authenticator app. On the laptop you can also run `.venv\Scripts\python tools\demo_code.py USR-IO-4491`.
  - If an account is locked: `docker compose exec api python -m app.auth.cli unlock USR-IO-4491`.

### 6.2 Cases and members

- **What:** a case groups the documents of one investigation. Only members of the case can see it.
- **Why:** an officer of one case cannot browse another case. This is "need to know".
- **How it works:**
  - An IO creates the case and becomes its first member. The case gets a number like `PRM-2026-XXXXXXXX`.
  - Members are added with their real account role. Adding a Clerk as an IO is refused.
  - An Admin can never be a member.
- **How to use:** as the IO, open **Cases**, type a title in "New case title" and press **Create case**. The case page opens.
  - In the **Members** panel, choose a person in "Add a member" and press **Add to case**.
  - Add "SHO M. Patel (Supervisor)", which is `USR-SHO-1002`, so they can issue QR copies and approve requests for this case.
  - Add "A. Mehta (Court Clerk)", which is `USR-CLK-8821`, so they can verify copies.

### 6.3 Upload (evidence intake)

- **What:** an IO or Supervisor uploads an original document (FIR, statement or charge sheet) into a case.
- **Why:** this is the moment the "truth" is fixed. Everything later is compared with this.
- **How it works:** a series of steps happens in order:
  1. The file type is checked by its real first bytes (not by its name), plus its size and page count.
  2. PDF bombs and malformed files are refused with a plain message.
  3. **ClamAV** scans it for viruses. An infected file goes to an encrypted quarantine.
  4. The **SHA-256** of the exact bytes is taken.
  5. The file is **encrypted** with its own new key.
  6. It is stored in **write-once storage** for 10 years.
  7. A **signed intake record** is made (the seal), and a **timestamp** is requested.
  8. A custody event "document uploaded" is logged.
  9. A background job starts **reading** the document (OCR and the Legal Hash of the original).
- **How to use:** as the IO, press **Upload a document** on the case page (or **Upload** in the menu).
  - Fill in "Case", "Document type", "Title" (filled from the file name) and "Original file".
  - Press **Upload and read**.
  - Files can be PDF, PNG, JPEG or TIFF, up to 25 MB and 30 pages.
  - Use the matching type:
    - `FIR-...` files are "First Information Report (FIR)";
    - `STM-...` files are "Witness statement";
    - `CS-...` files are "Charge sheet (final report)".

### 6.4 Write-once storage and encryption

- **What:** originals are stored so they cannot be changed or deleted, and every file is encrypted.
- **Why:** a stolen disk reveals nothing, and an insider cannot quietly replace a file.
- **How it works:**
  - **Storage:** SeaweedFS with **S3 Object Lock in COMPLIANCE mode**. Until the "retain until" date (10 years ahead), a delete or a lock change is refused, even for the admin.
  - **Envelope encryption:** each file gets its own AES-256-GCM key. That key is wrapped (encrypted) by a master key that never leaves the **OpenBao** key vault.
  - **The database is encrypted too:** OCR text, fields and fingerprints are encrypted the same way. A search of the database dump for a place name in the FIR finds nothing.
  - **Key rotation:** rotating the master key needs two people (section 6.18).
  - **Logging:** every use of a key is logged.
- **How to use:** nothing to do. On the document page you see the badge "Write-once · COMPLIANCE lock until <date>".

### 6.5 Seal and timestamp

- **What:** every uploaded version gets a digital signature and a trusted timestamp.
- **Why:** it proves *what* was received and *when*, and anyone can check that proof later, even offline.
- **How it works:**
  - **The intake record** holds IDs, the file's SHA-256, its size, the uploader, the time and the storage location. It holds no document content.
  - **The signature:** the record is signed with **Ed25519**, using a key inside OpenBao.
  - **The timestamp:** the worker asks a time service for an **RFC 3161** timestamp. In this build it is a **local test time service, not a trusted authority**, and the screen says so.
  - **If the time service is down,** the upload still works and the seal shows "Timestamp pending" until the service is back.
- **How to use:** on the document page, the **Seal** box shows "Sealed", "Signature checked: OK (Ed25519, key version N)" and the timestamp.
  - To check it offline: `tools/verify_seal.py` (Document 2 has the steps).

### 6.6 Reading the document (OCR and fields)

- **What:** the worker reads the text of each page and finds the critical fields.
- **Why:** it makes the stored fingerprint of the original, and it lets the officer see the fields that will be checked.
- **How it works:** the image is cleaned, OCR reads the words, the label rules find the fields, and the tagger fills gaps. Then:
  - the values are normalized;
  - F, N and V are computed;
  - everything is stored encrypted.
- **How to use:** reading starts by itself after **Upload and read**. If it did not start, press **Read the document** on the document page.
  - When it is done, the page says "Read with [engine] · [n] words · [n] fields and [n] narrative entities fingerprinted."
  - On the left is the page preview with coloured boxes. On the right is "Critical fields": each value with a "Check: n%" badge and any flags (for example "Look-alike character"). Click a field to see its box on the page.
  - The first read after a start is slower while the models load.

### 6.7 Verify a copy (staff check)

- **What:** an IO, Supervisor or Court Clerk of the case uploads a copy (PDF, scan or phone photos) and checks it against the stored original.
- **Why:** this is the heart of the project. It tells an honest copy from an edited one and explains the difference.
- **How it works:** the copy goes through the Legal Hash pipeline (section 5.4) and is compared with the stored fingerprint of the chosen version. Then:
  - the result is stored with all versions of the models and rules;
  - it becomes a custody event and a "checkpoint" for the tamper window.
- **How to use:** press **Verify a copy** on the document page, or open **Verify Document** in the menu and choose the case and the document.
  - Under "2. The copy", press **Choose files** (one PDF, or one photo per page in page order), or **Take a photo of a page** on a phone.
  - Press **Check the copy**. The result page opens and shows "Reading the copy and comparing it with the original." It takes about 12 to 30 seconds.
  - The first check after a start takes about 100 seconds while the models load.

### 6.8 The result page and the change view

- **What:** the page that shows the verdict and every change.
- **Why:** an officer sees in seconds what changed and where, instead of reading both documents line by line.
- **How it works:**
  - **The verdict** is shown with its severity.
  - **The change list** gives the field name, the original value and the copy's value.
  - **Clicking a change** shows the original and the copy side by side, with a box on the same spot on both pages.
  - **The "could not verify" list** names each unreadable field and gives the reason.
- **How to use:**
  - The change list is called **"What differs"**. Each row has a badge: "Major change", "Minor change" or "Could not verify".
  - Click a row (or a box) to find it on both pages. Red boxes are clear changes; amber dashed boxes could not be verified.
  - Press **Run again**. A row appears with "Same result as the first run".
  - Open "What was compared, and with which versions" to see both SHA-256 values and the versions used.
  - Press **Forensic report** to make the signed PDF (section 6.13).

### 6.9 QR-sealed copy

- **What:** an official copy of a stored document, as a PDF with a **signed QR code** and a copy ID like `QC-XXXX-XXXX` in the bottom right margin.
- **Why:** anyone who receives the paper can later check it on the public page, without being given the original file.
- **How it works:**
  - **Who issues:** only a Supervisor of the case can issue a copy. An IO can ask for one, with a reason.
  - **Live check first:** before issuing, the server checks that the stored original still matches its hash and seal. If not, no copy is made (409 `original_check_failed`), and this is logged.
  - **What the QR holds:** a signed reference to the sealed record, not the document text.
  - **Logging:** every request, decline, issue and download is a custody event.
- **How to use:**
  - **IO:** on the document page, under "QR-sealed copies", ask a Supervisor for a copy, with a reason.
  - **Supervisor:** issue it (or decline the request), then download the PDF.
  - **Court Clerk:** can see the list and download, but has no Issue button.

### 6.10 Public check page

- **What:** a page anyone can open without signing in: `https://127.0.0.1:8443/check`.
- **Why:** a lawyer, a court or a citizen can check a paper copy without seeing any private case data.
- **How it works:**
  1. The person uploads a photo of each page (with the QR in view) or the copy's PDF.
  2. The server reads the QR and checks its signature.
  3. It finds the sealed record and runs the Legal Hash on the photo.
  4. It returns **one fixed message**, for example:
     - "This copy matches the sealed record." (green)
     - "A critical field was changed." (red)
     - "A minor change was found compared with the sealed record." (amber)
     - "We could not check this copy. Please take a clearer photo of the whole page."
     - "This QR code is not valid." (red)
     - "No QR code was found on this page."
     - "The check is not available just now. Please try again later."
  5. It **never** shows a name, a value, a page number, a case number or where the change is.
  6. The uploaded photo is **deleted** when the check ends. It is never stored as evidence.
  7. The address of the person is logged only as a short keyed hash.
  8. **Rate limit:** from the sixth check within a minute from one address, the answer is "Too many checks from this address".
- **Attacks it handles:**
  - **A forged QR** gives "This QR code is not valid."
  - **A real QR stuck on a different page** (replay) is caught, because the content is compared, not only the QR. It was caught 8 of 8 times.
- **What staff see:** members of the case see each public check under the copy on the document page. "Full change list" opens the full result: the field, the page and the box.
- **How to use:** open `/check`. Press **Take a photo** (on a phone) or **Choose photos or a PDF**, then press **Check this copy**. The page says "Checking the copy. This takes up to a minute." The result shows the message and "Copy ID QC-...". Press **Check another copy** to start again.
  - The first public check after a start can take about 3.5 minutes while the models load, so warm it up before a demo.

### 6.11 Tamper window

- **What:** when a change is found, the system shows *when* it could have happened and *who* acted in that time.
- **Why:** it narrows the suspects from "everyone who ever touched the file" to "these people, in this time".
- **How it works:**
  1. **Checkpoints:** Pramaan records a checkpoint at every staff check, public check, copy issue and download, plus an **hourly re-check** of stored originals.
  2. **The window:** when a check finds a change, the window runs from the **last check that found the document unchanged** to the **first check that found it changed**.
  3. **The people:** the panel lists everyone who acted in that time, and each event.
  4. **Proof:** each event has a proof from the transparency log ("Entry N is in the tree of size M, and its head is signed").
  5. **No earlier good check:** if there is none, the window starts when the version was sealed.
  6. **Per-copy windows:** a window can also be shown for one QR-sealed copy only.
- **How to use:** on the document page, open the **Tamper window** panel.
  - To show one copy's window, choose that copy in "Show the window for".
  - Press **Check log proof** on an event.
  - Auditors can read any window. Admins cannot.
  - A ready-made demo: `.venv\Scripts\python tools\demo_tamper_window.py` (about 10 minutes). It builds a new case where a copy was found changed.

### 6.12 Date checks (backdating)

- **What:** simple rules that look for dates that cannot be right. They are shown as advice for the officer.
- **Why:** backdating a document (making it look older than it is) is a known kind of fraud.
- **How it works:**

| Rule | What it checks |
|---|---|
| L1, L2 (law dates) | BNS, BNSS and BSA came into force on 1 July 2024. A document dated earlier that cites BNS sections is suspicious |
| T1 to T4 (timeline) | For example, an incident dated after the report, or a statement dated before its FIR |
| S1 (seal time) | The document's own date compared with when it was actually sealed |

  - **Measured:** on 230 clean documents, there were **0 false flags**.
  - Flags **never change a verdict** and **never appear on the public page**.
- **How to use:** on the document page, open the **Date checks** panel. It lists flags in plain words, or says "No date problems found", and lists the checks it could not make.
  - The demo FIR shows one low S1 flag, because the dataset FIR is dated 2024 but was sealed in 2026.

### 6.13 Forensic report

- **What:** a signed PDF for one finished check.
- **Why:** an officer can hand a complete, checkable record of the check to a supervisor or a court.
- **How it works:** the PDF contains:
  - the verdict;
  - each change with its old and new value;
  - the "could not verify" list;
  - the hashes of the original and the copy;
  - the seal and timestamp;
  - the custody history;
  - the tool and model versions and the thresholds;
  - the date checks;
  - the **known error rates**, with a limits paragraph.

  Every page is marked "Restricted: contains case content", with the report ID and "Page n of N". The PDF's SHA-256 goes into a manifest, and the manifest is signed (Ed25519). Before a report is made, the stored original must pass its hash and seal check. Each check gets one report: asking again opens the same report. There is a limit of 30 new reports per person per hour.
- **How to use:** press **Forensic report** next to a checked copy, or on the result page.
  - **Check signature** asks the server to recompute the hash and check the signature.
  - **Offline check:** `tools/verify_report.py` with the PDF, its JSON and the public keys. If one byte of the PDF is changed, the check fails.
  - Who can use it: the IO, Supervisor and Court Clerk of the case. Auditors and Admins are refused.

### 6.14 Section 63 draft

- **What:** a PDF draft of the BSA Section 63 certificate for one version of a document.
- **Why:** it saves the officer time by filling in the facts the system already holds.
- **How it works:**
  - **What it fills in:** only the facts the system stores (hash, IDs, times, seal facts), plus a "Hash report" page.
  - **What it leaves blank:** every declaration, name, designation, signature and place is a blank line for the officer.
  - **The marking:** every page says **"DRAFT FOR OFFICER REVIEW. NOT A CERTIFICATE."**
  - It is signed and checkable like the forensic report.
- **How to use:** as the IO or Supervisor, press **Section 63 draft** on the version. A Court Clerk has no such button.

### 6.15 Custody timeline

- **What:** the history of one document: every upload, view, check, download, refusal and approval, with who, when and why.
- **Why:** this is the chain of custody, a basic forensic need.
- **How it works:** every action writes a custody event. Events never hold document content. The custody tables are append-only for the app (it cannot edit or delete rows). Every event goes into the transparency log.
- **How to use:** on the document page, open the **Custody** section. It lists events with labels, times, users and a log number. Auditors can read the timeline of any document.

### 6.16 Transparency log and the Audit log screen

- **What:** all custody events go into a **Merkle tree log** (RFC 6962, the same method as Certificate Transparency for web certificates).
- **Why:** nobody can secretly edit or delete history, not even someone with direct database access. Any change is detected.
- **How it works:**
  - **The tree:** every event becomes a leaf in the tree. The root is signed regularly; this is a **signed tree head**.
  - **Two kinds of proof:**
    - an **inclusion proof** shows that one event is in the log;
    - a **consistency proof** shows that the log only grew and nothing was rewritten.
  - **The checker** compares every database row with what was logged. It reports `row_edited` or `row_deleted`.
  - **Outside copies:** a signed tree head is exported daily to `data/sth_exports`, outside the database.
  - **Offline checks:** `tools/verify_ledger.py` checks proofs without trusting the server.
- **How to use** (as the Auditor), open **Audit log**:
  - filter the custody events (for example by `access.denied`);
  - read the tree heads and alerts;
  - press **Run a check** to run the log checker now;
  - in the **Check one entry** panel, type an entry number and press **Check the proof**. The proof is checked in your browser.
- **Detection, not prevention:** someone with full database access *can* edit a row. The log makes sure it is **found**.

### 6.17 Legal hold and archive

- **What:**
  - A **legal hold** stops a document from being archived while a case is open.
  - **Archive** marks a document as closed. It is not a delete.
- **Why:** evidence must not disappear while it is needed.
- **How it works:**
  - **Placing a hold:** one IO or Supervisor of the case, with a reason.
  - **Releasing a hold:** needs a second person (two-person rule).
  - **Archiving:** also needs a second person, and is refused while a hold is active.
  - **After archiving:** the document still opens and verifies, but a new version cannot be added.
  - **No delete:** there is no delete route for evidence anywhere. DELETE, PUT and PATCH requests answer 404 or 405.
- **How to use:** on the document page, in the **Custody** section, type a reason (at least 10 characters), then press:
  - **Place legal hold**;
  - **Ask to release the hold** (when a hold is active); or
  - **Ask to archive** (when there is no hold).

  A Supervisor of the case then approves the request in **Approvals**, and the person who asked presses **Carry out**. An archived document cannot be un-archived in this version.

### 6.18 Approvals (the two-person rule)

- **What:** risky actions need one person to ask and a **different** person to approve.
- **Why:** no single insider can do serious damage alone.
- **How it works:**

| Action | Who asks | Who approves |
|---|---|---|
| Grant the Supervisor or Admin role | Admin | a different Supervisor or Admin |
| Reset a lost password or phone | Admin | a different Supervisor or Admin |
| Rotate a key (master key or seal key) | Admin | a different Supervisor or Admin |
| Release a legal hold | IO or Supervisor of the case | a different Supervisor of the case |
| Archive a document | IO or Supervisor of the case | a different Supervisor of the case |

  - Nobody approves their own request.
  - Nobody decides a request about their own account.
  - The person who asked carries it out, once, within 24 hours.
  - A password reset gives a temporary password in two halves, one per person. The user must change it at first sign-in.
  - Every step is a custody event.
- **How to use:** open **Approvals**. You see your requests and the ones you may decide, with Approve, Reject, Withdraw and Carry out. The screen says why you cannot approve your own request.

### 6.19 Accounts (Admin screen)

- **What:** the Admin manages accounts.
- **Why:** someone must run the system, but running it must not mean reading evidence.
- **How it works:**
  - The Admin can unlock, disable and enable accounts, and set the IO, Clerk or Auditor role.
  - Granting Supervisor or Admin needs an approval.
  - The Admin never sees password hashes, TOTP secrets or backup codes.
  - A role change does not change case membership.
  - The Admin also sees service health.
- **How to use:** sign in as `USR-ADM-0001` and open **Accounts**.

### 6.20 Role dashboards

Each role lands on its own dashboard with its real data:

| Role | Dashboard shows |
|---|---|
| IO | My cases, recent uploads and checks |
| Supervisor | Approvals waiting, QR copy requests (with Issue and Decline), recent Tampered checks |
| Court Clerk | Check a copy, recent checks |
| Auditor | The latest tree head, alerts |
| Admin | Accounts, service health |

### 6.21 Settings

- Change your password (the current password is needed).
- See your signed-in sessions and end another one (the password is asked again).
- Renew backup codes (a code from the app is needed).
- **Sign out on all devices** (account menu, top right).

### 6.22 Model integrity (signed registry)

- **What:** the list of model files, their SHA-256 hashes and the thresholds is signed.
- **Why:** an attacker could swap the AI model or raise a threshold so that edits are missed.
- **How it works:** before loading, the worker checks the registry signature and the hash of every model file. On any mismatch it refuses: "does not match the signed registry".
- **How to use:** nothing to do. The attack demo (attack D) shows it.

### 6.23 Application hardening

- **HTTPS only**, with modern TLS (old TLS 1.1 is refused) and security headers (Content Security Policy, HSTS and others).
- **CSRF protection** and secure session cookies.
- **Rate limits** on sign-in, uploads, reports and the public check.
- **No caching** of sensitive pages. Signing out clears the browser's stored data.
- **Logs hide secrets.**
- **File checks:** virus scan, real file type, PDF bomb protection.

All of this was built against the **OWASP ASVS Level 2** checklist (253 items tracked, 158 done) and a **STRIDE threat model** with 59 threats (`docs/THREAT_MODEL.md`).

---

## 7. The security design

### 7.1 The five layers

| Layer | Purpose | How |
|---|---|---|
| **1. Lock** | Only real staff get in, and see only their cases | Argon2id, TOTP, lockout, session limits, role and case checks on every route |
| **2. Protect** | Stolen data reveals nothing | AES-256-GCM per file, keys wrapped by a master key in OpenBao, encrypted database fields |
| **3. Seal** | Prove what was received and when | SHA-256, Ed25519 signature, RFC 3161 timestamp, write-once storage |
| **4. Track** | Nobody can secretly rewrite history | Custody events in a Merkle tree log with signed, exported tree heads |
| **5. Verify and investigate** | Check copies and find out what happened | Legal Hash, QR copies, tamper window, date checks, reports |

### 7.2 Insider protection (the top threat)

The threat model treats the insider as the most dangerous attacker. So:
- **The Admin cannot read evidence.** Every attempt is refused and logged.
- **The Auditor reads logs but not content.**
- **Two-person rule** for every risky action.
- **No delete** anywhere. Archive is blocked by a legal hold.
- **Write-once storage** refuses deletes even with the app's own storage credentials.
- **The log does not depend on trusting the admin.** Tree heads are signed and copied outside.
- **Live checks:** before a copy or report is made, the stored original is re-checked against its seal.

### 7.3 What is prevented and what is detected

Be precise about this in front of the panel:

| Attack | Prevented or detected |
|---|---|
| Admin opens evidence | **Prevented** (403) and logged |
| Delete or overwrite a locked original | **Prevented** by Object Lock |
| Swap the AI model or change a threshold | **Prevented**: the worker refuses to run |
| Forged QR code | **Prevented**: "This QR code is not valid." |
| Someone with direct database access edits a log row | **Detected** by the log checker (`row_edited`) |
| Someone writes new bytes and points the database at them | **Detected** by the live hash and seal check (409), and by the hourly re-check |

### 7.4 Standards it was designed in line with

ISO/IEC 27037 (handling digital evidence), NIST SP 800-86 (forensics in incident response), OWASP ASVS Level 2, RFC 6962 (transparency logs), RFC 3161 (timestamps) and BSA 2023 Section 63. These are design references only: no certification or legal standing is claimed.

---

## 8. The architecture: how the system is built

### 8.1 The big picture

A **modular monolith**: one FastAPI backend with clear modules, plus one background worker. Everything runs with Docker Compose.

```
                    Browser / phone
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
                          +----------------------+  log sequencing, hourly re-check
                                     |
                                    tsa  (RFC 3161 timestamps, local test service)
```

Only the frontend port (8443, plus 8080 which redirects to HTTPS) is published. Every other service is on an internal network.

### 8.2 The services

| Service | Job |
|---|---|
| frontend | React + TypeScript app, served by nginx over HTTPS |
| api | FastAPI backend: every route and rule |
| worker | Celery background jobs: OCR, Legal Hash, reports, log sequencing, hourly re-check |
| postgres | Database (PostgreSQL 16) |
| seaweedfs | File storage with S3 Object Lock (write-once) |
| valkey | Job queue |
| openbao | Key vault: master keys, signing keys, the HMAC key |
| clamav | Virus scanner |
| tsa | Local timestamp service (a test authority) |
| migrate, storage-init, openbao-init | Short start-up jobs |

### 8.3 Backend modules (`app/`)

| Module | Does |
|---|---|
| `auth` | Sign-in, TOTP, sessions, lockout |
| `access` | Roles, case access, two-person approvals |
| `cases` | Cases and members |
| `evidence` | Upload, storage, encryption, legal hold, archive |
| `crypto` | Key management with OpenBao, hashing |
| `seal` | Intake seal and timestamps |
| `ledger` | Merkle transparency log, proofs, exports, checker |
| `custody` | Custody log search and timelines |
| `legalhash` | Image cleaning, OCR, fields, normalization, F, N, V, verdict, signed registry |
| `verify` | Verify API, QR copies, public check |
| `investigate` | Tamper window, date checks |
| `reports` | Forensic PDF, Section 63 draft, report signing |
| `admin` | Account management (no evidence access) |

`ml/` holds the dataset generator, training code and evaluation code. `tools/` holds the demo, attack and offline-check scripts. `frontend/` holds the web app.

### 8.4 Main data flows

**Upload:**
```
file -> type and size check -> virus scan -> SHA-256 -> encrypt with a new key
     -> write-once storage -> signed intake record -> timestamp -> custody event
     -> background job: OCR + Legal Hash of the original -> stored fingerprint -> custody event
```

**Staff verify:**
```
copy -> SHA-256 compare -> Legal Hash on the copy -> compare with the stored fingerprint
     -> verdict + change list -> stored with all versions -> custody event (a checkpoint)
```

**Public check:**
```
photo or PDF -> read QR -> check its signature -> find the sealed record
     -> Legal Hash on the photo -> one fixed message -> custody event (a checkpoint) -> photo deleted
```

### 8.5 Technology stack and why each was chosen

| Area | Choice | Why |
|---|---|---|
| Backend | Python, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Same language as the ML code, automatic API docs (OpenAPI) |
| Database | PostgreSQL 16 | Reliable; append-only grants for log tables |
| Storage | SeaweedFS (S3 API with Object Lock) | Write-once originals. MinIO not used: its community repository is archived |
| Queue | Valkey + Celery | Background jobs. Valkey instead of Redis because of Redis's licence change |
| Keys | OpenBao | Same API as HashiCorp Vault, with an open licence (Vault moved to the Business Source License) |
| OCR | PP-OCRv5 via RapidOCR | Won our benchmark. Surya was excluded: its model weights restrict commercial use |
| AI | PyTorch for training, ONNX Runtime for running, MuRIL | All licences allow commercial use |
| Images | OpenCV, imagehash | Alignment and perceptual hashes |
| Crypto | `cryptography`, `argon2-cffi`, `pyotp` | Well-known libraries. No home-made crypto |
| PDFs | ReportLab | Reports and Section 63 drafts |
| Frontend | React, TypeScript, Vite, Tailwind | Fast, works on phones |
| CI | pytest, Bandit, Semgrep, pip-audit, npm audit, gitleaks | One script (`tools/ci.py`) runs them all |

Every library and model is listed with its licence in `docs/LICENCES.md`. There are no non-commercial licences.

---

## 9. The data and the AI models

### 9.1 The dataset: FIR-Tamper v3

Real police documents cannot be used (privacy and law), so the project built its own **synthetic** dataset. All names, places and case details are invented.

| Item | Value |
|---|---|
| Original documents | 230: 92 FIRs, 69 witness statements, 69 charge sheets |
| Versions (changed and honest) | 6,560 |
| Samples (each version as a digital PDF, a simulated scan and a simulated phone photo) | 19,680 |
| Splits | train 140, val 30, test 30, test_unseen 30 (a different template family) |
| Reproducible | The same seed rebuilds byte-identical files. Every split has a recorded SHA-256 |

**What the copies contain:**
- **Changed copies:**
  - field edits (date, name, amount, section);
  - narrative edits (word swap, negation, sentence added or removed);
  - page changes;
  - stamp and signature changes;
  - pen marks.
- **Honest copies ("equivalence traps"):** number and date formats, separators, titles, reflowed layout, fonts, spacing.
- **Others:** blurred copies (should be Inconclusive), redacted copies (should be Not supported).

Labels are checked by a validator that encodes every tampering rule.

**Honest note:** a real phone capture set (400 photos of printed pages) was planned but **cut** (decision D218). Every "scan" and "photo" result is from **software-simulated** captures.

### 9.2 The models

| Model | Job | Base | Size | Trained on |
|---|---|---|---|---|
| OCR (PP-OCRv5 mobile) | Read text from page images | PaddleOCR models | small | Pre-trained, not retrained |
| Narrative hash | 256-bit code per 3-sentence window | MuRIL base + a 768-to-256 layer | about 905 MB (ONNX) | Train split only: 1,503 clean windows, 13,020 noisy reads, 3,807 real-edit windows |
| Field tagger | Tag OCR words as field values | MuRIL base + a 65-tag layer | about 905 MB (ONNX) | Train split only: 2,099 pages, 372,182 words |

Both trained models were trained on a laptop CPU (Intel Core i5-12450H, no GPU). Details: `docs/MODEL_CARD.md`.

---

## 10. The results: what was measured

### 10.1 How the testing was done (why the numbers are fair)

- Thresholds were chosen **only** on the validation set.
- The test set was run **once**, at a frozen code commit (`e05bb28`), with the thresholds read from the signed registry. **Nothing was re-tuned after seeing test results.**
- **Test sample:**
  - 6 test documents (2 FIRs, 2 charge sheets, 2 statements);
  - every version of each, in 3 captures (digital PDF, simulated scan, simulated photo);
  - in total, **330 changed copies** and **156 honest copies**.

### 10.2 Headline results (full Legal Hash F+N+V)

| Measure | Validation | **Test** |
|---|---|---|
| Changed copies caught | 0.846 | **0.873** (288 of 330) |
| Major changes caught | 0.864 | **0.894** (252 of 282) |
| Minor changes caught | 0.767 | **0.750** (36 of 48) |
| False alarm on honest copies | 0.109 | **0.301** (47 of 156) |
| Inconclusive on honest copies | 0.372 | **0.237** (37 of 156) |
| Changed field correctly located | 0.915 | **0.894** (244 of 273) |

**In plain words:**
- **Catching changes:** on new test documents, it caught about **87 in 100** changed copies, and about **89 in 100** serious ones.
- **False alarms:** about **30 in 100** honest copies were wrongly flagged. On validation it was 11 in 100. This is a real gap, not noise: the thresholds chosen on 6 validation documents did not carry over fully to 6 new ones. It was worst on font and spacing changes in simulated scans and photos.

**By capture (test):**

| Capture | Changed caught | False alarm |
|---|---|---|
| Digital PDF | 0.855 | 0.146 |
| Simulated scan | 0.900 | 0.315 |
| Simulated photo | 0.864 | 0.426 |

### 10.3 Compared with existing methods (test set)

| Method | Changed caught | False alarm on honest copies | What it means |
|---|---|---|---|
| SHA-256 | 1.000 | **1.000** | Flags every copy, honest or not |
| ssdeep (fuzzy hash) | 0.000 | 0.000 | Cannot compare a photo with a PDF at all |
| TLSH (fuzzy hash) | 0.458 | 0.359 | Close to guessing |
| pHash (whole page) | 0.188 | 0.154 | Misses most changes |
| OCR text diff | 0.461 | 0.449 | One misread word counts like one changed digit |
| MuRIL similarity (plain AI) | 0.994 | **0.949** | Flags almost everything |
| **Legal Hash (F+N+V)** | **0.873** | **0.301** | Best balance, and it says what changed and where |

On validation, no baseline could separate changed from honest copies: every AUC was between 0.40 and 0.53, where 0.50 is a coin toss.

### 10.4 What each part adds (ablation, test)

| Parts used | Changed caught | Minor caught | False alarm |
|---|---|---|---|
| F only | 0.682 | 0.250 | 0.147 |
| N only | 0.312 | 0.708 | 0.154 |
| V only | 0.061 | 0.042 | 0.038 |
| F + N | 0.842 | 0.750 | 0.282 |
| F + V | 0.724 | 0.271 | 0.186 |
| **F + N + V** | **0.873** | **0.750** | **0.301** |

**How to read it:**
- **F** is the backbone for Major changes.
- **N** is what catches Minor wording changes: Minor caught goes from 0.25 to 0.75 when N is added.
- **V** adds the stamp and signature changes.
- Each part adds catches, and each adds some false alarms.

### 10.5 Adversarial tests

| Attack | Cases | Caught | Flagged (Inconclusive or a warning) | Missed |
|---|---|---|---|---|
| Homoglyph in a critical field | 30 | 12 | 18 | 0 |
| Zero-width character in a value | 30 | 0 | 30 (flagged by design) | 0 |
| One digit painted over on the page image | 10 | 5 | 5 | 0 |
| QR replay on a different page | 8 | 8 | 0 | 0 |
| One dark pixel near a value | 6 | 0 | 0 | 6 (by design: no character changed) |

### 10.6 Attack demo on the live system (4 December 2026)

`tools/attack_demo.py` runs five real attacks on the running system. **All five were caught.**

| Attack | Result |
|---|---|
| A. Edit a custody log row directly in the database | The log checker reported `row_edited` |
| B. Delete or overwrite a stored original, then point the database at fake bytes | Delete refused by Object Lock; the live hash and seal check refused to issue a copy (409) |
| C. The Admin tries to open evidence | Refused (403) three times; three `access.denied` events logged |
| D. Swap the AI model file, or raise a threshold | Refused: "does not match the signed registry" |
| E. Forged QR code | "This QR code is not valid." |

### 10.7 Security scans and tests

- **OWASP ZAP** (a passive baseline scan and an API scan, without sign-in): **0 High, 0 Medium**, 2 Low findings.
- **Automated tests:** 2,039 Python tests passed (21 skipped, they need Docker test services), plus the frontend tests.
- **CI** also runs Bandit, Semgrep, pip-audit, npm audit and gitleaks.
- **Access matrix:** every API route is sent as every role, and each cell of the table is checked (`docs/ACCESS_MATRIX.md`).

### 10.8 Speed

| Measure | Value |
|---|---|
| Legal Hash only, per page | about **4.0 s** (laptop CPU, no GPU) |
| With OCR, per page | about **10.6 s** |
| First check after a start | about **100 s** (staff) and about **3.5 min** (public), while the models load |

---

## 11. Research contributions

The building blocks (SHA-256, HMAC, Ed25519, Merkle trees, MuRIL, triplet loss, perceptual hashing) all exist already. What is new is how they are defined, combined and applied to legal documents (`docs/NOVELTY.md`):

| # | Contribution | In one line |
|---|---|---|
| C1 | A legal tampering definition | Four verdicts that separate format changes from content changes, with Major and Minor, "reworded is Tampered", and "a clear edit beats an unreadable field" |
| C2 | The hybrid Legal Hash | Exact keyed fingerprints for facts, a learned binary hash for the story, perceptual hashes for stamps, and a result that says which part changed and where |
| C3 | The FIR-Tamper dataset | Synthetic English FIRs, statements and charge sheets with labelled changes and equivalence traps |
| C4 | Tamper window detection | Linking check results to a transparency log to show when a change happened and who had access |
| C5 | A benchmark with published error rates | Against six existing methods, on a test set used once |

**Research questions:**
- **RQ1:** Can the Legal Hash separate format changes from content changes better than existing methods? (Section 10.3)
- **RQ2:** Does a trained binary narrative hash catch small wording edits while ignoring OCR noise, and what does each part add? (Sections 5.9 and 10.4)
- **RQ3:** Can linking checks to a transparency log narrow when a change happened and who had access? (Section 6.11; shown correct in scripted scenarios)

---

## 12. Known limits (say these openly)

1. **False alarms on new documents:** about 30 in 100 honest test copies were flagged (11 in 100 on validation). A Tampered verdict means "an officer should look", not "someone changed it".
2. **No real phone photos were measured.** All scan and photo results are software-simulated.
3. **Many Inconclusive answers:** about a quarter of honest test copies. This is by design: when unsure, the system says so.
4. **Pen marks are not caught** by the visual check. Stamp swaps are caught only 7 of 21 times.
5. **English only,** typed or printed. No Hindi, no handwriting, no redacted copies.
6. **A staff check of a QR-sealed PDF** reads the QR block as a new stamp and says Tampered. Use the public check page for QR-sealed copies.
7. **A phone-like photo of an unchanged QR-sealed copy** gave "We could not check this copy" on the stack. The PDF of the copy matches. This is under review.
8. **Speed:** about 10 seconds per page with OCR on a laptop CPU. The first check after a start is slow.
9. **Demo-grade infrastructure:**
   - the timestamp service is a local test authority;
   - OpenBao stands in for a hardware security module;
   - there is no link to real police systems (CCTNS, e-Sakshya, ICJS), though the API is ready for such systems to call.
10. **No signed-in or active ZAP scan** was run.
11. **Not tried on a real phone by a person yet.**
12. **Small UI gaps:**
    - The Ctrl+K search box in the top bar searches built-in sample data, not the server. Do not use it in the demo.
    - The "Add a member" list offers only the demo people, not every account on the server.
13. **No legal standing is claimed.** It is designed in line with the standards in section 7.4. It gives no legal ruling and claims no certification.

---

## 13. What is left and future work

**Phase 28 (the last phase):**
- the research paper draft and the project report;
- `docs/LIMITATIONS.md` and a user guide;
- final demo data;
- a backup and restore test, and a clean install on a fresh machine.

The real-phone demo runs are still open for the owner. The optional stretch phase (Phase S, a contradiction check between statements) was not started.

**Future work (good answers to "what next?"):**
- A real phone capture set, to measure real photos.
- Lower false alarms: re-tune on more documents and templates.
- Hindi and other Indian languages (MuRIL already covers them).
- Handwriting and redacted copies.
- A GPU or a smaller model for speed.
- A link to CCTNS, e-Sakshya and ICJS through the existing API.
- A contradiction check between witness statements.
- A real hardware security module and a trusted timestamp authority.

---

## 14. Glossary

| Term | Simple meaning |
|---|---|
| Ablation | Switching parts off one at a time to see what each adds |
| AES-256-GCM | Strong standard encryption that also detects changes to the encrypted data |
| Argon2id | A slow, memory-hard password hashing method that resists cracking |
| ASVS | OWASP Application Security Verification Standard: a checklist of web security requirements |
| AUC | A score of how well a method separates two groups. 0.5 is a coin toss, 1.0 is perfect |
| BNS, BNSS, BSA | The new Indian criminal laws (replacing IPC, CrPC and the Evidence Act), in force from 1 July 2024 |
| Checkpoint | A recorded check of a document, used to build the tamper window |
| Consistency proof | Proof that the log only grew and nothing was rewritten |
| Custody event | One record of an action: who, what, when, why |
| Ed25519 | A fast, modern digital signature method |
| Envelope encryption | Each file has its own key, and that key is encrypted by a master key |
| False alarm | An honest copy wrongly called changed |
| Hamming distance | How many bits differ between two codes |
| HMAC | A hash that also uses a secret key |
| Homoglyph | A letter from another alphabet that looks the same as a Latin letter |
| IDOR | A bug where changing an ID in a web address shows someone else's data. Tested on every case route |
| Inclusion proof | Proof that one event is in the log |
| Merkle tree | A tree of hashes; changing any entry changes the root |
| MuRIL | A language model by Google trained on Indian languages and English |
| Normalization | Writing every value in one standard form |
| Object Lock (COMPLIANCE) | Storage setting that makes a file impossible to change or delete until a date |
| OCR | Reading text from an image |
| ONNX | A standard file format for running trained AI models |
| Perceptual hash (pHash) | A fingerprint of how an image looks |
| RBAC | Role-based access control |
| Recall (catch rate) | The share of changed copies that were caught |
| RFC 3161 | The standard for trusted timestamps |
| RFC 6962 | The standard for Certificate Transparency logs (Merkle tree logs) |
| Signed tree head (STH) | The signed root of the Merkle tree at one moment |
| STRIDE | A threat checklist: Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege |
| TOTP | The 6-digit code from an authenticator app |
| Triplet loss | Training that pulls similar examples together and pushes different ones apart |
| Zero-width character | An invisible character that can hide inside text |

---

## 15. Where to find things in the repository

| You want | Look at |
|---|---|
| The idea in one place | `PROJECT_BRIEF.md` |
| How the Legal Hash works | `LEGAL_HASH_SPEC.md` |
| The verdict rules with 51 examples | `docs/TAMPERING_DEFINITION.md` |
| The 31 critical fields and normalization rules | `docs/CRITICAL_FIELDS.md` |
| All results | `docs/RESULTS.md` (section 7 is the final test) |
| The AI models | `docs/MODEL_CARD.md` |
| Who can do what, route by route | `docs/ACCESS_MATRIX.md` |
| Security threats | `docs/THREAT_MODEL.md`, `SECURITY_FORENSICS.md` |
| Keys and encryption | `docs/KEY_MANAGEMENT.md` |
| Transparency log | `docs/TRANSPARENCY_LOG.md` |
| The attack demo | `docs/ATTACK_DEMO.md` |
| How to test every feature by hand | `docs/TESTING_GUIDE.md` |
| Every decision and why | `DECISIONS.md` (227 decisions) |
| What was built in each phase | `PROGRESS.md` |
| Diagrams (architecture, DFD, sequence, state) | `docs/cca/diagrams/` |
| Screenshots of every role's screens | `analysis/phase26/` |
