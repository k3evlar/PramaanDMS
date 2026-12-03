# Testing guide: every built component

How to start Pramaan DMS and check, by hand and with the automated tests, each part built in Phases 1 to 24. Each section says what the part does, how to try it, what you should see, and which tests cover it.

Time needed: about 45 minutes for the hand checks, plus about 10 minutes for the full automated run.

Commands are for PowerShell in the project folder. `pytest ...` below is short for `.venv\Scripts\python -m pytest ...`.

## 0. Start the system

```
cd C:\ANSH\Work\Projects\Pramaan
docker compose up -d --wait            # starts all 8 services (plus 3 short setup jobs), waits until healthy
docker compose ps                      # every service should say "healthy"
docker compose exec api python -m app.health_cli    # all dependency checks "ok"
```

Then open **https://127.0.0.1:8443** in Chrome or Edge. The certificate is self-signed: choose Advanced, then Continue (README.md, Security).

**Notes:**
- **Starting:** Docker Desktop must be running first.
- **Rebuilding after code changes:**
  ```
  docker build -f docker/api.Dockerfile --target api -t pramaan-api:dev .
  docker build -f docker/api.Dockerfile --target worker -t pramaan-worker:dev .
  docker build -t pramaan-frontend:dev frontend
  docker compose up -d --wait
  ```
  This is D135: `docker compose build` asks for an extra permission on this Docker version.
- **Stopping:** `docker compose down` stops the services and keeps all data.
- **Never** run `docker compose down -v`: it deletes the stored evidence, the database and the queue.

## 1. Accounts for testing

`data/demo_accounts.txt` holds five demo accounts. The file is git-ignored and stays on this laptop.

| User | Role | Use it to test |
|---|---|---|
| USR-IO-4491 | Investigating Officer | Cases, upload, OCR, verify |
| USR-SHO-1002 | Supervisor | Approvals, upload |
| USR-CLK-8821 | Court Clerk | Verify only |
| USR-AUD-3004 | Auditor | Custody log, no documents |
| USR-ADM-0001 | Admin | Accounts, no evidence |

**To sign in:**
1. Copy the user name and password from the file.
2. For the 6-digit code, use either:
   - an authenticator app on your phone, with the account's TOTP secret added; or
   - on the laptop: `.venv\Scripts\python tools\demo_code.py USR-IO-4491`, which prints the current code.

**Be careful with demo accounts:**
- **Five wrong tries in a row lock an account for 15 minutes.** To unlock:
  `docker compose exec api python -m app.auth.cli unlock USR-IO-4491`
- **Changing a demo password in Settings** means the file is out of date. Write the new password into the file yourself.

To sign in as two people at once (needed for approvals), use one normal window and one private (InPrivate or Incognito) window. Each window holds its own session.

## 2. Sign-in (Phase 16)

**What it does:** every account needs a password and then a code from an authenticator app. Other protections:
- wrong tries lock the account;
- a session ends after 15 idle minutes, or 8 hours after sign-in.

**Try it:**
1. **Normal sign-in.** Sign in as USR-IO-4491: user name and password, then the code. You land on the Cases page.
2. **Wrong password.** Sign out, then sign in with a wrong password. You see "The user name or password is wrong." An unknown user name gives the same message.
3. **Wrong code.** Enter the right password, then `000000` as the code. You see "The code is wrong or was already used."
4. **Replay.** Sign in, sign out, and sign in again within 30 seconds using the same code. It is refused; each code works once.
5. **Lockout** (optional). Use USR-CLK-8821, then unlock it with the command in section 1.
   - Five wrong passwords lock the account.
   - The sixth try, even with the right password, says the account is locked.
6. **Sign out on all devices.** Sign in as the same user in two windows. In one window, open the account menu (top right) and choose "Sign out on all devices". The other window goes back to the sign-in page on its next action.
7. **Idle timeout** (slow). Leave a signed-in window alone for 16 minutes, then click anything. You are sent back to sign in.

**Automated tests:** `pytest tests/app/test_auth.py tests/app/test_auth_races.py -q`
- 49 tests.
- They cover lockout, expiry, replay, CSRF, cookie flags, the forced password change after a reset, and requests sent at the same moment.

## 3. Cases and members (Phase 5, checks from Phase 17)

**What it does:**
- A case is visible only to its members.
- An Investigating Officer creates cases and adds members.
- A member must be a real account, added with that account's role.

**Try it** (as USR-IO-4491):
1. **Create a case.** Cases, type a title, Create case. The new case opens and shows a case number like `PRM-2026-XXXXXXXX`.
2. **Add a member.** In the case, add `USR-CLK-8821` with role Court Clerk. It is accepted.
3. **Role must match.** Add `USR-CLK-8821` as Investigating Officer. It is refused, because that account's role is CLERK.
4. **Cases are private.** Sign in as USR-SHO-1002. That case is not in their list.

**Automated tests:** `pytest tests/app/test_intake_api.py tests/app/test_ui_endpoints.py tests/app/test_access.py -q`

## 4. Upload and write-once storage (Phase 5)

