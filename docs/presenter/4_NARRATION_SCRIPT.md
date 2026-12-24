# Narration script for the live demonstration

This script matches the automatic run in `tools/live_demo/run_demo.mjs`, scene by scene. Each scene has what you see on screen and the words to say. Speak in your own voice: the lines are short on purpose, so you can change them.

**How to use it**
- Start the recording, then start the run. Each scene opens with a title card of about 3 seconds. Use it to say the first line.
- Wait times are real. The first OCR read and each check take 15 to 40 seconds. Use the "while it works" lines then. Do not stay silent.
- The run pauses 5 to 8 seconds on every result. Read the result aloud in that pause.
- The timings are a guide. Your own pace matters more.

**Rules for the words**
- Always say "tamper-evident": changes cannot be hidden, because they are detected.
- Say "draft for officer review" for the Section 63 output.
- Say "designed in line with" for the standards.
- Never claim that the system is perfectly safe, or that it has legal standing.
- Say the false alarm number yourself, before the panel asks (scene 6 and the closing).

---

## Opening (before scene 1, about 40 seconds)

**On screen:** the first title card, or the login page.

**Say:**
"Good morning. This is Pramaan DMS. Police and courts keep FIRs, witness statements and charge sheets as digital files, and they check them with a hash such as SHA-256.

A hash has two weaknesses. If you rescan or photograph an unchanged page, the hash changes, so an honest copy looks altered. And when the hash does change, it cannot tell you what changed.

Pramaan answers both. It tells an honest copy from an edited one, and it shows exactly what was edited and where. Everything you will see is running live on this laptop, with synthetic documents only. No real person or case is used."

---

## Scene 1: Sign in with two factors (about 1 minute)

**On screen:** title card, then the login page. The user name and password are typed, then the 6-digit code.

**Say:**
"Scene 1. Every account needs two things: a password, and a one-time code from an authenticator app. The second step cannot be switched off.

Passwords are stored with Argon2id, which is slow on purpose, so they are hard to crack. After five wrong tries the account locks for 15 minutes. A session ends after 15 idle minutes.

I am signing in as the Investigating Officer, the person who owns a case. There are five roles: Investigating Officer, Supervisor, Court Clerk, Auditor and System Admin. Each sees only what its job needs."

**Key point:** a stolen password alone is not enough.

---

## Scene 2: Create a case and add members (about 1 minute)

**On screen:** the Cases page. A case title is typed, the case is created, and two members are added.

**Say:**
"Scene 2. A case groups everything about one investigation. The server makes the case number.

Now I add two people: the Supervisor and the Court Clerk. Their roles come from their accounts, so I cannot give someone a role they do not have.

Only members can ever open this case. And one account can never be a member: the System Admin. The admin runs the system, but cannot read evidence. Keep that in mind, because we come back to it in scene 10."

**Key point:** need-to-know access, and the admin is kept out of evidence.

---

## Scene 3: Upload the original (about 1 minute 30 seconds)

**On screen:** the upload form with `FIR-0038.pdf`, then the document page. The write-once badge, the Seal box and the Custody section are highlighted.

**Say:**
"Scene 3. This is the moment the truth is fixed. I upload an original FIR.

In the few seconds this takes, the system scans the file for viruses and takes its SHA-256 fingerprint. It encrypts the file with its own key, and stores it in write-once storage. It signs it with Ed25519 and asks for a timestamp.

Look at the top box. 'Write-once, COMPLIANCE lock until' a date ten years from now. Until then nobody can delete or change this file. Not even the admin.

Here is the Seal: 'Signature checked, OK'. It proves what we received and when.

And here is Custody. The upload is already in the log, with the person, the time and a log number."

**Key point:** the original is fixed, encrypted, locked, signed and logged at the moment of upload.

---

## Scene 4: The system reads the document (about 1 minute)

**On screen:** the reading finishes ("466 words, 30 fields and 8 narrative entities fingerprinted"). The Critical fields list is shown. A field is clicked and its box lights up on the page.

**While it works (the first read is slow):**
"The system now reads the page with OCR. The first read after a start loads the AI models, so it takes a little longer."

**Say:**
"It found 30 critical fields and 8 narrative entities. These are the facts that matter in law: the FIR number, dates, law sections, names, amounts.

Each one is stored as an exact, keyed fingerprint. Not the text, a fingerprint. If anyone later changes a single digit in any of them, the fingerprint will not match.

When I click a field, its box lights up on the page. This is the place the check will look."

**Key point:** exactness for the legal facts. Learning is not trusted to decide whether two dates are equal.

---

## Scene 5: An honest copy is not a false alarm (about 2 minutes)

