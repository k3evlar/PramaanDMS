# Document 3: How to Present Pramaan to the Industry Panel

**What this is:** the complete sequence of your presentation, from the first sentence to the last answer. For each part it gives what to show, what to say (in simple words you can speak), how long it takes, and how to move to the next part.

- Document 1 (`1_PROJECT_HANDBOOK.md`) explains everything you may be asked about.
- Document 2 (`2_WORKFLOW_AND_DEMO_GUIDE.md`) has the exact demo clicks and the setup.

---

## 1. The plan in one page

**Your one story** (everything you show supports this):
> "A hash can tell you a copy is different. It cannot tell you if the difference matters. Pramaan tells an honest photo from a real edit, shows exactly what changed, shows when and who, and protects the evidence even from its own administrators."

**The sequence (20-minute talk plus questions):**

| # | Part | Time | Mode | Goal |
|---|---|---|---|---|
| 1 | Opening and the problem | 3 min | Slides 1 to 3 | They feel the problem |
| 2 | The idea: the Legal Hash | 4 min | Slides 4 to 6 | They understand the solution |
| 3 | Security and architecture | 2 min | Slides 7 and 8 | They trust the design |
| 4 | **Live demo** | 7 min | The app | They see it work |
| 5 | Results, with honest error rates | 3 min | Slides 9 to 12 | They believe the numbers |
| 6 | Contributions, limits, future, close | 1 min | Slides 13 to 15 | They remember it |
| 7 | Questions | 10 min or more | Backup slides | They see you know it deeply |

**The three things the panel must remember:**
1. It separates **honest copies** from **real edits**, and says **what** changed and **where**.
2. It is **secure against insiders**: the admin cannot read evidence, nothing can be deleted, and the log shows any rewrite.
3. The team measured it **honestly**: a frozen test, six baselines, published error rates, five live attacks caught.

---

## 2. Before you walk in

Do Document 2 sections B2 and B3. The short version:

- [ ] The app was started and the models were **warmed up** (one staff check and one public check) at least 15 minutes before.
- [ ] Tabs are open: the IO dashboard, a private window on `/check`, and your slides.
- [ ] The demo files are in one easy folder.
- [ ] The tamper window case exists (`tools/demo_tamper_window.py`, run the day before).
- [ ] The backup video and screenshots are on the desktop.
- [ ] Notifications are off. The screen zoom is large enough to read from the back.
- [ ] You have done one full rehearsal with a timer.

---

## 3. The slides, one by one, with what to say

Each slide has: **Show** (what is on it), **Say** (your words), and **Then** (how to move on). Keep slides light: a picture or a small table, and very few words. Your voice carries the detail.

### Part 1: Opening and the problem (3 minutes)

#### Slide 1: Title (20 seconds)
- **Show:** "Pramaan DMS: telling an honest copy from a real edit in police documents". Below: SIH26190, Ministry of Home Affairs; BMSIT&M, BE AI and ML; your names.
- **Say:**
  > "Good morning. We are presenting Pramaan, which means 'proof'. It is a secure system for police documents (FIRs, witness statements and charge sheets) built on the Smart India Hackathon problem SIH26190 from the Ministry of Home Affairs."
- **Then:** "Let me start with a simple situation."

#### Slide 2: The problem, as a story (1 minute 20 seconds)
- **Show:** two images side by side: a stored FIR PDF and a phone photo of a printout of it. Under them: "SHA-256: DIFFERENT".
- **Say:**
  > "An FIR is stored on a police server. Months later a printed copy turns up in court, and someone takes a phone photo to check it."
  >
  > "Today, digital documents are protected with a hash like SHA-256, a digital fingerprint. But a photo is a different file, so the fingerprint is different, even if nothing on the page changed."
  >
  > "In our tests, SHA-256 called 100 percent of honest copies 'different'. And when it says 'different', it cannot say what changed, or whether it matters."
- **Then:** "And there are two more gaps."

#### Slide 3: The four gaps (1 minute 20 seconds)
- **Show:** four icons with one line each: "Too strict", "Says nothing useful", "Insiders", "No outside checking".
- **Say:**
  > "First, the hash is too strict: every scan or photo looks tampered. Second, it says nothing useful: not what, not where, not how serious."
  >
  > "Third, insiders. Someone with access (an officer, or even the system admin) can quietly change a record. Most systems fully trust their admins."
  >
  > "Fourth, a lawyer or a citizen cannot check a paper copy without being given the original file."
  >
  > "Pramaan solves all four."
