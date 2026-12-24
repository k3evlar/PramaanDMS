# Document 2: The Complete Workflow and the Live Demo Guide

**What this is:**
- **Part A** explains the complete workflow of Pramaan: how a document moves through the system from upload to archive, who does what at each step, and what the system does behind the scenes.
- **Part B** is the live demo, click by click: what to prepare, what to press, what you should see, and what to do if something goes wrong.

Read Document 1 (`1_PROJECT_HANDBOOK.md`) first if you do not yet know what each feature is. Document 3 (`3_PRESENTATION_PLAN.md`) tells you where the demo fits in your talk and what to say.

**Button names:** every button and heading in quotes or **bold** below is the exact text on the screen.

---

# PART A: THE COMPLETE WORKFLOW

## A1. The life of a document in one picture

```
 SET UP           1. Admin creates accounts. Each person sets up the authenticator app
                         |
 OPEN A CASE      2. IO creates a case and adds members (Supervisor, Court Clerk)
                         |
 INTAKE           3. IO uploads the original FIR / statement / charge sheet
                         |   checks, virus scan, SHA-256, encryption, write-once storage
                         |
 SEAL             4. Signed intake record + timestamp
                         |
 READ             5. Worker reads the text (OCR), finds fields, makes the Legal Hash
                         |
            +------------+-------------+
            |                          |
 CHECK      6. Staff verify a copy     7. Supervisor issues a QR-sealed copy
            |   (IO / Supervisor /      |        |
            |    Court Clerk)           |  8. Anyone checks the paper on /check
            |                          |
            +------------+-------------+
                         |   every check is a checkpoint
                         |
 INVESTIGATE      9. A change is found -> tamper window (when, who) + date checks
                         |
 REPORT          10. Forensic report (signed PDF) and Section 63 draft
                         |
 OVERSEE         11. Auditor reads the custody log, runs the log checker, checks proofs
                         |
 KEEP            12. Legal hold while needed. Archive with two people. Never deleted
```

Underneath every step, two things always happen:
- **Access check:** the role and case membership are checked. A refusal is logged as `access.denied`.
- **Custody event:** the action is written to the custody log and then to the Merkle transparency log.

---

## A2. The workflow stage by stage

Each stage below lists who acts, what they do, what the system does, and what is recorded.

### Stage 1: Accounts and sign-in

| | |
|---|---|
| **Who** | Admin (accounts), every user (sign-in) |
| **They do** | The Admin creates accounts (with the admin tool) and manages them on the **Accounts** screen. Each user signs in with a password and a 6-digit code |
| **The system does** | Checks the password (Argon2id) and the TOTP code; at the first sign-in it sets up the authenticator app and shows 10 backup codes; locks the account after 5 wrong tries; ends idle sessions after 15 minutes |
| **Recorded** | Every sign-in step (`auth.` events), every lock and unlock |

Granting the Supervisor or Admin role, or resetting a lost password or phone, needs a second person (Stage 12, two-person rule).

### Stage 2: Open a case

| | |
|---|---|
| **Who** | Investigating Officer |
| **They do** | Create a case with a title, then add members: a Supervisor and, when needed, a Court Clerk |
| **The system does** | Makes a case number like `PRM-2026-XXXXXXXX`; makes the IO the first member; refuses a member added with the wrong role; never lets an Admin join |
| **Recorded** | Case created, member added |

From now on, only members see this case.

### Stage 3: Intake (upload the original)

| | |
|---|---|
| **Who** | IO or Supervisor of the case |
| **They do** | Choose the case, the document type and the file, then press **Upload and read** |
| **The system does** | See the steps below |
| **Recorded** | "Document uploaded", the storage lock, every later view |

What the system does at intake, in order:
1. Checks the real file type from its first bytes, the size (up to 25 MB) and the page count (up to 30).
2. Refuses PDF bombs and broken files with a plain message.
3. Scans for viruses with ClamAV. An infected file goes to an encrypted quarantine.
4. Takes the SHA-256 of the exact bytes.
5. Encrypts the file with its own new AES-256-GCM key, wrapped by the master key in OpenBao.
6. Stores it write-once (Object Lock, COMPLIANCE mode, 10 years).
7. Starts the seal (Stage 4) and the reading (Stage 5).