**What it does:**
- Checks the file: type by its first bytes, size, and page count.
- Takes a SHA-256 hash at intake.
- Stores the original in storage that refuses changes and deletes for 10 years.
- Records a custody event for every upload.

**Try it** (as USR-IO-4491, in your case):
1. **Upload a document.** Upload `dataset_v3\base_docs\FIR-0038.pdf` as type FIR. The document page shows:
   - the SHA-256;
   - the size and page count;
   - lock mode COMPLIANCE;
   - a "retain until" date 10 years ahead.
2. **Check the hash.** Compare it with `certutil -hashfile dataset_v3\base_docs\FIR-0038.pdf SHA256`. They match.
3. **Wrong file type.** Upload a `.txt` file renamed to `.pdf`. It is refused with a clear message.
4. **Wrong role.** Sign in as USR-CLK-8821, a member of the case. There is no upload option, and the API refuses one.

**Automated tests:** `pytest tests/app/test_intake_api.py tests/app/test_filetypes.py tests/app/test_storage.py -q`. Against the real storage, see section 13.

## 5. OCR and field extraction (Phases 6, 7, 13)

**What it does:**
- The worker reads the text from each page.
- It extracts the critical fields: FIR number, dates, sections, names and so on.
- Rules and a trained tagger model are combined for the extraction.

**Try it** (as USR-IO-4491, on the uploaded FIR-0038):
1. Start the OCR job on version 1. It moves from queued to done, usually under a minute.
2. Open the extracted fields: FIR number, dates, BNS sections, police station, names. Each has a confidence.

**Automated tests:** `pytest tests/app/test_ocr.py tests/app/test_ocr_jobs.py tests/app/test_preprocess.py tests/app/test_fields.py tests/app/test_normalize.py tests/app/test_tagger_merge.py -q`

## 6. Verify with the Legal Hash (Phases 8, 12, 14, 15)

**What it does:** compares a copy with the stored original, using three parts:
- **F:** the critical fields.
- **N:** the narrative wording (a trained model).
- **V:** stamps and signatures.

It answers Identical, Equivalent (same content, for example a scan or photo), Tampered (Major or Minor) or Inconclusive. The answer is an aid to investigation, not a legal ruling.

**Try it:**
1. As USR-IO-4491, upload the original named in the table below.
2. Open Verify Document, choose the document and version 1, and upload the copy.
3. Copies with two files are two page photos: select both, page 1 first.

All copy paths are under `dataset_v3\`. These 11 copies were run end to end on this system in Phase 15, with the results shown.

| Original to upload | Copy to verify | What was done to it | Expected answer |
|---|---|---|---|
| `base_docs\FIR-0038.pdf` | `tampered\FIR-0038\FIR-0038-8bc99b3355.pdf` | nothing (digital copy) | Identical |
| same | `captures\scan_sim\FIR-0038\FIR-0038-8bc99b3355.pdf` | nothing, simulated scan | Equivalent |
| same | `captures\photo_sim\FIR-0038\FIR-0038-8bc99b3355_p1.jpg` + `_p2.jpg` | nothing, simulated phone photo | Equivalent |
| same | `captures\photo_sim\FIR-0038\FIR-0038-ce452679d8_p1.jpg` + `_p2.jpg` | date of report changed | Tampered (Major), date boxed |
| same | `captures\photo_sim\FIR-0038\FIR-0038-d2d608813d_p1.jpg` + `_p2.jpg` | negation added to the narrative | Tampered (Major) |
| same | `captures\scan_sim\FIR-0038\FIR-0038-f2bcfa6bdf.pdf` | stamp removed | Tampered (Major), stamp boxed |
| `base_docs\FIR-0010.pdf` | `tampered\FIR-0010\FIR-0010-02ddb9a5e5.pdf` | signature swapped | Tampered (Major) |
| same | `captures\scan_sim\FIR-0010\FIR-0010-ce076e0575.pdf` | one modal verb in the narrative changed | Tampered (Minor) |
| same | `tampered\FIR-0010\FIR-0010-60fa8a6f8a.pdf` | names in capitals only | Equivalent |
| `base_docs\STM-0052.pdf` (type: statement) | `captures\photo_sim\STM-0052\STM-0052-e08ee5dee1_p1.jpg` + `_p2.jpg` | court stamp added | Tampered (Major) |
| same | `tampered\STM-0052\STM-0052-8498d0605c.pdf` | sentence added | Tampered (Minor) |

**What you should see:**
- **Pick the matching original.** A copy is always compared with the document you chose, so check a copy of FIR-0038 against FIR-0038. Upload each original with its real type: `FIR-...` is FIR, `CS-...` is Charge sheet, `STM-...` is Statement.
- **Photos can say Inconclusive.** When a field on a photo cannot be read clearly, the answer is Inconclusive ("can't be sure"), not Tampered. On the validation set about 37% of copies were Inconclusive, mostly photos.
- **Timing:** a copy that needs reading takes about 12 to 18 seconds. The first verify after the worker starts takes about 100 seconds while it loads the models.
- **Results** for an original you upload fresh should match the table.
- **Re-run:** gives the same result.

**Automated tests:** `pytest tests/app/test_verify_api.py tests/app/test_verify_rules.py tests/app/test_verdict.py tests/app/test_narrative.py tests/app/test_visual.py tests/app/test_runtime.py -q`

## 7. Change view (Phase 9, 15)

**What it does:** shows the original and the copy side by side, with each change boxed on both pages.

**Try it:**
1. Open the Tampered (date changed) result from section 6.
2. The changes list names "date of report".
3. Clicking it shows the box on both pages, and the copy opens at the same page.
4. On a phone-width window (or Chrome's phone view, F12 then the phone icon), the page fits with no sideways scrolling.

**Automated tests:** `pytest tests/app/test_change_view_api.py -q` and the frontend tests (section 12).

## 8. Who sees what (Phase 17)

**What it does:**
- Each role sees only what it needs.
- Refused access is written to the custody log.
- The full table is in `docs/ACCESS_MATRIX.md`.

**Try it:**
1. **Court Clerk** (add USR-CLK-8821 to your case first). Can open the case's documents and verify copies; cannot upload.
2. **Auditor** (USR-AUD-3004). Sees no documents. Open `https://127.0.0.1:8443/api/documents/<document id>` in the address bar (the ID is in the document page's address): you get `{"error":"not_a_member", ...}` or `role_not_allowed`.
3. **Admin** (USR-ADM-0001). The web app shows the Admin like an Auditor, because the Admin screens come in Phase 26.
   - `https://127.0.0.1:8443/api/admin/users` lists the accounts, with no password data.
   - `https://127.0.0.1:8443/api/documents/<document id>` is refused, and the refusal is logged.