- **Then:** "Here is the core idea."

### Part 2: The idea (4 minutes)

#### Slide 4: The four verdicts (1 minute)
- **Show:** four coloured boxes: Identical, Equivalent, Tampered (Major or Minor), Inconclusive. One example under each.
- **Say:**
  > "Instead of 'same or different', Pramaan gives one of four answers."
  >
  > "Identical: the very same file. Equivalent: same content, only the format changed, like a scan or a photo. Tampered: the content changed, marked Major or Minor, with a list of what changed. And Inconclusive: when part of the page cannot be read clearly, the system says so and does not guess."
  >
  > "Two rules matter. A reworded statement with the 'same meaning' is Tampered, because in law the exact words matter. And a clear edit always wins over a blurry field, so blur cannot hide an edit."
- **Then:** "To give these answers, we built what we call the Legal Hash."

#### Slide 5: The Legal Hash: three experts (1 minute 30 seconds)
- **Show:** three columns:
  - **F, the fact checker:** 31 critical fields, exact keyed fingerprints.
  - **N, the story checker:** a trained AI model on the narrative.
  - **V, the stamp checker:** perceptual hashes of stamps and signatures.

  Plus a small line: "S: SHA-256 for identical files".
- **Say:**
  > "Think of three experts checking every copy."
  >
  > "F, the fact checker, reads the 31 critical fields (FIR number, dates, names, law sections, amounts) and the dates and names inside the story. It writes each in one standard form and fingerprints it exactly, with a secret key. One digit changed is always a change."
  >
  > "N, the story checker, is an AI model we trained on top of MuRIL. It turns each three sentences of the narrative into a 256-bit code. We trained it to ignore scanning noise but notice real wording changes. Next to it, two simple rules catch a 'not' added or a word swapped."
  >
  > "V, the stamp checker, compares stamps and signatures as images."
- **Then:** "Why not just use AI for everything?"

#### Slide 6: Why hybrid, and a worked example (1 minute 30 seconds)
- **Show:** left: "AI: 12/03/2026 ≈ 13/03/2026. Law: completely different." Right: the example, FIR-0038, "Date of report: 08-10-2025 → 09-10-2025, Tampered (Major)", with the boxed image.
- **Say:**
  > "An AI model is smooth by design. To it, the twelfth and the thirteenth of March are almost the same. In a legal document, that one digit can decide a case. So exact facts get exact rules, and AI only handles the flowing text. Each part covers the others' weak spots."
  >
  > "Here is a real result. A printout of an FIR where the date of report was changed from the 8th to the 9th, photographed on a phone. Pramaan says Tampered, Major, names the field, the old value and the new value, and boxes it on both pages. You will see this live in a few minutes."
- **Then:** "Finding the change is half the job. The other half is protecting the evidence."

### Part 3: Security and architecture (2 minutes)

#### Slide 7: Five security layers and the insider (1 minute 10 seconds)
- **Show:** five stacked bars: Lock, Protect, Seal, Track, Verify. To the side, an "Insider" box: "Admin cannot read evidence · two-person rule · no delete · log shows any rewrite".
- **Say:**
  > "Security has five layers. Lock: password plus an authenticator code, and case-level access. Protect: every file has its own encryption key, and the master key stays in a key vault. Seal: every upload is fingerprinted, digitally signed and timestamped, and stored write-once, so nobody can delete or overwrite it for ten years. Track: every action goes into a Merkle tree log, the method behind Certificate Transparency, so history cannot be secretly rewritten. And Verify: the Legal Hash and the investigation tools."
  >
  > "We treated the insider as the top threat. The admin cannot read any evidence. Risky actions need two people. And there is no delete button anywhere."
- **Then:** "Here is how it is built."

#### Slide 8: Architecture (50 seconds)
- **Show:** the architecture diagram `docs/cca/diagrams/fig10_architecture.png` (or the box diagram from Document 1, section 8.1).
- **Say:**
  > "It is one FastAPI backend and one background worker, with a React web app, PostgreSQL, write-once storage on SeaweedFS, an OpenBao key vault, a virus scanner and a timestamp service. Eight services in Docker; one command starts everything. It runs on a laptop CPU, with no GPU. Every component has a licence that allows commercial use."