A correction is never an edit. It is a **new version** with a reason. The old version stays.

### Stage 4: Seal

| | |
|---|---|
| **Who** | The system, automatically |
| **The system does** | Builds the intake record (IDs, SHA-256, size, uploader, time, storage place; no content), signs it with Ed25519 inside OpenBao, and asks the time service for an RFC 3161 timestamp |
| **You see** | The **Seal** box: "Sealed", "Signature checked: OK (Ed25519, key version N)", then "Time-stamped ..." |
| **If the time service is down** | "Timestamp pending". It is tried again by itself |

### Stage 5: Read (make the Legal Hash of the original)

| | |
|---|---|
| **Who** | The background worker, automatically |
| **The system does** | Cleans each page image, runs OCR, finds the 31 critical fields (rules first, then the tagger), normalizes the values, computes F (HMAC per field and per narrative entity), N (256-bit code per narrative window) and V (perceptual hashes of stamps and signatures), and stores them encrypted |
| **You see** | "Read with ... fields and ... narrative entities fingerprinted", the page with boxes, and the "Critical fields" list |
| **Why it matters** | A copy can only be checked once the original has been read. Before that, the page says "A copy can be checked once the original has been read." |

### Stage 6: Staff verification of a copy

| | |
|---|---|
| **Who** | IO, Supervisor or Court Clerk of the case |
| **They do** | Press **Verify a copy**, add the copy (one PDF, or one photo per page), press **Check the copy** |
| **The system does** | Stores the copy write-once with the case (so the check can be run again on the same bytes), runs the Legal Hash pipeline on it, compares it with the stored fingerprint, and saves the verdict with every version number |
| **You see** | The verdict, the "What differs" list, the boxed pages side by side, the "could not verify" reasons |
| **Recorded** | A custody event, and a **checkpoint** for the tamper window |

### Stage 7: Issue a QR-sealed copy

| | |
|---|---|
| **Who** | The IO asks; a Supervisor of the case issues |
| **They do** | IO: "Ask a Supervisor for a copy of version N" with a reason. Supervisor: **Issue** (or **Decline**) on the request, or issue directly |
| **The system does** | First checks that the stored original still matches its hash and seal (if not, no copy is made and this is logged). Then builds a PDF from the sealed original with a signed QR code and a copy ID `QC-XXXX-XXXX` in the bottom right margin |
| **Recorded** | `qr_copy.requested`, `qr_copy.issued` or `qr_copy.declined`, `qr_copy.downloaded`; issue and download are also checkpoints |

### Stage 8: Public check of a paper copy

| | |
|---|---|
| **Who** | Anyone, with no account: a lawyer, a court, a citizen |
| **They do** | Open `/check`, photograph each page with the QR in view (or upload the copy PDF), press **Check this copy** |
| **The system does** | Reads the QR, checks its signature, finds the sealed record it names, runs the Legal Hash on the photos, and returns one fixed message. Deletes the photos when the check ends |
| **They see** | One message only, such as "This copy matches the sealed record." or "A critical field was changed.", and the copy ID |
| **Staff see** | Under the copy on the document page: "Public page said: ..." and a **Full change list** link to the full result |
| **Recorded** | `public.verified` with the outcome and a short keyed hash of the address (no address, no file name). It is also a checkpoint |

### Stage 9: Investigate a change

When any check finds a change:

| Tool | Where | What it gives |
|---|---|---|
| **Tamper window** | Document page | The time between the last check that found the document unchanged and the first that found a change; the people who acted in that time; each event with a log proof |
| **Date checks** | Document page | Dates that cannot be right: before the new laws (L1, L2), out of order in the timeline (T1 to T4), or against the seal time (S1). Advice only |
| **Custody timeline** | Document page | Every action on the document |
| **Periodic re-check** | Worker, every hour | Re-checks stored originals against their seals, which adds more checkpoints and narrows the window |

### Stage 10: Report