4. **Outsider.** USR-SHO-1002, not a member of your case, opening the same document address is refused.

**Automated tests:**
- `pytest tests/app/test_access.py tests/app/test_access_matrix.py -q`
- 229 tests send every API route as every role and check each cell of the access matrix.

## 9. Custody log (Phases 5 to 17)

**What it does:** records who did what, when and from where:
- uploads, views, verifies;
- sign-in steps;
- refusals;
- approvals.

It never stores document content. Only Auditors read it.

**Try it** (as USR-AUD-3004), open these addresses:
1. `https://127.0.0.1:8443/api/custody/events?limit=50` shows the newest events.
2. `https://127.0.0.1:8443/api/custody/events?event_type=access.denied` shows the refusals from section 8, including the Admin's.
3. `https://127.0.0.1:8443/api/custody/events?event_type=auth.` shows every sign-in step: wrong passwords, locks, codes.
4. `https://127.0.0.1:8443/api/custody/events?actor=USR-IO-4491` shows one person's actions.

Each search is itself logged as `custody.searched`. The timeline screen per document comes in Phase 21.

## 10. Two-person approvals (Phase 17)

**What it does:** sensitive actions need two different people.
- **Account actions** (granting the Supervisor or Admin role, resetting a lost password or phone):
  - An Admin asks.
  - A different Supervisor or Admin approves.
  - The Admin who asked carries it out, once, within 24 hours.
- **Resets:** the temporary password comes in two halves, one per person. Neither can sign in as the user alone, and the user must change it at first sign-in.

There is no screen yet (Phase 26), so use the browser console:
- Sign in as **USR-ADM-0001** in one window and **USR-SHO-1002** in a private window.
- In each, press **F12** and open **Console**.
- Paste this helper first, in both windows:

```js
const api = (path, body) => fetch('/api' + path, {method: body === undefined ? 'GET' : 'POST',
  headers: {'Content-Type': 'application/json', 'X-Pramaan-CSRF': '1'},
  body: body === undefined ? undefined : JSON.stringify(body)}).then(r => r.json()).then(j => (console.log(j), j));
```

**Try it:**
1. **Admin window, ask:**
   `api('/approvals', {action: 'role.grant', target: 'USR-CLK-8821', params: {role: 'SUPERVISOR'}, reason: 'Testing the two-person rule'})`
   You get `status: "pending"`. Note its `id`.
2. **Admin window, approve your own request:** `api('/approvals/<id>/approve', {note: ''})`. Refused: `own_request`.
3. **Supervisor window, list and approve:**
   - `api('/approvals?status=pending')` shows the request with `you_may_decide: true`.
   - `api('/approvals/<id>/approve', {note: 'ok'})` gives `status: "approved"`.
4. **Supervisor window, carry out:** `api('/approvals/<id>/execute', {})`. Refused: only the person who asked.
5. **Admin window, carry out:**
   - `api('/approvals/<id>/execute', {})` gives role SUPERVISOR.
   - Running it again is refused; it works once.
6. **Put the role back** (Admin window): `api('/admin/users/USR-CLK-8821/role', {role: 'CLERK'})`

Don't test `account.reset` on a demo account: it clears that account's phone setup and password. The automated tests and the Phase 17 stack check cover it.

**Automated tests:** `pytest tests/app/test_approvals.py -q`

## 11. Model integrity (Phase 15)