**On screen:** two checks. First the same file, which gives Identical. Then a scan, which gives Equivalent.

**Say:**
"Scene 5. Now I check copies against the original.

First, the very same file. Result: Identical. Same bytes, same SHA-256, decided in under a second.

Second, a scan of the same document. Every byte of this file is different, because it was scanned. A plain hash would say 'changed'. Watch what Pramaan says.

[while it reads] It reads the scan with OCR, compares it field by field with the original, and checks the story text and the stamps too.

Result: Equivalent. Same content, different format. No false alarm. That is the first thing a hash cannot do."

**Key point:** format changes are not tampering.

---

## Scene 6: The changed copy (about 3 minutes). The key moment

**On screen:** a phone photo of two pages is checked. The result is Tampered (Major). The What differs list shows Date of report, 08-10-2025 and 09-10-2025. The change is boxed on both pages. Then Run again.

**Say:**
"Scene 6, the key moment. This is a phone photo of a printout. Someone changed one digit of the date of report. Can the system see it through a camera photo?

[while it reads] The photo goes through the same pipeline: clean-up, OCR, then the comparison.

Result: Tampered, Major. And it does not just say 'something changed'. 'What differs': the Date of report. Original, 08-10-2025. Copy, 09-10-2025. One digit.

When I click it, the same spot is boxed in red on the original and on the copy, side by side. An officer sees the change in seconds, without reading both documents line by line.

Now Run again. A forensic tool has to give the same answer every time. 'Same result as the first run'. Every verdict stores the versions of the models, the rules and the thresholds, so it can be repeated.

I will be honest about accuracy now. On our held-out test, the system caught about 87 in 100 changed copies. But it also raised a false alarm on about 30 in 100 honest copies, higher than the 11 in 100 on validation. So a Tampered verdict means 'an officer should look', and the boxes make that look quick. We state this openly, and the report prints these error rates."

**Key points:** one digit, through a photo, explained and located. Say the false alarm number yourself.

---

## Scene 7: The signed forensic report (about 1 minute 30 seconds)

**On screen:** the Forensic report button, then Check signature ("Signature good"), then the report PDF opens in the browser.

**Say:**
"Scene 7. An officer needs something to hand to a supervisor or a court. One click makes a signed forensic report.

It holds the verdict, each change, the hashes, the seal, the custody history, the tool and model versions, and the known error rates. Every page is marked Restricted.

Check signature: 'Signature good. The stored PDF matches the signed manifest.' If one byte of this PDF is changed, the check fails. And anyone can check it offline with a small script and the public keys, without trusting our server.

The system also makes a Section 63 draft. It fills in only the facts the system holds, such as the hash and the times. Every declaration and signature line is left blank, and each page says 'Draft for officer review. Not a certificate.' The officer decides what to sign."

**Key point:** the output supports officer review. It claims no legal standing.

---

## Scene 8: QR-sealed copy and the public check (about 3 minutes)

**On screen:** the Officer asks for a copy. The Supervisor issues it. The PDF with a QR code opens. Then the public check page, and the answer. Then the staff view.

**Say:**
"Scene 8. Often a lawyer, a court or a citizen holds only a paper copy. They have no account and no access to the original file. How do they know the paper is genuine?

The Officer asks for an official copy and gives a reason. Only a Supervisor can issue it. I sign in as the Supervisor. The request is waiting. I press Issue.

Before issuing, the server checks that the stored original still matches its hash and seal. If it did not, no copy would be made.

Here is the copy: the same pages, plus a signed QR code and a copy ID in the corner. The QR holds a signed reference to the sealed record, not the document text.

Now the public page. No account, no sign-in. I send the copy.

[while it works] It reads the QR, checks its signature, finds the sealed record, and compares the page content with it. It compares the content, not just the QR.

The answer: 'This copy matches the sealed record.' One fixed message. The public never sees a name, a value, a page number or a case number. If the QR is forged, the answer is 'This QR code is not valid'. If a real QR is stuck on a different page, the content check catches it. That was 8 out of 8 in our test.

Back as the Supervisor: the page shows 'Public page said: This copy matches the sealed record.' Every public check is recorded."

**Key points:** one fixed message, no leaks, content compared and not only the QR.

**Known limit (say it if asked):** use the public page for QR copies. A staff check of a QR copy reads the QR block as a new stamp.

---

## Scene 9: The tamper window (about 1 minute 30 seconds)

**On screen:** the prepared case. The Tamper window panel shows the time range, the people and the events. Check log proof is pressed.

**Say:**
"Scene 9. A change has been found in a copy. The next question for an investigator is: when did it happen, and who had access?