| | |
|---|---|
| **Who** | IO, Supervisor or Court Clerk (forensic report); IO or Supervisor (Section 63 draft) |
| **They do** | Press **Forensic report** next to a checked copy, or **Section 63 draft** for a version |
| **The system does** | Checks the stored original against its seal first, builds the PDF, signs a manifest with the PDF's SHA-256, and stores it write-once |
| **Then** | **Download PDF**, **Check signature** (server check), or `tools/verify_report.py` (offline check) |
| **Recorded** | `report.generated`, `report.downloaded`, or `report.refused` if the original failed its check |

### Stage 11: Oversight

| | |
|---|---|
| **Who** | Auditor |
| **They do** | Open **Audit log**: filter custody events (for example `access.denied`), read signed tree heads and alerts, press **Run a check**, check one entry's proof |
| **The system does** | The checker compares every custody row with the transparency log and reports `row_edited` or `row_deleted`. A signed tree head is exported daily to `data/sth_exports` |
| **The Auditor never sees** | Document content |

### Stage 12: Keep, hold and archive

| Action | How | Needs a second person? |
|---|---|---|
| Place a legal hold | IO or Supervisor, on the document page, with a reason | No |
| Release a legal hold | Ask on the document page; a different Supervisor approves in **Approvals**; the asker presses **Carry out** | Yes |
| Archive | Ask on the document page (refused while a hold is active); approved and carried out as above | Yes |
| Delete | **Does not exist.** No route deletes evidence | |
| Rotate a key | Admin asks in **Approvals**; a different Supervisor or Admin approves | Yes |

---

## A3. The workflow for each role

### Investigating Officer (`USR-IO-4491`, "Insp. K. Rao")
1. Sign in. The dashboard shows "My cases", "Recent uploads", "Recent checks" and "QR-sealed copy requests".
2. **Cases**: create a case and add the Supervisor and the Court Clerk.
3. **Upload**: upload the original. It is read automatically.
4. On the document page: check the seal, the fields and the date checks.
5. **Verify a copy** when a copy turns up. Read the result. Make a **Forensic report**.
6. Ask a Supervisor for a QR-sealed copy when one must go out.
7. Place a legal hold when the case needs it.
8. Make a **Section 63 draft** for officer review.

### Supervisor (`USR-SHO-1002`, "SHO M. Patel")
1. The dashboard shows "Approvals waiting for you", "QR-sealed copy requests" with **Issue** and **Decline**, and "Recent Tampered checks in my cases".
2. Issue QR-sealed copies (only this role can).
3. Approve or reject hold releases and archives in **Approvals**.
4. Can also do everything an IO does in their cases, except create a case.

### Court Clerk (`USR-CLK-8821`, "A. Mehta")
1. The dashboard shows "Check a copy" and "Recent checks".
2. Verifies copies that reach the court and reads the change list.
3. Makes and downloads forensic reports. No uploads, no Section 63 drafts, no copy issuing.

### Auditor (`USR-AUD-3004`, "R. Nair")
1. The dashboard shows the latest signed tree head and the alerts.
2. **Audit log**: search events, run the log checker, check proofs.
3. Can read the custody timeline and the tamper window of any document. Never document content.

### Admin (`USR-ADM-0001`)
1. The dashboard shows accounts and service health.
2. **Accounts**: unlock, disable, enable, change roles (Supervisor and Admin need approval).
3. **Approvals**: asks for role grants, resets and key rotations.
4. Cannot open any case or document. Every attempt is refused and logged.

### Public (no account)
1. Opens `/check` on a phone or computer.
2. Photographs the paper copy and gets one message.

---

## A4. Behind the scenes: the four main flows

### Flow 1: Upload

```
Browser --HTTPS--> nginx --> api
  api: check type, size, pages -> ClamAV scan -> SHA-256
  api: new data key (AES-256-GCM), wrapped by OpenBao -> encrypt
  api: write to SeaweedFS (Object Lock, COMPLIANCE, 10 years)
  api: custody event "document uploaded"  ---> transparency log (sequenced by the worker)
  api: queue jobs on Valkey
worker: sign the intake record (OpenBao, Ed25519) -> ask the TSA for a timestamp
worker: clean pages -> OCR -> fields -> normalize -> F, N, V -> store encrypted
```

### Flow 2: Staff verification