**What it does:**
- The Legal Hash models and thresholds are listed in a signed registry (`app/legalhash/model_registry.json` and `.sig`).
- The worker refuses to verify if a model file is swapped or a threshold is edited.

**Try it** (safe; it does not touch the running stack):
`pytest tests/app/test_registry.py tests/app/test_runtime.py -q`
These tests:
- edit a threshold;
- change a hash;
- swap and remove model files;
- use another signing key;
and check that every case is refused.

## 11b. Encryption at rest and keys (Phase 18)

**What it does:**
- Every stored file (originals, verify copies, cleaned page images) is encrypted with its own key before it reaches storage.
- Database rows that repeat document content are encrypted the same way: OCR text, extracted fields and fingerprint records.
- The keys are wrapped by a master key that never leaves OpenBao.
- Rotating that master key needs two people. Every key use is logged.

**Try it:**
1. **Stored files are unreadable.** After uploading a document, run this in PowerShell. It reads every stored file straight from storage, without decrypting:
   ```
   docker compose exec -T api python -c "from app.config import load_settings; from app.evidence.storage import S3ObjectStore; s=S3ObjectStore.from_settings(load_settings()); p=s._s3.get_paginator('list_object_versions'); [print(v['Key'][:40], s.read(v['Key'], v['VersionId'])[:8]) for pg in p.paginate(Bucket=s.bucket) for v in pg.get('Versions', [])]"
   ```
   ✅ Every line ends with `b'PRMENC1
'` (the encryption header), never `b'%PDF-'`.
2. **The app still shows them.** Open the document page as USR-IO-4491. ✅ The page image appears, decrypted for an allowed reader.
3. **The database holds no document text.** Run:
   ```
   docker compose exec -T postgres pg_dump -U pramaan_admin -d pramaan --data-only --schema=pramaan | findstr /i Rajkhet
   ```
   ✅ No output: the place name from FIR-0038 is not in any table.
4. **Key use is logged.** Open this address as USR-AUD-3004: `https://127.0.0.1:8443/api/custody/events?event_type=key.` ✅ After a rotation, a `key.rotated` event appears. Every wrap and unwrap is in the `key_usage` table:
   ```
   docker compose exec -T postgres psql -U pramaan_admin -d pramaan -c "select operation, count(*) from pramaan.key_usage group by 1"
   ```
5. **Rotation needs two people.** In the browser console (section 10):
   1. Admin window: `api('/approvals', {action: 'key.rotate', target: 'pramaan-kek', reason: 'Testing key rotation'})`
   2. Supervisor window: `api('/approvals/<id>/approve', {note: 'ok'})`
   3. Admin window: `api('/approvals/<id>/execute', {})`
   ✅ The result shows the new key version and how many data keys were re-wrapped. Every page still opens.
6. **Keys survive a restart.**
   1. Run `docker compose down`, then `docker compose up -d --wait`.
   2. ✅ `docker compose logs openbao-init` shows "unsealed" and "ready", and documents still open.

**Automated tests:**
- `pytest tests/app/test_crypto.py tests/app/test_crypto_dbfield.py tests/app/test_crypto_rotate_migrate.py tests/app/test_bao_bootstrap.py -q`
- Background: `docs/KEY_MANAGEMENT.md`.

## 11c. Seals and time-stamps (Phase 19)

**What it does:**
- Every new document version gets a signed intake record: IDs, the file's SHA-256, size, uploader, time and storage place. No document content.
- The signature is made by a key inside OpenBao. Anyone with the public key can check it offline.
- The worker also gets a time-stamp token (RFC 3161). The default time-stamp service is a **local test TSA, not a trusted authority**. It is a demo stand-in because the back end has no internet.
- If the time-stamp service is down, the upload still works and the seal shows "Timestamp pending".

**Try it:**
1. **A new upload is sealed.** Sign in as USR-IO-4491, upload FIR-0038.pdf into a case, open the document. ✅ A "Seal" box shows "Sealed", "Signature checked: OK (Ed25519, key version N)" and, after a few seconds, the time-stamp time and "local test TSA, not a trusted authority".
2. **An older document says so.** Open a document uploaded before Phase 19. ✅ It shows "Not sealed (stored before sealing existed)".
3. **Check a seal offline.** In the browser console (section 10), run `api('/documents/<id>/versions/1/seal')` and copy the answer into a file `seal.json`. Open `https://127.0.0.1:8443/api/seal/public-keys` (no sign-in needed) and save `seal_key.versions[0].public_key_pem` as `key.pem`, and the two TSA certificates as `tsa.pem` and `ca.pem`. Then in PowerShell:
   ```
   .venv\Scripts\python tools\verify_seal.py --seal seal.json --public-key key.pem --tsa-cert tsa.pem --root-cert ca.pem
   ```
   ✅ It prints `signature OK`, `time-stamp OK` and `OK`. Now change one number in `record` inside `seal.json` and run it again. ✅ It prints `FAILED: the signature does not match the record`.
