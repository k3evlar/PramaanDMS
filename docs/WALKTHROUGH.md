# Walkthrough: what Pramaan DMS does

A short tour of every feature built so far (Phases 1 to 24), what each one does, and where to see it. For step-by-step checks and the tests behind each feature, see `docs/TESTING_GUIDE.md`.

## 1. Start it

```
cd C:\ANSH\Work\Projects\Pramaan
docker compose up -d --wait
```

- Docker Desktop must be running first.
- Open **https://127.0.0.1:8443** in Chrome or Edge. The certificate is self-signed: choose Advanced, then Continue.
- The public copy check page is **https://127.0.0.1:8443/check** (no sign-in).
- Stop with `docker compose down`. Never use `down -v`: it deletes all evidence and data.

## 2. Who signs in

Five demo accounts, one per role. User names and passwords are in `data/demo_accounts.txt` (on this laptop only, never committed). The 6-digit code comes from an authenticator app, or from `.venv\Scripts\python tools\demo_code.py <user>`.

| Role | Demo user | What the role can do |
|---|---|---|
| Investigating Officer (IO) | USR-IO-4491 | Make cases, upload, read text, verify, ask for a QR-sealed copy |
| Supervisor | USR-SHO-1002 | Everything an IO can do, plus approve requests and issue QR-sealed copies |
| Court Clerk | USR-CLK-8821 | Verify copies only, see the change list for cases they belong to |
| Auditor | USR-AUD-3004 | Read the custody log and the transparency log, no document content |
| Admin | USR-ADM-0001 | Manage accounts, no access to evidence |

## 3. The features

### Evidence in

| Feature | What it does | Where to see it |
|---|---|---|
| Upload | Checks the file type by its bytes, size and pages. Scans it for viruses (ClamAV). Refuses PDF bombs. Takes a SHA-256 hash. | Case page, Upload |
| Write-once storage | The original is stored so it cannot be changed or deleted for 10 years (Object Lock). | Document page: lock mode and "retain until" date |
| Encryption at rest | Every file gets its own key. That key is wrapped by a master key held in OpenBao. Stored text and fingerprints in the database are encrypted too. | `docs/KEY_MANAGEMENT.md` |

### The AI check (Legal Hash)

| Feature | What it does | Where to see it |
|---|---|---|
| OCR | Reads the English text of each page. | Document page, Read text |
| Field extraction | Finds the critical fields: FIR number, dates, BNS sections, police station, names. Rules plus a trained tagger. | Document page, Fields |
| Verify | Compares a copy (PDF, scan or phone photo) with the stored original. Three parts: F (critical fields), N (the narrative wording, a trained model), V (stamps and signatures). | Verify Document |
| Verdict | Identical, Equivalent (same content, different format), Tampered (Major or Minor) or Inconclusive ("can't be sure"). An aid for the officer, not a legal ruling. | Verification page |
| Change view | Shows the original and the copy side by side, with each change boxed on both. | Verification page, click a change |
| Model integrity | The model registry (model hashes and thresholds) is signed. The app loads nothing if the signature or a model's hash does not check. | `app/legalhash/registry.py`, `docs/MODEL_CARD.md` |

### Sign-in and access

| Feature | What it does |
|---|---|
| Sign-in | Password (Argon2id), a 6-digit code (TOTP) and backup codes. Locks after 5 wrong tries. Secure session cookies. |
| Sessions | See your signed-in sessions and end any of them (Settings). |
| Access control | Every route checks the role and case membership. Anyone refused is logged. Full table: `docs/ACCESS_MATRIX.md`. |
| Two-person rule | Risky actions (key rotation, releasing a legal hold, archiving, granting high roles, password reset) need a second person to approve. Nobody approves their own request. |

### Proof that records were not changed

| Feature | What it does | Where to see it |
|---|---|---|
| Seal | Each fingerprint record is signed (Ed25519) and gets an RFC 3161 time-stamp. | Document page, Seal. Offline check: `tools/verify_seal.py` |
| Custody log | Every action (upload, read, verify, download, refusal) is an event with who, when and why. | Auditor: Custody log. Document page: Timeline |
| Transparency log | The custody events go into a signed Merkle tree (RFC 6962). A deleted or changed event is detected. A copy of the latest head is also kept outside the database. | Auditor: Ledger. Offline check: `tools/verify_ledger.py` |
| Legal hold and archive | A hold stops archiving. Releasing a hold or archiving needs two people. | Document page |

### Copies and investigation (new in Phases 23 and 24)