```
Browser -> api: copy files -> checks and virus scan -> store the copy write-once -> queue
worker: SHA-256 equal to the original?  yes -> Identical
worker: clean -> OCR -> redaction check -> fields -> normalize -> F, N, V of the copy
worker: compare with the stored fingerprint -> change list -> verdict and severity
worker: save the result with model, OCR, rules, threshold and code versions
api:    custody event + checkpoint
Browser: polls every 2 seconds, then shows the result
```

### Flow 3: QR-sealed copy and public check

```
Supervisor -> api: issue copy
  api: live check: stored bytes still match the hash and the seal? no -> 409, logged
  api: build the PDF from the sealed original + signed QR + copy ID -> store
Anyone -> /check: photos or PDF -> rate limit -> checks and virus scan
  worker: read the QR -> check its signature -> forged? "This QR code is not valid."
  worker: find the sealed record -> Legal Hash on the photos -> compare
  api:    one fixed message -> custody event public.verified (+ checkpoint)
  worker: delete the photos
```

### Flow 4: Tamper window

```
Every check, copy issue, copy download and hourly re-check = a checkpoint (time, result)
A check finds a change:
  start = the last checkpoint that found the document unchanged (or the seal time)
  end   = the first checkpoint that found a change
  people = everyone with a custody event between start and end
  proofs = an inclusion proof from the transparency log for each event
```

---

# PART B: THE LIVE DEMO GUIDE

## B1. What you need

| Item | Notes |
|---|---|
| The laptop with the project | Docker Desktop installed. The stack has been built before (the first build can take about 10 minutes) |
| The demo accounts | `data/demo_accounts.txt` (never show this file on screen) |
| Codes for sign-in | An authenticator app on your phone with the 5 accounts, or `.venv\Scripts\python tools\demo_code.py <user>` on the laptop |
| A browser | Chrome or Edge. One normal window and one private (InPrivate or Incognito) window |
| Demo files | Listed in B4 |
| A backup video and screenshots | Made the day before (B2) |
| Optional: a phone | Only if you set up the phone overlay (B9) |

## B2. The day before

1. **Start the app:** double-click `start.cmd`, or in PowerShell run `.\start.cmd` from the project folder.
   - It starts Docker Desktop if needed, builds missing images, starts every service, waits until they are healthy, creates the demo accounts if they are missing, and opens the browser.
   - Or run `docker compose up -d --wait` yourself.
2. **Open** `https://127.0.0.1:8443`. The certificate is self-signed: choose **Advanced**, then **Continue**.
3. **Sign in once as each of the 5 accounts.** Make sure every code works.
4. **Do a full rehearsal** of the demo in B5. Write down the actual result of each check. Use those results in your talk.
5. **Build the tamper window case:** run `.venv\Scripts\python tools\demo_tamper_window.py`. It takes about 10 minutes. It makes a new case in which a copy was found changed. Note the case name it prints.
6. **Run the attack demo once:** `.venv\Scripts\python tools\attack_demo.py`. The summary at the end must list A to E as "caught". The output of the last run is also saved in `analysis/attack_demo/run_output.txt`.
7. **Record a backup video** of the whole demo (Win + Alt + R starts and stops Game Bar recording). If the live demo fails on the day, you play this.
8. **Take screenshots:** the Tampered result with the boxes, the Equivalent result, the public check result, the tamper window, the audit log. Ready-made screenshots of every role's screens are also in `analysis/phase26/`.

## B3. On the day, 20 minutes before

1. Start the app (`start.cmd`). Check that it says "Pramaan DMS is running."
2. **Warm up the models.** This is the most important step.
   - The first staff check after a start takes about **100 seconds**.
   - The first public check takes about **3.5 minutes**.
   - So run one staff check and one public check now, before the panel arrives.
3. Open these tabs:
   - **Tab 1 (normal window):** signed in as the IO, on the dashboard.
   - **Tab 2 (private window):** `https://127.0.0.1:8443/check`.
   - Keep the other sign-ins ready (see the note below).
4. Put the demo files in one easy folder, for example `Desktop\demo`, so you do not have to browse deep folders in front of the panel.
5. Close every other app and notification. Set the screen zoom so the panel can read it.
6. **Never run `docker compose down -v`.** It deletes all evidence and data.