This is a case prepared in advance, where a copy was found changed. The panel says: 'A change was found. It can have happened between' the last check that found the document unchanged, 'and' the first check that found it changed.

Below it, the people who acted in that time, and every event, each with a log number.

Check log proof: 'is in the tree of size 1993, and its head is signed'. So this list is itself backed by the transparency log.

One fair warning: the window shows access and time only. Being in the window is not proof of wrongdoing, and the screen says so. It narrows the question. It does not answer it alone.

We showed this works in a scripted scenario with known times. It has not been tested on real incidents."

**Key point:** it narrows 'everyone who ever touched it' to 'these people, in this time'.

---

## Scene 10: The insider cannot hide (about 2 minutes)

**On screen:** the Admin dashboard (no Cases menu). The evidence page is refused. The Auditor's Audit log, filtered on access.denied. The log check. The proof of one entry.

**Say:**
"Scene 10. Our threat model treats the insider as the most dangerous attacker. So we assume even the System Admin could be dishonest.

Here is the Admin's dashboard: accounts and service health. No Cases menu. Now the Admin opens the address of an evidence document: refused. And that attempt is logged.

Now the Auditor. The Auditor can read the logs but never the documents. I filter on access.denied. There is the Admin's refused attempt, with the route and the document.

Every action is also in a Merkle tree log, the same idea as Certificate Transparency. Run a check: the checker compares every database row with the signed log. 'The check found no problem.'

And I can check one entry. Entry 100: 'is in the log. The proof of 12 hashes leads to the root of the tree', and the tree head is signed. This check runs in the browser, so you do not have to trust our server.

Be precise about what this means. Someone with full database access can still edit a row. We cannot prevent that in software. We make sure it is detected. The next scene proves it."

**Key points:** prevention where it is possible, detection where it is not. Never claim the system cannot be attacked.

---

## Scene 11: Five real attacks on the live system (about 2 minutes)

**On screen:** the attack demo results page, one attack at a time, each marked CAUGHT.

**Say:**
"Scene 11. We ran five real attacks on this running system.

A. We edited a custody log row directly in the database, as someone with database access would. The log checker reported the edit.

B. We tried to delete a stored original, and to overwrite it. The write-once lock refused both. When we pointed the database at fake bytes, the live hash and seal check refused to issue a copy.

C. The Admin tried to open evidence. Refused three times, and each attempt was logged.

D. We swapped the AI model file, and then raised a threshold to hide edits. Both were refused, because the model registry is signed.

E. We made a forged QR code. The public page said 'This QR code is not valid.'

All five were caught. The script puts back every row it changed. And an automated security scan found no High or Medium issues, with 2,039 automated tests passing."

**Key point:** the claims are tested, not assumed.

---

## Closing (about 1 minute)

**On screen:** the end card.

**Say:**
"To sum up. Pramaan does three things a hash cannot. It tells an honest copy from an edited one. It shows what changed, from what to what, and where. And it keeps a record that is tamper-evident, even against an insider.

What we are proud of: on new test documents it caught about 87 in 100 changed copies, and it named the changed field about 89 times in 100. Every existing method we compared either flagged almost everything or missed most changes.

What we are honest about: it raised false alarms on about 30 in 100 honest copies. All scan and photo results come from simulated captures, because our real capture set was cut. It handles English only, and it does not catch pen marks. So it supports an officer's review. It does not replace it.

Next steps: real phone captures, lower false alarms, Hindi, and a link to CCTNS and e-Sakshya. Thank you. We are happy to take questions."

---

## Quick answers to likely questions

| Question | Short answer |
|---|---|
| Why not just use an AI model to compare? | A plain AI similarity flagged 94.9 in 100 honest copies. It cannot tell a one-digit change from noise. So exact fingerprints handle facts, and the AI handles wording only. |
| Does it have legal standing? | No legal standing is claimed. It is designed in line with standards such as ISO/IEC 27037, and the Section 63 output is a draft for officer review. |
| Why is the false alarm rate so high? | The thresholds were chosen on 6 validation documents and did not carry over fully to 6 new ones. We did not re-tune on the test set, because that would no longer be a test. This is the first thing we would fix. |
| Did you test real photos? | No. Scan and photo results are simulated by software. The real capture set was cut for time. |
| Can an admin cheat? | The admin cannot read evidence. An insider with full database access could edit data, but the edit is detected. We say detected, not prevented. |
| Does it work in Hindi? | Not yet. The model it is built on supports Indian languages, so it is the first extension. |
| What if the original was already false? | The system checks copies against the original. It cannot tell whether the original was true when uploaded. |

Full answers are in `docs/presenter/3_PRESENTATION_PLAN.md`.