- **Then:** "Let me show you the system working."

### Part 4: Live demo (7 minutes)

Switch to the browser. Follow Document 2, part B5. For a 7-minute slot, use these scenes:

| Order | Scene (Document 2) | Time | The line to say |
|---|---|---|---|
| 1 | Scene 1: sign in as the IO | 30 s | "Password plus an authenticator code. It cannot be turned off." |
| 2 | Scene 3: upload FIR-0038 (into a case prepared before, with members added) | 1 min | "Scanned, fingerprinted, encrypted, locked for ten years, signed and timestamped, and logged." |
| 3 | Scene 4: the fields | 30 s | "It read the critical fields. Each is fingerprinted exactly." |
| 4 | Scene 5: the honest scan | 1 min | "SHA-256 would call this different. Pramaan says Equivalent." |
| 5 | Scene 6: the changed photo ★ | 1 min 30 s | "Tampered, Major. Date of report, 8th to 9th, boxed on both pages. Run again: same result." |
| 6 | Scene 8: public check of the QR copy (issue it before the talk, show only the check) | 1 min | "Anyone can check it, no login. One fixed message, never names or values." |
| 7 | Scene 9: tamper window (prepared case) | 45 s | "When, and who: between the last good check and the first bad one." |
| 8 | Scene 10: Admin refused, Auditor sees it | 45 s | "The admin cannot read evidence, and the attempt is logged." |

**Tips for the demo:**
- **Say what you are about to do before you click.** "Now I will upload a phone photo where one date was changed." Then click. The panel knows what to look for.
- **While a check runs, talk.** Use the 20 to 30 seconds to explain what is happening inside: "Right now it is reading the photo, straightening it, finding the fields and comparing fingerprints."
- **Zoom into the result.** Point with the mouse at the verdict, the old value and the new value.
- **If something fails,** do not debug in front of the panel. Say "Let me show you the recording of this step" and play the backup video. See Document 2, B8.
- **If a result is Inconclusive or a false alarm,** stay calm and explain it honestly (see section 5, "The hardest question").

After the demo, come back to the slides: "That was the system. Now, how well does it work?"

### Part 5: Results (3 minutes)

#### Slide 9: How we tested (30 seconds)
- **Show:** "230 synthetic documents · 19,680 samples · thresholds chosen on validation · test run once at a frozen commit · 6 baselines".
- **Say:**
  > "Real FIRs cannot be used, so we built a synthetic dataset: 230 documents, nearly 20,000 labelled copies. We chose every threshold on the validation set, froze the code, and ran the test set exactly once. Nothing was tuned after seeing the test."
- **Then:** "Here is how it compares."

#### Slide 10: Compared with existing methods (1 minute)
- **Show:** the comparison table (Document 1, section 10.3). Highlight the Legal Hash row.
- **Say:**
  > "We compared it with six existing methods on the same test copies. SHA-256 flags everything, honest or not. Plain AI similarity flags 95 percent of honest copies. The fuzzy hashes are close to guessing."
  >
  > "The Legal Hash caught 87 percent of changed copies, and 89 percent of the serious, Major ones. It is also the only one that says what changed and where: it pointed to the right field 89 percent of the time."
- **Then:** "Does each part really matter?"

#### Slide 11: What each part adds (40 seconds)
- **Show:** a simple bar chart: F 68% → F+N 84% → F+N+V 87% (changed copies caught). A note: "Minor wording changes: 25% with F alone, 75% with N added".
- **Say:**
  > "Yes. Facts alone catch 68 percent. Adding the story model takes it to 84, and it triples the catch rate on small wording changes. Adding the stamp checker takes it to 87."
- **Then:** "Now the honest part."

#### Slide 12: Our known error rates (50 seconds)
- **Show:** "False alarm on honest copies: 11% on validation, 30% on test. Inconclusive on honest copies: 24% on test. All scans and photos are simulated."
- **Say:**
  > "Here is our known error rate, and we report it openly, because a forensic tool must. On new test documents, about 30 in 100 honest copies raised a false alarm. On validation it was 11. The thresholds did not carry over fully to new documents, mostly on font and spacing changes in simulated photos."
  >
  > "That is why a Tampered verdict in Pramaan means 'an officer should look here', not a finding. And every forensic report prints these error rates. Lowering this number with more varied data is our first next step."