**About switching users:** one browser window holds one session. To switch roles, sign out (the log-out icon in the top bar) and sign in as the next user. Or keep a second browser (for example Edge and Chrome) signed in as a different user.

## B4. The demo files

All files are under `dataset_v3\`. They are synthetic: no real persons.

| Use | File | Expected result |
|---|---|---|
| **The original** to upload (type FIR) | `base_docs\FIR-0038.pdf` | Stored, sealed, read |
| Same file again | `base_docs\FIR-0038.pdf` | **Identical**, in under a second |
| Honest scan | `captures\scan_sim\FIR-0038\FIR-0038-8bc99b3355.pdf` | **Equivalent** |
| Honest phone photo (2 pages) | `captures\photo_sim\FIR-0038\FIR-0038-8bc99b3355_p1.jpg` + `_p2.jpg` | **Equivalent** |
| **Date changed**, phone photo (2 pages) | `captures\photo_sim\FIR-0038\FIR-0038-ce452679d8_p1.jpg` + `_p2.jpg` | **Tampered (Major)**: date of report 08-10-2025 became 09-10-2025 |
| "Not" added to the story, photo | `captures\photo_sim\FIR-0038\FIR-0038-d2d608813d_p1.jpg` + `_p2.jpg` | **Tampered (Major)**: a negation was added |
| Stamp removed, scan | `captures\scan_sim\FIR-0038\FIR-0038-f2bcfa6bdf.pdf` | **Tampered (Major)**, stamp boxed |
| Redacted copy | `tampered\FIR-0038\FIR-0038-e17ec3e8db.pdf` | **Not supported** |

These results come from the Phase 15 run on the real stack. Your rehearsal (B2 step 4) is the final word: use what you saw. Photos can sometimes come back **Inconclusive**. That is by design (see B8).

## B5. The demo, scene by scene

The full demo takes about **12 minutes**. Shorter versions are in B7. For each scene: what to do, what you should see, and one line to say. Document 3 has the full speaking script.

### Scene 1: Sign in with two factors (1 minute)

| Do | You should see |
|---|---|
| Open `https://127.0.0.1:8443`. Type user name `USR-IO-4491` and the password. Press **Continue** | "Enter the code from your app" |
| Type the 6-digit code. Press **Sign in** | The **Dashboard**: "Insp. K. Rao, Investigating Officer", with "My cases", "Recent uploads", "Recent checks" |

**Say:** "Every account needs a password and a code from an authenticator app. It cannot be turned off. Five wrong tries lock the account."

### Scene 2: Create a case and add members (1 minute)

| Do | You should see |
|---|---|
| Menu **Cases**. Type "Demo: theft at Hospital Road" in "New case title". Press **Create case** | Toast "Case created", and the case page with a number like `PRM-2026-...` |
| In **Members**, choose "SHO M. Patel (Supervisor)" in "Add a member". Press **Add to case** | Toast "Member added" |
| Choose "A. Mehta (Court Clerk)". Press **Add to case** | Toast "Member added" |

**Say:** "A case is visible only to its members. The admin can never be a member."

You can also skip this scene and use a case made in your rehearsal. If you do, make sure the Supervisor and the Clerk are members.

### Scene 3: Upload the original (2 minutes)

| Do | You should see |
|---|---|
| On the case page press **Upload a document**. Document type "First Information Report (FIR)". Choose `FIR-0038.pdf`. Press **Upload and read** | Toast "Uploaded: The original is stored write-once. Reading the text has started." The document page opens |
| Point at the top box | "Write-once · COMPLIANCE lock until <date 10 years ahead>", the SHA-256, the file, the size and pages |
| Point at **Seal** | "Sealed", "Signature checked: OK (Ed25519, key version N)", then "Time-stamped ..." |
| Point at **Custody** | "Document uploaded" with your name, time and a log number |

**Say:** "In these few seconds the file was virus-scanned, fingerprinted, encrypted with its own key, locked so nobody can change or delete it for ten years, signed and timestamped. The upload is already in the log."

### Scene 4: The reading and the fields (1 minute)