| Feature | What it does | Where to see it |
|---|---|---|
| QR-sealed copy | A Supervisor issues a PDF copy with a signed QR code and a copy ID (QC-XXXX-XXXX). An IO can ask for one. | Document page, QR-sealed copies |
| Public check | Anyone, with no account, uploads a photo or PDF of the copy. They get one fixed message, such as "This copy matches the sealed record." or "A critical field was changed." It never shows names, values or where the change is. | https://127.0.0.1:8443/check |
| Staff detail | A signed-in member of the case sees the full change list for each public check. | Document page, under the copy |
| Tamper window | When a change is found, shows the time between the last check that found the document unchanged and the first that found it changed. Lists who acted in that time, each event with its log proof. | Document page, Tamper window |
| Periodic re-check | Every hour the worker re-checks stored originals against their seals, which adds more checks to narrow the window. | Worker log, document timeline |

### Reports and screens (new in Phase 26)

| Feature | What it does | Where to see it |
|---|---|---|
| Forensic report | A signed PDF of one check: verdict, each change with old and new value, could-not-verify list, hashes, seal and time-stamp, custody history, tool versions, known error rates. Marked Restricted. | Document page, next to a checked copy; Reports |
| Section 63 draft | A PDF of the facts the system stores for one version, with the hash report. Every page says "DRAFT FOR OFFICER REVIEW. NOT A CERTIFICATE." The declarations and signatures are blank lines. IO and Supervisor only. | Document page, Reports section |
| Check a report | The server recomputes the PDF hash and checks the signature. Anyone with the PDF, its JSON and the public keys can check it offline with `tools/verify_report.py`. One changed byte fails. | Reports; the command line |
| Role dashboards | Each role sees its own real data: IO, Supervisor, Court Clerk, Auditor, Admin. | Dashboard |
| Approvals | Ask, approve, reject, withdraw, carry out, with expiry. Nobody approves their own request. | Approvals |
| Accounts | The Admin unlocks, disables, enables and asks for role changes. A role change does not change case membership. | Accounts |
| Audit log screen | The Auditor filters custody events, reads tree heads and alerts, runs a check, and checks the proof of one entry in the browser. | Audit log |

### Hardening

HTTPS with security headers and a content security policy. Rate limits on sign-in and the public check. Logs hide secrets. No caching of sensitive pages. A list of the 5,000 most common passwords is refused. Details: `docs/THREAT_MODEL.md` and `docs/ASVS_CHECKLIST.md`.

## 4. A 10-minute demo path

1. **Upload.** As the IO, open a case and upload `dataset_v3\base_docs\FIR-0038.pdf` as an FIR. Show the hash, the lock date and the seal.
2. **Read.** Run Read text. Show the extracted fields.
3. **Verify a changed copy.** Verify `dataset_v3\captures\photo_sim\FIR-0038\FIR-0038-ce452679d8_p1.jpg` and `_p2.jpg` (two page photos). The answer is Tampered (Major), with the report date boxed.
4. **Verify a good copy.** Verify `dataset_v3\captures\scan_sim\FIR-0038\FIR-0038-8bc99b3355.pdf`. The answer is Equivalent.
5. **Issue a QR-sealed copy.** As the Supervisor, issue a copy of FIR-0038 and download the PDF.
6. **Public check.** In a private window, open /check and upload that PDF: "This copy matches the sealed record."
7. **Tamper window.** Run `.venv\Scripts\python tools\demo_tamper_window.py` beforehand (about 10 minutes). It builds a case where a copy was found changed. Open that document and show the window and the people in it.
8. **Custody.** As the Auditor, show the custody log and check one event's log proof.

## 5. Known limits today

- **Photos can be Inconclusive.** On the validation set about 37% of copies were Inconclusive, mostly photos. This is by design: when a field cannot be read clearly, the answer is "can't be sure", not Tampered.
- **False alarms on new documents.** On the final test run (software-made scans and photos, not real ones), about 30 in 100 honest copies were called Tampered and about 24 in 100 more came back Inconclusive; about 13 in 100 changed copies were not reported as changed. On val the false alarm rate was 11 in 100. A Tampered verdict is a message for an officer to look at, not a finding. Numbers and causes: `docs/RESULTS.md` section 7.
- **Photo of an unchanged QR-sealed copy.** On the stack, phone-like photos of an unchanged copy gave "We could not check this copy" instead of a match. The PDF of the copy matches. Under review.
- **Staff verify of a QR-sealed copy** reads the QR block as a new stamp and says Tampered. The public check covers the QR block first; the staff check does not yet. Under review.
- **First check after a start is slow.** The worker loads the models on first use: about 100 seconds for a staff verify, about 3.5 minutes for a public check.
- **Not tested on a real phone yet.** Steps: `docs/TESTING_GUIDE.md` section 11g, item 10.

## 6. Not built yet

| Phase | What it adds |
|---|---|
| 28 | Paper draft, project report, user guide, demo data, backup and restore test, clean install |