- **Then:** "We also attacked our own system."

### Part 6: Security proof, contributions, limits, close (1 to 2 minutes)

#### Slide 13: We attacked it (30 seconds)
- **Show:** five ticks: A. Database log edit, B. Stored file swap, C. Admin reads evidence, D. AI model swap, E. Forged QR. Below: "OWASP ZAP: 0 High, 0 Medium · 2,039 automated tests passed".
- **Say:**
  > "We ran five real attacks on the live system: editing the log directly in the database, swapping a stored file, the admin opening evidence, swapping the AI model, and a forged QR. All five were caught. A security scan found no high or medium issues, and over two thousand automated tests pass."

#### Slide 14: Contributions, limits and future (40 seconds)
- **Show:** two columns.
  - **New in this work:** legal tampering definition · hybrid Legal Hash · FIR-Tamper dataset · tamper window · benchmark with error rates.
  - **Limits and next:** simulated photos only (real phone set next) · English only (Hindi next, MuRIL supports it) · false alarms on new documents · pen marks not caught · about 10 s per page on a CPU · links to CCTNS and e-Sakshya through our API.
- **Say:**
  > "Our contributions are a legal definition of tampering, the hybrid Legal Hash, a new dataset, the tamper window, and a benchmark with published error rates. We are clear about the limits: the photos are simulated, it is English only, and false alarms on new documents must come down. These are our next steps, along with Hindi and a link to police systems like CCTNS through our API."

#### Slide 15: Close (20 seconds)
- **Show:** the one-line story, and "Thank you. Questions?"
- **Say:**
  > "Pramaan turns 'different or not' into 'what changed, how serious, when, and who'. It is a tamper-evident evidence system, designed in line with forensic standards, that protects evidence even from its own administrators. Thank you. We are happy to take your questions."

### Backup slides (only open them when a question needs them)

| Backup slide | Content | Source |
|---|---|---|
| B1 Dataset | 230 bases, 6,560 versions, 19,680 samples, splits, kinds of change | Document 1, section 9.1 |
| B2 The narrative model | MuRIL, triplet training, 256 bits, 13-bit threshold, 0.925 vs 0.738 | Document 1, section 5.9 |
| B3 Normalization | The "written as / becomes" table | Document 1, section 5.7 |
| B4 Results by capture | Digital, scan, photo | Document 1, section 10.2 |
| B5 Adversarial tests | Homoglyph, zero-width, digit edit, QR replay | Document 1, section 10.5 |
| B6 Threat model | STRIDE, 59 threats, ASVS Level 2 | `docs/THREAT_MODEL.md` |
| B7 Data flow and sequence diagrams | DFD and sequence figures | `docs/cca/diagrams/fig4` to `fig9` |
| B8 Tech stack and licences | Why each tool, all commercial-friendly | Document 1, section 8.5 |
| B9 Access matrix | Who can do what | `docs/ACCESS_MATRIX.md` |
| B10 Speed | 4.0 s per page, 10.6 s with OCR | Document 1, section 10.8 |

---

## 4. Other time slots

| Slot | What to do |
|---|---|
| **10 minutes** | Slides 1, 2, 5, 6 (4 min). Demo: Scenes 6 and 10 only, with the case prepared (3 min). Slides 10, 12, 15 (3 min) |
| **15 minutes** | Slides 1 to 6 (6 min). Demo: Scenes 3, 5, 6, 8, 10 (5 min). Slides 10, 12, 13, 15 (4 min) |
| **20 minutes** | The plan in section 3 |
| **30 minutes** | Section 3, plus the full 12-minute demo from Document 2 (all scenes), plus backup slides B1 and B2 |

**If the panel interrupts with questions during the talk,** answer briefly and say "I will show that in the demo" or "I have a slide on that at the end". Keep the demo protected; it is your strongest part.

## 5. Questions and answers

Answer in three steps: **a direct answer**, **one fact or number**, **what it means**. Keep each answer under 30 seconds. If you do not know, say "We did not measure that", and say what you would do to find out. Never guess a number.