| Do | You should see |
|---|---|
| Scroll to the reading section. Wait for it to finish (a few seconds per page) | "Read with ... fields and ... narrative entities fingerprinted" |
| Click "Date of report" in **Critical fields** | Its box lights up on the page preview |
| Point at the footer | "Each value is fingerprinted with HMAC-SHA-256 ... The fingerprints, not the values, are used to check copies later." |
| (Optional) Point at **Date checks** | One low flag, rule S1: the FIR is dated 2024 and was sealed in 2026 |

**Say:** "The system read the page and found the critical fields: FIR number, dates, law sections, names. Each is fingerprinted exactly. One digit changed in any of them will be caught."

### Scene 5: An honest copy is not a false alarm (2 minutes)

| Do | You should see |
|---|---|
| Press **Verify a copy** under "Copies checked". Press **Choose files** and pick `FIR-0038.pdf` again. Press **Check the copy** | **Identical**: "The copy is the same file as the stored original, byte for byte (same SHA-256)." |
| Back on the document, **Verify a copy** again with the honest scan `scan_sim\...\FIR-0038-8bc99b3355.pdf` | After about 15 to 30 seconds: **Equivalent** |

**Say:** "This is a scan of the same document. SHA-256 would call it different, because every byte is different. Pramaan says Equivalent: same content, different format."

### Scene 6: The changed copy (3 minutes) ★ the key moment

| Do | You should see |
|---|---|
| **Verify a copy**. Press **Choose files** and pick both `FIR-0038-ce452679d8_p1.jpg` and `_p2.jpg` (page 1 first). Press **Check the copy** | "Reading the copy and comparing it with the original." |
| Wait about 20 to 30 seconds | **Tampered (Major)** with a red icon |
| Point at **What differs** | "Date of report", "Major change", Original: 08-10-2025, Copy: 09-10-2025 |
| Click the row | The red box on the same spot on the original and on the copy, side by side |
| Press **Run again** | A row: "Same result as the first run" |

**Say:** "This is a phone photo of a printout where one digit of the date was changed. Pramaan says Tampered, Major, tells you exactly what changed, from what to what, and boxes it on both pages. And running it again gives the same answer, which a forensic tool must do."

### Scene 7: The signed forensic report (1 minute)

| Do | You should see |
|---|---|
| On the result page press **Forensic report** | Toast: "Report RP-... made and signed." A report row appears |
| Press **Check signature** | "Signature good. The stored PDF matches the signed manifest ..." |
| Press **Download PDF** and open it (optional) | The verdict, the change, hashes, seal, custody history, versions, and the "Known error rates" box. "Restricted: contains case content" on every page |

**Say:** "One click gives a signed PDF. It even prints our known error rates, because a forensic tool must state how often it is wrong. Anyone can check this signature offline."

### Scene 8: QR-sealed copy and the public check (3 minutes)

| Do | You should see |
|---|---|
| (As the IO) On the document page, under **QR-sealed copies**, type a reason, press **Ask a Supervisor for a copy of version 1** | "Requested. A Supervisor of the case will issue or decline it." |
| Sign out. Sign in as `USR-SHO-1002` | The Supervisor dashboard, with the request under "QR-sealed copy requests" |
| Press **Issue** | "QR-sealed copy issued" |
| Open the document, press **Download PDF** on the copy. Open the PDF | The same pages with a square QR and "QR-sealed copy, ID QC-..." in the bottom right margin |
| Go to the private window on `/check`. Press **Choose photos or a PDF**, pick the downloaded PDF. Press **Check this copy** | "Checking the copy. This takes up to a minute." Then: **"This copy matches the sealed record."** and the copy ID |
| Back in the Supervisor window, refresh the document page | Under the copy: "Public page said: This copy matches the sealed record." |

**Say:** "A Supervisor issues an official copy with a signed QR code. Anyone, a lawyer, a court, a citizen, can check it without an account. The public sees one fixed message, never names or values. A forged QR gives 'This QR code is not valid', and a real QR stuck on another page is caught too, 8 out of 8 in our test."

⚠ **Use the PDF of the copy on the public page.** Do not run a staff **Verify a copy** on the QR-sealed PDF: it reads the QR block as a new stamp and says Tampered (a known limit).