4. **The time-stamp service can be down.** Run `docker compose stop tsa`, upload another document. ✅ The upload works and the Seal box says "Timestamp pending". Run `docker compose start tsa`. ✅ Within a minute the box shows the time-stamp (the page asks again every 5 seconds).
5. **Seals are append-only.** Run:
   ```
   docker compose exec -T postgres psql -U pramaan_admin -d pramaan -c "set search_path=pramaan; set role pramaan_app; update seals set key_version = 9"
   ```
   ✅ `permission denied for table seals`.
6. **Rotating the seal key needs two people.** As in section 11b, with target `pramaan-seal`. ✅ The result shows the new key version. Old seals still show "Signature checked: OK"; a new upload uses the new version.
7. **Who can look.** ✅ An Auditor and an Admin get 403 on the seal endpoint; a Court Clerk who is a member of the case can read it; without a session it is 401.

**Queue a stuck seal again:** `docker compose exec api python -m app.seal.requeue`.

**Automated tests:**
- `pytest tests/app/test_seal.py -q` (needs the `openssl` program on the PATH; Git for Windows has one)
- Background: `docs/KEY_MANAGEMENT.md` section 10.

## 11d. Transparency log (Phase 20)

1. Sign in as the Auditor. `GET /api/ledger/tree-head` gives a signed tree head. `POST /api/ledger/check` gives `ok: true`.
2. As an IO, `GET /api/ledger/tree-head` is refused (403).
3. Edit a custody row as the database admin (`docker compose exec -T postgres psql -U pramaan_admin -d pramaan`, table `pramaan.custody_events`). `POST /api/ledger/check` gives `row_edited`. Delete a row: `row_deleted`. The app login cannot do either.
4. Save `/ledger/proof/inclusion?index=0` and `/ledger/public-keys` to files and run `python tools/verify_ledger.py inclusion --proof p.json --pubkey k.json`. It prints OK. (`--pubkey` should be a key file you saved earlier or got from another channel; `--keys` still works and warns.) Change one character in the proof: FAIL.
5. A dated file appears in `data/sth_exports`. `python tools/verify_ledger.py export --file <file> --pubkey k.json` prints OK, and with `--kept <an older file or data/sth_exports/heads.jsonl>` it also compares with the head you kept. `data/sth_exports/heads.jsonl` gets one line per new tree head.
6. Alerts stay after a restore. That is expected (the table is append-only).

## 11e. Custody, legal hold, archive (Phase 21)

1. Upload a document as an IO. Open it in the web app: the Custody section lists its events with labels, time, user and a log number.
2. As an Auditor, `GET /api/documents/{id}/custody` works without being a case member. As an Admin it is refused (403).
3. As the IO, place a legal hold with a reason. Ask to archive: refused while the hold is active.
4. Ask to release the hold (`POST /api/approvals`, action `legal_hold.release`, target the hold id, `case_id`). Approve it as the same IO: refused. Add a Supervisor to the case, approve as that Supervisor, carry it out as the IO.
5. Ask to archive (`document.archive`, target the document id), approve as the Supervisor, carry out as the IO. The page shows "Archived". It still opens and verifies. Adding a version gives 409.
6. `DELETE`, `PUT` and `PATCH` on any route give 404 or 405.
7. Automated: `pytest tests/app/test_custody_phase21.py tests/app/test_access_matrix.py`.

## 11f. Hardening (Phase 22)

Run these from a terminal. `-k` accepts the local self-signed certificate.

1. **HTTPS only.** `curl -sI http://127.0.0.1:8080/` shows `301` and a `Location: https://127.0.0.1:8443/` line. `curl -skI https://127.0.0.1:8443/` shows the headers: Content-Security-Policy, Strict-Transport-Security, X-Content-Type-Options, Referrer-Policy, Permissions-Policy, Cross-Origin-Opener-Policy. Check an API answer too: `curl -skI https://127.0.0.1:8443/api/auth/me` (status 401, the same headers, `Cache-Control: no-store`).
2. **Old TLS refused.** `curl -sk --tlsv1.1 --tls-max 1.1 https://127.0.0.1:8443/` fails; `curl -sk --tlsv1.2 https://127.0.0.1:8443/` works.
3. **Rate limit.** Send ten wrong sign-ins quickly with a made-up user name: `for i in $(seq 1 12); do curl -sk -o /dev/null -w "%{http_code} " -H "X-Pramaan-CSRF: 1" -H "Content-Type: application/json" -d '{"username":"nobody.here","password":"not-a-real-password"}' https://127.0.0.1:8443/api/auth/login; done` gives `401` for the first nine and then `429`. Wait a minute before the next test.
4. **Virus scan.** The EICAR test string is never kept in a file in this project (your antivirus would remove it). Use the automated test, which builds it in memory: `.venv\Scripts\python -m pytest -q tests/app/test_hardening.py -k "infected or quarantined"`. On the running stack the same check was done in Phase 22 (PROGRESS.md): the file was refused with `virus_found` and is in the `pramaan-quarantine` bucket, encrypted.
5. **Malformed files.** Upload a PDF that you cut in half with any tool (or a text file renamed `.pdf`). The answer is a plain message (`malformed` or `unsupported_type`), never an error page.
6. **Your own sessions.** Sign in on two browsers. In the console of the first, run `api('/auth/sessions')` to see both, then end the other one with `api('/auth/sessions/<id>/end', {current_password: '...'})`. The second browser is signed out. There is no screen for this yet.
7. **Sign out clears the browser.** The response of Sign out carries `Clear-Site-Data: "cache", "storage"` (browser developer tools, Network tab).