### The hardest question: false alarms

**Q: Your false alarm rate is 30 percent. Is that usable?**
> "Not as an automatic judge, and we never use it that way. It is a triage tool: it tells an officer which copies to look at, and exactly where, so checking takes seconds. On validation it was 11 percent; the gap on new documents is the first thing we will fix with more varied data. For comparison, SHA-256 flags 100 percent of honest copies and plain AI similarity 95 percent, and neither says where."

### About the idea

**Q: How is this different from existing document management systems?**
> "They store files and check exact hashes. Pramaan checks copies in any format, explains changes in terms of legal fields, links a change to who had access with the tamper window, and gives a public check that leaks no data."

**Q: Why not use only AI, like a large language model?**
> "AI is smooth: it sees the 12th and the 13th as nearly the same. Legal facts need exact checks. So facts use exact keyed fingerprints, and AI is used only for the narrative. Plain AI similarity flagged 95 percent of honest copies in our test."

**Q: Why not blockchain?**
> "We need tamper evidence, not a shared currency. A Merkle transparency log, the method behind Certificate Transparency, gives the same 'history cannot be rewritten' proof, with signed tree heads exported outside the system, without running a blockchain network."

**Q: What exactly is new here? Hashes and AI models already exist.**
> "The building blocks exist. What is new is the legal definition of tampering, the way the three parts are combined so the result says which part changed and where, the tamper window linking checks to the log, and the benchmark with published error rates."

### About the data and the AI

**Q: Is the data real?**
> "No. Real FIRs cannot be used for privacy and legal reasons. We built a synthetic dataset: 230 documents and 19,680 labelled samples, rebuilt identically from a seed. The scans and photos are also simulated; a real phone set is our next step."

**Q: How did you train the model?**
> "We started from MuRIL and trained it with triplets: an original sentence window, the same text after OCR noise, and the same text with a real edit. The model learns to pull the first two together and push the edit away. It trained on a laptop CPU in about 2.4 hours."

**Q: Why MuRIL?**
> "Its licence (Apache-2.0) allows commercial use, and it is trained on Indian languages and English, which helps when we add Hindi. We dropped LayoutLMv3 early because of its non-commercial licence and weak Hindi support."

**Q: Can someone fool the AI?**
> "The model is only one of three parts. Facts are checked by exact rules. 'Not' and word swaps are checked by rules beside the model. The model files and thresholds are in a signed registry, so a swapped model is refused. Homoglyph and invisible-character tricks were flagged in our tests, with none missed."

**Q: Why so many Inconclusive answers?**
> "By design. If a critical field cannot be read clearly, we say 'could not verify' instead of guessing. A wrong 'Equivalent' on a changed document would be far worse than asking a person to look."

**Q: Can it handle handwriting or Hindi?**
> "Not in version one. Both are future work. MuRIL already covers Hindi, so the narrative model has a head start."

### About security

**Q: What if the admin is corrupt?**
> "The admin cannot read evidence, cannot delete anything, cannot grant high roles alone, and cannot rewrite the log without detection. We tested this live: three refusals, three logged events."

**Q: What if someone edits the database directly?**
> "We did exactly that in the attack demo. The log checker reported 'row edited'. Stored files are write-once. If someone points the database at new bytes, the live hash and seal check refuses to make a copy or report."

**Q: Can you prevent a database administrator from changing data?**
> "Not prevent; detect. Someone with full server access can change a row. The transparency log makes sure it is found, and signed tree heads are kept outside the database."

**Q: How does a public user check without the original?**
> "The QR carries a signed reference to the sealed record, not the document. The server compares the photo with the stored fingerprint and returns one fixed message. The photo is deleted when the check ends."

**Q: What stops someone copying a real QR onto a fake page?**
> "The check compares the page content with the sealed record, not only the QR signature. In our test, a real QR on a different FIR was caught 8 times out of 8."

### About law and deployment

**Q: Can its output be used as evidence in court?**
> "We make no legal claim. It is designed in line with ISO/IEC 27037, NIST SP 800-86 and BSA Section 63. The verdict is advice for an officer, and the Section 63 output is a draft for officer review, not a certificate."