### Scene 9: The tamper window (1 minute)

| Do | You should see |
|---|---|
| Sign in as the IO (or the Clerk). Open the case made by `demo_tamper_window.py`, then its document | |
| Scroll to **Tamper window** | "A change was found. It can have happened between <start> and <end>." |
| Point at "People in the window" and "Events in the window" | The people and their events, each with "log #N, tree size M" |
| Press **Check log proof** on one event | A green result: the event is in the signed log |

**Say:** "A change was found. So the question is: when, and who? The tamper window says it happened between the last check that passed and the first that failed, and lists exactly who acted in that time, each with a proof from the log."

### Scene 10: The insider cannot hide (2 minutes)

| Do | You should see |
|---|---|
| Sign in as `USR-ADM-0001` | The Admin dashboard: accounts and service health. No **Cases** in the menu |
| (Optional) Paste the address of the document page from the IO session into the address bar | Refused. The Admin cannot open evidence |
| Sign in as `USR-AUD-3004`. Open **Audit log**. Type `access.denied` in "Event type", press **Apply filters** | The refused attempts, with the Admin's ID |
| Press **Run a check** in **Transparency log** | "The check found no problem." and the number of entries it read |
| In **Check one entry**, type an entry number, press **Check the proof** | "Entry N is in the log. The proof ... leads to the root ..." |

**Say:** "We assume even the admin could be dishonest. The admin manages accounts but cannot read any evidence, and every attempt is logged. The Auditor sees the logs but not the documents. Every action is in a Merkle tree log, the same idea as Certificate Transparency. If anyone edits or deletes a log row, even directly in the database, this check finds it."

### Scene 11: The attack demo (1 minute, show the output)

| Do | You should see |
|---|---|
| Open `analysis/attack_demo/run_output.txt` and scroll to **SUMMARY** | A: caught, B: caught, C: caught, D: caught, E: caught |
| (Optional, live, about a minute) run `.venv\Scripts\python tools\attack_demo.py --only d` | "REFUSED: ... narrative_hash.onnx does not match the signed registry" |

**Say:** "We ran five real attacks on the live system: editing the log in the database, swapping a stored file, the admin reading evidence, swapping the AI model, and a forged QR. All five were caught."

## B6. Optional scenes (if the panel asks)

| Scene | How | Shows |
|---|---|---|
| Negation added | Verify `FIR-0038-d2d608813d_p1.jpg` + `_p2.jpg` | "A negation was added or removed", Major |
| Stamp removed | Verify `scan_sim\...\FIR-0038-f2bcfa6bdf.pdf` | The stamp boxed, Major |
| Redacted copy | Verify `tampered\FIR-0038\FIR-0038-e17ec3e8db.pdf` (you may also tick "This copy has blacked-out (redacted) parts") | **Not supported**, with the redaction box outlined |
| Section 63 draft | As the IO, on the document page, press **Section 63 draft** | "DRAFT FOR OFFICER REVIEW. NOT A CERTIFICATE." on every page, blank declarations |
| Legal hold | As the IO, type a reason in **Custody**, press **Place legal hold** | The "Legal hold since ..." badge; **Ask to archive** disappears |
| Two-person rule | As the IO with a hold active, press **Ask to release the hold**. Open **Approvals** | "You asked for this, so you cannot approve it." A Supervisor must approve |
| Accounts | As the Admin, open **Accounts** | Unlock, Disable, Enable, Change role; Supervisor and Admin "needs approval" |
| Phone view | Press F12, then the phone icon, on any page | The page fits a phone screen |

## B7. Shorter versions

**10-minute demo:** Scenes 1, 3, 5 (scan only), 6, 8, 10 (Admin refused + Auditor sees it), 11 (output only).

**5-minute demo:** prepare in advance a case where FIR-0038 is already uploaded and read. Show:
1. Scene 6 (the changed photo), the key moment.
2. Scene 5 (the honest scan): Equivalent.
3. Scene 8, only the public check with a prepared copy PDF.
4. Scene 11: the attack summary.

**No-demo fallback:** play the backup video, or walk through the screenshots.

## B8. If something goes wrong