## 11g. QR-sealed copies and the public check (Phase 23)

Use a demo case with a sealed document that has been read (Verify works on it). The demo Supervisor is the SHO account, the IO and the Court Clerk are members of the case. Open https://127.0.0.1:8443 (accept the self-signed certificate).

1. **Issue.** Sign in as the Supervisor. Open the document. Under "QR-sealed copies" give a reason and choose "Issue a QR-sealed copy". A copy ID such as `QC-XXXX-XXXX` appears with a "Download PDF" link. Open the PDF: the pages are unchanged, with a square QR and the text "QR-sealed copy, ID, Issued <date>" in the bottom right margin.
2. **Who may issue.** Sign in as the IO: the page offers "Ask a Supervisor for a copy" and no Issue button. Ask. As the Supervisor, the request shows with Issue and Decline. As the Court Clerk there are no buttons, but the copies list and the download work. `docker compose exec` is not needed: through the API, `POST /api/documents/<id>/versions/1/qr-copies` as the IO or the Clerk gives 403.
3. **Public check, no sign-in.** In a private window open https://127.0.0.1:8443/check. Choose the downloaded PDF, press "Check this copy". After up to a minute you see "This copy matches the sealed record." and the copy ID.
4. **Pen edit.** Print the PDF (or open it and screenshot it), change one digit of the FIR number with a pen, photograph or screenshot each page, and send the pictures to the public page. You see "A critical field was changed." and nothing else (no field name, no value, no page).
5. **What staff see.** Sign in as the Court Clerk, open the document, under the copy choose "Full change list" next to that public check. The verification screen names the field, the page and where it is.
6. **Forged QR.** Make a QR with any text, or edit one character of a real QR's text, put it on a page, send it. You see "This QR code is not valid." A page with no QR gives "No QR code was found on this page."
7. **Replayed QR.** Put the QR of a real copy on a different document's page (or edit a different document's picture) and send it. You see "A critical field was changed." The QR is good, but the page under it is not the sealed one.
8. **The log.** As the Auditor, `GET /api/custody/events?event_type=public.verified` lists every check with the outcome and a short keyed hash of the address (no address, no file name). `qr_copy.requested`, `qr_copy.issued`, `qr_copy.declined` and `qr_copy.downloaded` are there too.
9. **Rate limit.** Send eleven photos quickly from one address: from the sixth within a minute the answer is "Too many checks from this address" (429).
10. **On a real phone (pending the owner, not done by the build).** On the laptop run `python tools/setup_env.py --lan-ip <laptop Wi-Fi address>` once, then `PRAMAAN_LAN_IP=<address> docker compose -f docker-compose.yml -f docker/compose.phone.yml up -d --wait`. On a phone on the same Wi-Fi open `https://<address>:8443/check` and accept the certificate warning. Print the copy PDF on paper. Photograph each printed page with the "Take a photo" button and press "Check this copy": expect the matching message. Then change one digit of the FIR number on the print with a pen, photograph again: expect "A critical field was changed." Note the phone model, the light, and whether the QR was read first time. Stop the overlay afterwards with `docker compose up -d --wait`. Record the result in `PROGRESS.md` under Phase 23, "Works end to end on a real phone".
11. **Automated:** `.venv\Scripts\python -m pytest -q tests/app/test_qr_copy.py tests/app/test_access_matrix.py` (fast, a fake reader for the page text, the real QR). `tests/app/test_qr_copy_real.py` uses the real OCR and the Legal Hash models and takes about 5 minutes; it needs `python app/legalhash/ocr_models.py fetch .tools/ocr-models` once and is skipped without the models. Front end: `Set-Location 'C:\ANSH\Work\Projects\Pramaan\frontend'; npx vitest run src/pages/public src/pages/live/QrCopiesPanel.test.tsx`.

## 11h. Tamper window (Phase 24)

Needs a case with a sealed, read document and a QR-sealed copy that a check found changed (section 11g, steps 1 to 4). Or run the demo script, which does all of it in a new case: `.venv\Scripts\python tools\demo_tamper_window.py` (about 10 minutes; the public checks are slow). Both the demo script and the web app below read the same window.

