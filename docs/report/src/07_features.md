# 7. Investigation Features

The Legal Hash says whether a copy changed. The features in this chapter use that answer in daily work: checking a paper copy without the original, finding when a change happened, spotting dates that do not make sense, and producing signed records for supervisors and courts.

## 7.1 QR-sealed copy and the public check

**The problem.** A lawyer, a court clerk or a citizen often holds only a paper copy. They have no account and no access to the original file. They still need to know whether the paper is a true copy.

**The QR-sealed copy.** A Supervisor of the case issues an official copy of a stored version:
- It is a PDF built from the sealed original, with a **signed QR code** and a copy ID like `QC-XXXX-XXXX` in the bottom right margin.
- The QR holds a signed reference to the sealed record (Ed25519). It does not hold the document text.
- Only a Supervisor of the case can issue a copy. An IO can ask for one, with a reason. A Court Clerk can see and download issued copies.
- Before issuing, the server checks that the stored original still matches its hash and seal (section 6.6).
- Every request, decline, issue and download is a custody event.

**The public check page.** Anyone can open `/check` without signing in:
1. They send a photo of each page, with the QR in view, or the copy's PDF.
2. The server reads the QR and checks its signature.
3. It finds the sealed record and runs the full Legal Hash on the photo, with the same thresholds as staff checks. It compares the **content**, not just the QR.
4. It returns **one fixed message**.
5. The photo is deleted when the check ends. The visitor's address is stored only as a short keyed hash.

Table: The seven fixed public messages

| Outcome | Message |
|---|---|
| Matches | "This copy matches the sealed record." |
| Critical change | "A critical field was changed." |
| Minor change | "A minor change was found compared with the sealed record." |
| Unreadable | "We could not check this copy. Please take a clearer photo of the whole page." |
| Bad QR | "This QR code is not valid." |
| No QR | "No QR code was found on this page." |
| Service down | "The check is not available just now. Please try again later." |

The public answer **never** shows a name, a value, a page number, a case number or where a change is. A test walks every public route and outcome and fails if any such detail appears. Copy IDs carry 40 random bits, and a lookup also needs a valid signature, so copies cannot be listed by guessing.

**What staff see.** Members of the case see each public check under the copy on the document page. "Full change list" opens the full result: the field, the page and the box.

**Attacks handled:**
- A forged QR gives "This QR code is not valid."
- A real QR stuck onto a different or edited page (a replay) is caught by the content comparison. It was caught 8 of 8 times (section 10.9).

**Limit.** Text under the painted-over QR block, about 62 points of text beside the 32 mm QR, cannot be checked. 0.5% of dataset pages have some content near that spot.

## 7.2 Tamper window

**The problem.** When a change is found, an investigator needs to know when it could have happened and who could have done it.

**How it works:**
1. **Checkpoints.** The system records a checkpoint at every staff check, public check, copy issue and download, and at an hourly re-check of stored originals.
2. **The window.** When a check finds a change, the window runs from the **last check that found the document unchanged** to the **first check that found it changed**. If there was no earlier good check, the window starts when the version was sealed.
3. **The people.** The panel lists everyone who acted in that time, and each of their events.
4. **Proof.** Each event comes with a proof from the transparency log: "Entry N is in the tree of size M, and its head is signed."
5. **Per-copy windows.** A window can also be shown for one QR-sealed copy only.

**Fair reading.** The window shows access and time only. Presence in the window is not proof of wrongdoing, and the screen says so.

**Who can see it:** case members and Auditors. Admins cannot. A ready-made scenario is built by `tools/demo_tamper_window.py`.

**Evaluation.** The tamper window was shown to be correct in scripted scenarios with known edit times. It was not measured on real incidents (research question RQ3, Chapter 11).

## 7.3 Date checks (backdating)

**The problem.** Backdating a document, so that it looks older than it is, is a known kind of fraud.

**How it works.** Simple rules look for dates that cannot be right. They are shown as advice for the officer. They **never change a verdict** and **never appear on the public page**.

Table: Date check rules

| Rule | What it checks |
|---|---|
| L1, L2 (law dates) | The BNS, BNSS and BSA came into force on 1 July 2024 [40 to 42]. A document dated earlier that cites sections of the new laws is suspicious |
| T1 to T4 (timeline) | Dates inside the document that contradict each other. For example, an incident dated after the report, or a statement dated before its FIR |
| S1 (seal time) | The document's own date compared with when it was actually sealed |

**Measured.** On 230 clean documents, there were **0 false flags**. The source of the law dates is recorded in the repository. On the demo FIR, one low S1 flag appears, because the dataset FIR is dated 2024 but was sealed in 2026.

## 7.4 Signed forensic report

**The problem.** An officer must hand a complete, checkable record of a check to a supervisor or a court.

**What the PDF contains:**
- the verdict, each change with its old and new value, and the "could not verify" list;
- the SHA-256 of the original and the copy, the seal and the timestamp;
- the custody history of the document;
- the tool and model versions and the thresholds;
- the date checks;
- the **known error rates** from the test run, with a paragraph on their limits.

**How it is protected:**
- Every page is marked "Restricted: contains case content", with the report ID and "Page n of N".
- The SHA-256 of the PDF goes into a manifest, and the manifest is signed with Ed25519.
- Before a report is made, the stored original must pass its hash and seal check.
- **Check signature** asks the server to check it. `tools/verify_report.py` checks it offline with the PDF, its manifest and the public keys. Changing one byte of the PDF makes the check fail.
- Each check gets one report. Asking again opens the same report.
- The IO, Supervisor and Court Clerk of the case can make reports. Auditors and Admins are refused.

![Figure: The IO's Reports screen [shot]](img/io-reports-1280.png)

## 7.5 Section 63 draft

**The problem.** Section 63 of the Bharatiya Sakshya Adhiniyam 2023 concerns certificates for electronic records, including hash values [40]. Officers fill these in by hand.

**What it does.** The system produces a PDF draft for one version of a document:
- It fills in only facts the system holds: the hash, IDs, times and seal facts, plus a "Hash report" page.
- Every declaration, name, designation, signature and place is left as a blank line for the officer.
- Every page says **"DRAFT FOR OFFICER REVIEW. NOT A CERTIFICATE."**
- It is signed and checkable like the forensic report.

Only the IO or Supervisor can make a draft. The wording of Section 63 was compared with an archived copy of the official text by an automated check (`docs/LEGAL_TEXT_CHECK.md`). This is not a legal review. The draft gives no legal opinion.