| Problem | What to do and say |
|---|---|
| A check is taking very long | It is the first check after a start (models loading). Say "The first check loads the AI models; that is why we warm it up", and switch to the backup video for that step |
| The result is **Inconclusive** instead of Tampered or Equivalent | Open the "could not verify" list and read the reason aloud: "It could not read this field clearly, so it refused to guess." This is a feature: a wrong "Equivalent" would be worse |
| An honest copy says **Tampered** | Be honest: "This is a false alarm. Our measured false alarm rate on new documents is about 30 in 100. That is why a Tampered verdict means 'an officer should look', and why the report prints the error rate." Then show the boxes: the officer can see in seconds that it is a misread |
| The public check says "We could not check this copy..." for a photo | Known for phone-like photos of an unchanged QR copy. Use the PDF of the copy |
| The app does not start, or the API restarts in a loop | Run `docker compose up -d --wait` again (it unseals the key vault). If it is still down, use the backup video and the screenshots |
| The sign-in code is refused | Wait for the next code (30 seconds). Each code works once. Check the laptop clock |
| An account is locked | `docker compose exec api python -m app.auth.cli unlock USR-IO-4491` |
| Certificate warning in the browser | Advanced, then Continue. It is a local self-signed certificate |
| Port 8080 is busy | `start.cmd` picks another port by itself. Or set `$env:PRAMAAN_HTTP_PORT="8081"` before `docker compose up -d --wait` |
| "Access restricted" page | You are signed in as a role that cannot open this screen. Press **Back to dashboard** and switch user |

**Do not use the Ctrl+K search box** in the top bar during the demo. In this version it searches built-in sample data, not the server.

## B9. Optional: the demo on a real phone

This has not yet been tried on a real phone by a person. Rehearse it fully before using it in front of the panel.

1. Find the laptop's Wi-Fi address: `ipconfig`, the "IPv4 Address" of the Wi-Fi adapter (for example `192.168.1.33`).
2. Once: `.venv\Scripts\python tools\setup_env.py --lan-ip 192.168.1.33`
3. Start the phone overlay (PowerShell):
   ```
   $env:PRAMAAN_LAN_IP = "192.168.1.33"
   docker compose -f docker-compose.yml -f docker/compose.phone.yml up -d --wait
   ```
   Read the warning at the top of `docker/compose.phone.yml` first: anyone on the same Wi-Fi can reach the app while it runs.
4. On the phone, open `https://192.168.1.33:8443/check` (or the main app) and accept the certificate warning.
5. Afterwards, stop publishing on Wi-Fi: `docker compose up -d --wait`.

## B10. After the demo

- Stop the app with `.\start.cmd -Stop` or `docker compose down`. All data is kept.
- **Never** `docker compose down -v`.
- The demo cases stay. Write-once storage cannot be deleted before its lock ends. That is the point.

## B11. Quick reference card

| Item | Value |
|---|---|
| App | `https://127.0.0.1:8443` |
| Public check | `https://127.0.0.1:8443/check` |
| Start / stop | `start.cmd` / `start.cmd -Stop` |
| Sign-in code on the laptop | `.venv\Scripts\python tools\demo_code.py <user>` |
| IO | `USR-IO-4491` (Insp. K. Rao) |
| Supervisor | `USR-SHO-1002` (SHO M. Patel, shown as "Station House Officer" in the menu) |
| Court Clerk | `USR-CLK-8821` (A. Mehta) |
| Auditor | `USR-AUD-3004` (R. Nair) |
| Admin | `USR-ADM-0001` |
| Original | `dataset_v3\base_docs\FIR-0038.pdf` |
| Honest scan | `dataset_v3\captures\scan_sim\FIR-0038\FIR-0038-8bc99b3355.pdf` |
| Changed photo | `dataset_v3\captures\photo_sim\FIR-0038\FIR-0038-ce452679d8_p1.jpg` + `_p2.jpg` |
| Tamper window case | `.venv\Scripts\python tools\demo_tamper_window.py` (the day before) |
| Attack demo | `.venv\Scripts\python tools\attack_demo.py` (output in `analysis/attack_demo/run_output.txt`) |
| Warm-up | One staff check + one public check before the panel arrives |