1. **The window.** Open the document in the web app as the Court Clerk, IO or Supervisor of the case. The "Tamper window" panel says "A change was found. It can have happened between <time> and <time>", names the check at each end (for example "a copy checked on the public page, found unchanged" and "a copy checked on the public page, found a change (copy QC-...)"), lists the people who acted in that time and the events with their times. A document no check has found changed says so and lists the checks made.
2. **A copy's own window.** In the panel choose "copy QC-..." in "Show the window for". The window is made from the checks that name that copy only.
3. **Log proof.** Each event shows "log #N, tree size M", or "not yet in the log" for the first 10 to 20 seconds. Press "Check log proof": it says "Entry N is in the tree of size M, and its head is signed." To check it without trusting the server, as the Clerk run `GET /api/documents/<id>/tamper-window/proofs/<event id>` (browser console: `fetch(...).then(r => r.json())`), save the JSON to `proof.json`, save the public key from `GET /api/ledger/public-keys` to `key.json` (do this once, in advance, and keep it) and run `.venv\Scripts\python tools\verify_ledger.py inclusion --proof proof.json --pubkey key.json`. It prints "entry N is in the tree of size M ... is signed".
4. **No good check before.** A new document whose first check is bad has a window that starts when it was sealed. The panel says so ("No earlier check found the document unchanged, so the window starts when the version was sealed").
5. **Periodic re-check.** In `docker compose logs worker` look for `pramaan.integrity_recheck` once an hour: "N checked: N equivalent, 0 tampered, 0 inconclusive". Each is a custody event "Stored original re-checked (periodic)" in the document's timeline. To run one now: `docker compose exec worker python -c "from app.worker import celery_app; print(celery_app.send_task('pramaan.integrity_recheck'))"`.
6. **Who may read.** An Auditor can read any window (`GET /api/documents/<id>/tamper-window`). An Admin, or an IO of another case, gets 403, and the refusal is in the custody log. Every read is a custody event "Tamper window viewed".
7. **Automated:** `.venv\Scripts\python -m pytest -q tests/app/test_tamper_window.py tests/app/test_access_matrix.py`. Front end: `Set-Location 'C:\ANSH\Work\Projects\Pramaan\frontend'; npx vitest run src/pages/live/TamperWindowPanel.test.tsx`.

## 11i. Reports and the role screens (Phase 26)