**Q: How would this connect to CCTNS or e-Sakshya?**
> "Through our REST API, which has OpenAPI documentation. We did not integrate with real police systems; the API is ready for them to call."

**Q: How fast is it? Will it scale?**
> "About 4 seconds per page for the Legal Hash and about 10 seconds with OCR, on one laptop CPU with no GPU. For scale, add workers or a GPU; the work queue already supports more workers."

**Q: Why OpenBao, SeaweedFS and Valkey instead of Vault, MinIO and Redis?**
> "Licences. Vault and Redis moved to licences that are not fully open, and MinIO's community repository is archived. We checked the licence of every component."

**Q: What would you do with six more months?**
> "A real phone capture set, re-tuning on more documents to cut false alarms, Hindi support, a GPU for speed, and a pilot link with a police system through the API."

## 6. Words to use and words to avoid

The exact banned list is in `CLAUDE.md` (Honesty rules). Never use those words, on slides or in speech.

| Avoid | Say instead |
|---|---|
| Any word claiming it can never be broken, or is fully secure | "tamper-evident" |
| Any claim that its output is accepted in court or has legal force | "supports officer review; we make no legal claim" |
| Any claim of certification, or of meeting a standard | "designed in line with" |
| "certificate" for the Section 63 output | "a draft for officer review" |
| "detects all tampering" | "caught 87 percent of changed copies in our test, with a published error rate" |
| "AI decides" | "the system gives advice; an officer decides" |
| "real photos" | "simulated scans and photos" |

## 7. How to deliver it well

- **Start strong.** Learn slides 1 and 2 by heart. The first minute decides attention.
- **One idea per slide.** If a slide needs a long explanation, split it.
- **Speak to the panel, not the screen.** Glance at the screen, then turn back.
- **Use the numbers sparingly but exactly.** "87 percent" is better than "very high". Never round in your favour.
- **Own the weaknesses before they are asked.** Saying "30 percent false alarms" yourself builds more trust than having it pulled out of you.
- **Pause after the key moment.** After the Tampered (Major) result appears in the demo, stop talking for two seconds. Let them look.
- **If you work as a team,** split it cleanly. For example: person 1 does the problem and the idea (Parts 1 and 2), person 2 the live demo (Part 4), person 3 security and results (Parts 3 and 5), and all of you take questions in your own area. Hand over with a sentence: "Now [name] will show it live."
- **Time yourself.** Rehearse at least twice with a timer. Cut words, not slides, if you run long.

## 8. The one-page cheat card (print it, keep it beside you)

- **What:** a secure evidence system for FIRs, statements and charge sheets (SIH26190, MHA).
- **Story:** a hash says "different"; Pramaan says what changed, how serious, when and who.
- **Verdicts:** Identical, Equivalent, Tampered (Major or Minor), Inconclusive. Plus Not supported for redacted copies.
- **Legal Hash:** F (31 fields, HMAC) + N (MuRIL, 256 bits, triplet-trained) + V (stamps, pHash) + S (SHA-256).
- **Security:** Lock (Argon2id + TOTP), Protect (AES-256-GCM + OpenBao), Seal (Ed25519 + RFC 3161 + write-once), Track (Merkle log), Verify.
- **Insider:** admin cannot read evidence, two-person rule, no delete, the log shows any rewrite.
- **Features:** QR-sealed copy + public check, tamper window, date checks, signed forensic report, Section 63 draft.
- **Data:** 230 synthetic documents, 19,680 samples, test set used once.
- **Results (test):**
  - 87.3% changed copies caught; 89.4% Major; 75.0% Minor;
  - 30.1% false alarm (validation 10.9%);
  - 89.4% changed field located;
  - SHA-256: 100% false alarm; plain AI: 94.9% false alarm.
- **Ablation:** F 68.2% → F+N 84.2% → F+N+V 87.3%.
- **Security tests:** 5 of 5 live attacks caught; ZAP 0 High, 0 Medium; 2,039 tests passed.
- **Speed:** 4.0 s per page (10.6 s with OCR), laptop CPU.
- **Limits:** simulated photos, English only, false alarms on new documents, pen marks missed, demo-grade timestamp service and key vault.
- **Demo:** warm up first · use the copy PDF on `/check` · never `down -v`.