Needs the stack up and a case with a read document and a checked copy. Or run the demo script, which does it all in a new case: `.venv\Scripts\python tools\demo_reports.py` (about 10 minutes, mostly reading and checking). It saves the PDFs, the JSON of each report and the public keys under `analysis\phase26\`.

1. **Forensic report.** As the IO, Supervisor or Court Clerk of the case, open a document and press "Forensic report" next to a checked copy (or open the result page and press it there). The PDF has the verdict, each change with the old and new value, the could-not-verify list, the hashes of the original and the copy, the seal and the time-stamp (with "local test TSA, not a trusted authority"), the custody history, tool and model versions, thresholds, the known error rates and the limits paragraph. Every page says "Restricted: contains case content", the report ID and "Page n of N". Asking for the same report again opens the first one.
2. **Section 63 draft.** As the IO or Supervisor, press "Section 63 draft" on the version. Every page has "DRAFT FOR OFFICER REVIEW. NOT A CERTIFICATE." The last page is the "Hash report". Every declaration, name, designation, signature and place is a blank line. A Court Clerk has no such button, and gets 403 from the route.
3. **Check a report on the server.** Press "Check signature" on the report row. It says the stored PDF matches the signed manifest.
4. **Check a report offline.** Download the PDF. As the same user, in the browser console save `fetch('/api/reports/<id>').then(r => r.json())` as `r.json`, and `fetch('/api/seal/public-keys').then(r => r.json())` as `keys.json`. Run `.venv\Scripts\python tools\verify_report.py --pdf r.pdf --report r.json --public-keys keys.json`. It prints "signature OK ... OK". Change one byte of the PDF and run it again: "FAILED: the PDF does not match the SHA-256 in the manifest".
5. **Who is refused.** An Auditor or an Admin gets 403 from `POST /api/verifications/<id>/report` and from the Section 63 route, and the Auditor sees `access.denied` in the custody log. An IO of another case gets 403 `not_a_member`.
6. **Original check.** If the stored original no longer matches its seal, no report is made (409 `original_check_failed`) and the custody log has `report.refused`. The tests do this with a changed stored byte.
7. **Limit.** After `PRAMAAN_REPORTS_PER_HOUR` new reports in an hour (default 30) the answer is 429 "You have made too many reports in the last hour. Try again later."
8. **Screens.** Sign in as each role and open the dashboard: IO (my cases, recent uploads and checks), Supervisor (approvals waiting, QR copy requests with Issue and Decline, recent Tampered checks), Court Clerk (check a copy, recent checks), Auditor (tree head, alerts), Admin (accounts, service health). Nothing says "Demo data". Approvals: you cannot approve your own request, and the screen says why. Accounts (Admin): unlock, disable, enable, ask for a role change; the screen says a role change does not change case membership. Audit log (Auditor): filter events, "Run a check", "Check one entry" (the proof is checked in the browser). Settings: change password, end another session, renew backup codes.
9. **Phone and laptop.** `.venv\Scripts\python tools\ui_check.py` opens every screen as each role in headless Chrome at 1280 px and at 390 px (an emulated phone), over HTTPS with the real CSP, and reports sideways scroll, CSP violations and script errors. Screenshots go to `analysis\phase26\`. A real phone is still to be tried by a person.
10. **Automated:** `.venv\Scripts\python -m pytest -q tests/app/test_reports.py tests/app/test_access_matrix.py`. Front end, from an upper-case `C:\` path: `Set-Location 'C:\ANSH\Work\Projects\Pramaan\frontend'; npx vitest run src/pages/live/phase26.screens.test.tsx src/pages/live/phase26.roles.test.tsx`.

## 11j. Date checks (Phase 25)

Needs the stack up and a document whose fields have been read. Not run in Phase 25 (no stack was started by the owner's choice); the steps are for the owner.

1. As the IO, Supervisor or Court Clerk of the case, open a document. The "Date checks" panel lists flags, or says "No date problems found", and lists the checks it could not make.
2. Upload a FIR whose dates are wrong on purpose: for example a date of incident one day after the date of report. After the text is read, the panel shows rule T1 in plain words.
3. An IO of another case, an Auditor and an Admin get 403 from `GET /api/documents/<id>/backdating`. The custody log shows `backdating.viewed` for each read.
4. The forensic report has a "Date checks" section.
5. **Automated:** `.venv\Scripts\python -m pytest -q tests/app/test_backdating.py tests/app/test_access_matrix.py tests/app/test_reports.py`. Front end, from an upper-case `C:\` path: `npx vitest run src/pages/live/BackdatingPanel.test.tsx`.

## 11k. Final evaluation and the attack demo (Phase 27)

The test results are in `docs/RESULTS.md` sections 7 to 9. The one command that made them is `python tools/phase27_eval.py run` (hours; it needs Docker, `.venv-eval` and the OCR images). `python tools/phase27_eval.py tables` only rewrites the tables from the saved result files.

1. **Attack demo.** The stack is up. `.venv\Scripts\python tools\attack_demo.py` makes a new demo case and runs the five attacks and a smoke check. Every step prints what it did. The summary at the end lists A to E and S as "caught". Steps and expected results: `docs/ATTACK_DEMO.md`. One attack: `--only a`.
2. **Adversarial tests.** `python analysis/adversarial/text_attacks.py` (homoglyphs and zero-width characters, on the host, a few minutes) and `python analysis/adversarial/image_attacks.py` (needs the stack; about an hour). Results: `docs/RESULTS.md` section 8.
3. **ZAP.** `docs/RESULTS.md` section 9 has the two commands (a baseline scan of the web app and a passive scan of the API from the OpenAPI file). Reports are in `analysis/zap/`.
4. **Automated.** `.venv\Scripts\python -m pytest -q tests/ml/test_phase27_eval.py tests/app/test_reports.py tests/docs`.

## 12. Web app (Phases 9, 16)

**Automated tests:** 81 tests covering the screens, the live sign-in steps and the reset flow. Run them from an **upper-case `C:\` path**; a lowercase `c:\` breaks vitest on this machine:

```
cd C:\ANSH\Work\Projects\Pramaan\frontend
npx vitest run
```

## 13. Everything at once

The same 9 checks as GitHub CI: tests, the ASVS checklist, the frontend tests and build, and the scanners Bandit, Semgrep, pip-audit, npm audit and gitleaks. About 10 minutes:

```
cd C:\ANSH\Work\Projects\Pramaan
.venv\Scripts\python tools\ci.py
```

At the last run: 1,453 passed, 21 skipped (those need Docker test services or model files), and frontend 81 of 81.

**Tests against the real stack** (optional):
- They need the integration overlay, which turns on the test-only header identity and opens the database and storage ports on 127.0.0.1.
- Afterwards, run plain `docker compose up -d --wait` again to turn that off.

```
docker compose -f docker-compose.yml -f docker/compose.integration.yml up -d --wait
$env:PRAMAAN_IT = "1"
.venv\Scripts\python -m pytest tests/integration -v
docker compose up -d --wait
```

## 14. Research results (Phases 4, 10 to 15)

These re-run the experiments behind `docs/RESULTS.md`. They take from minutes to hours, so they are not needed for checking the system works.

**Dataset QA:**
- Read `dataset_v3/qa/report.md`: labels, text layers, no real personal data, no leakage between splits.

**Baselines** (`docs/RESULTS.md` section 1):
- `python -m ml.eval.baselines.run evaluate --tune val_sample --eval val_sample`

**Narrative model** (section 2):
- `python -m ml.train.narrative_hash.run_eval --model data/models/narrative_hash/muril_v1/narrative_hash.onnx`

**Legal Hash evaluation (F, N and V together)** (section 5):
- `analysis/legal_hash/stack_samples.py` runs the 11 copies of section 6 through the real stack.
- The full commands are listed next to each table in `docs/RESULTS.md`.

**Legal texts:**
- `docs/LEGAL_TEXT_CHECK.md` shows the BNS and BSA sections checked against archived official PDFs.

## 15. Not built yet

These have nothing to test until their phases (`docs/COMPLETION_CHECKLIST.md`):
- the paper draft, project report, user guide, backup and restore test (28).
