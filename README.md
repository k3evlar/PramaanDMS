# Pramaan DMS

Secure document management with tamper-evident verification for FIRs, witness statements and charge sheets (SIH26190). English documents only. All data is synthetic.

## Run it

You need: Git, Docker (Docker Desktop on Windows or macOS, Docker Engine on Linux) with Compose v2, Python 3.12 or newer, and about 16 GB RAM. ClamAV downloads virus signatures (about 300 MB) on first start, so the first run needs internet and takes several minutes.

```
git clone <repo-url> pramaan-dms
cd pramaan-dms
python tools/setup_env.py                 # once: creates .env and docker/secrets/ with random secrets
docker compose up -d --build --wait       # builds and starts all services, waits until healthy
docker compose ps                         # all 8 services "healthy"; migrate, storage-init, openbao-init "Exited (0)"
docker compose exec api python -m app.health_cli    # full dependency report, exit code 0 when all pass
```

Then make accounts and sign in (Phase 16, D136). There are no default accounts:

```
docker compose exec -T api python -m app.auth.cli seed-demo > data/demo_accounts.txt   # the five demo accounts
docker compose exec api python -m app.auth.cli create-user USR-IO-5120 "Insp. S. Iyer" IO  # or one real account (asks for a password)
```

`seed-demo` writes each demo account's password, TOTP secret, setup QR code and backup codes once into `data/demo_accounts.txt` (git-ignored). Add each TOTP secret to an authenticator app (Google Authenticator, Microsoft Authenticator, FreeOTP and others), then open https://127.0.0.1:8443 (accept the local certificate, see Security below) and sign in with the user name, the password and the 6-digit code. An account made with `create-user` sets up its authenticator app at the first sign-in and gets ten backup codes. Other admin commands: `unlock`, `disable`, `enable`, `end-sessions` (see `app/auth/cli.py`). Since Phase 17 the tool makes only IO, Court Clerk and Auditor accounts (and the first Admin). Granting Supervisor or Admin and resetting a lost password or phone need two people: an Admin asks under `/approvals`, a different Supervisor or Admin approves, then the Admin carries it out (D141). `seed-demo` also makes the demo Admin `USR-ADM-0001`.

Sessions end after 15 idle minutes and 8 hours after sign-in; 5 wrong passwords or codes in a row lock an account for 15 minutes.

**Keys and encryption (Phase 18, `docs/KEY_MANAGEMENT.md`).** Every stored file and every database row with document content is encrypted (AES-256-GCM, one data key each, wrapped by a key that never leaves OpenBao). No key is in `.env`. At every start the short job `openbao-init` unseals OpenBao and gives the API and the worker their own tokens; on the first start it creates the keys. **Back up two things, or the encrypted evidence is lost for good:** the Docker volume `pramaan_baodata` and the file `docker/secrets/openbao/bootstrap/unseal.key` (git-ignored; keep it apart from the data backup and off the laptop). On an `.env` made before Phase 18, run `python tools/setup_env.py --add-missing` once (it creates the `docker/secrets/openbao/` folders) and remove any `PRAMAAN_AUTH_SECRET_KEY`, `PRAMAAN_FIELD_HMAC_KEY`, `PRAMAAN_RECORD_SIGNING_KEY` and `PRAMAAN_OPENBAO_TOKEN` lines; files stored before Phase 18 are encrypted with `docker compose exec api python -m app.crypto.migrate`.

**Seals and time-stamps (Phase 19, `docs/KEY_MANAGEMENT.md` section 10).** Every new document version gets an Ed25519-signed intake record (OpenBao key `pramaan-seal`) and an RFC 3161 time-stamp. Routes: `GET /documents/{id}/versions/{n}/seal` (case members who may read) and `GET /seal/public-keys` (no sign-in: public keys and the TSA certificates). Check a seal offline with `python tools/verify_seal.py`. The default time-stamp service is the container `tsa`: a **local test TSA, not a trusted authority** (it runs with no internet). Its key is made by `tools/setup_env.py` (run `python tools/setup_env.py --add-missing` on an older `.env`) and kept in `docker/secrets/tsa/`. A public TSA is optional: `docker compose -f docker-compose.yml -f docker/compose.freetsa.yml up -d --wait` (read the notes in that file first). If the TSA is down, uploads still work and show "timestamp pending"; `docker compose exec api python -m app.seal.requeue` queues any seal still waiting. **Backups:** save the output of `GET /seal/public-keys` with each backup, as well as the OpenBao volume; they are needed to check old seals.

**Transparency log (Phase 20, `docs/TRANSPARENCY_LOG.md`).** Every custody event becomes a signed leaf of a Merkle tree (RFC 6962 style); a signed tree head follows each batch (OpenBao key `pramaan-ledger`, signed by the worker). A checker flags a direct edit or delete of a custody row. Auditor routes: `GET /ledger/tree-head`, `/ledger/tree-heads`, `/ledger/entries`, `/ledger/proof/inclusion`, `/ledger/proof/consistency`, `/ledger/alerts`, `POST /ledger/check`; `GET /ledger/public-keys` needs no sign-in. Check proofs without our code: `python tools/verify_ledger.py --help`. **Export folder:** a signed tree head is written daily to `data/sth_exports/` (git-ignored); the Auditor copies those files off the machine. After each new tree head a checkpoint is also kept in OpenBao and as one line in `data/sth_exports/heads.jsonl`; if the database no longer matches it (a log cut short), the sequencer stops and a `log_truncated` or `log_rewritten` alert is written. `verify_ledger.py` takes `--pubkey` (a key file you trust) and `--kept` (a tree head you kept).

**Chain of custody, legal hold, archive (Phase 21, `docs/CUSTODY.md`).** Routes: `GET /documents/{id}/custody` (timeline: IO, Supervisor, Clerk members and Auditors), `POST /documents/{id}/legal-hold` (IO or Supervisor member, with a reason). Releasing a hold and archiving go through `POST /approvals` (`legal_hold.release`, `document.archive`): a second person, a Supervisor of the case, approves. Nothing is deleted: there is no DELETE, PUT or PATCH route, and no un-archive in this version.

### Web UI

The Docker build runs the UI in **live mode**: these screens use the API and the real stored documents:

- **Cases**: your cases (a case is visible only to its members), create a case (Investigating Officer), add members.
- **Upload**: an original is checked, stored write-once (COMPLIANCE lock) with its SHA-256, and read by OCR in the background.
- **Document**: versions, SHA-256 and lock; reading progress; the page with each critical field boxed (amber: low confidence, red: a flag such as a look-alike character); the fields as read and as compared.

Since Phase 26 **no screen of the live build shows demo data**. Every role has its own dashboard, read from the server: IO (my cases, recent uploads and checks), Supervisor (approvals waiting, QR-sealed copy requests with Issue and Decline, recent Tampered checks), Court Clerk (check a copy, recent checks), Auditor (latest signed tree head, alerts) and Admin (accounts summary, service health). The other screens: **Verify** and its result, **Approvals** (ask, approve, reject, withdraw, carry out, with expiry; nobody approves their own request), **Accounts** (Admin: disable, enable, unlock, ask for a role change; a role change does not change case membership), **Audit log** (Auditor: custody events with filters, signed tree heads, alerts, Run a check, and the inclusion proof of one entry checked in the browser), **Settings** (password, your sessions, backup codes), **Reports** and **Investigation tools** (each document's tamper window). Demo flow: sign in as the Investigating Officer, create a case, add the Court Clerk, upload a FIR PDF, open it and watch the fields appear; then sign in as the Court Clerk and open the same case.

`cd frontend && npm run dev` runs the UI on http://127.0.0.1:5173 with demo data only; `VITE_DATA_MODE=live npm run dev` uses the running stack through nginx on port 8443 (HTTPS).

Stop with `docker compose down`. To delete all data as well (for example after `setup_env.py --force`), use `docker compose down -v`.

The Compose project name is fixed (`pramaan`), so every copy of the repo on one machine shares the same Docker volumes. If Pramaan already ran on this machine, a new clone's freshly generated passwords will not match the old database (`password authentication failed` in the `migrate` log). Run `docker compose down -v` once in the old copy, or start the new copy with its own name: `COMPOSE_PROJECT_NAME=pramaan2 docker compose up -d --build --wait`.

Services: `frontend` (React, served by unprivileged nginx: HTTPS on 8443, plain 8080 only redirects), `api` (FastAPI), `worker` (Celery), `postgres`, `seaweedfs` (S3 storage with Object Lock), `valkey` (job queue), `openbao` (keys, dev mode), `clamav` (virus scan). Two short jobs run before the API starts: `migrate` applies database migrations, and `storage-init` creates the write-once originals bucket. Only the frontend port is published, on 127.0.0.1 unless `PRAMAAN_HTTP_BIND` in `.env` says otherwise.

## Security (Phase 22)

- **HTTPS.** Open https://127.0.0.1:8443. Plain http://127.0.0.1:8080 only redirects there. The certificate is self-signed, made by `python tools/setup_env.py` into `docker/secrets/tls/` (git-ignored), so the browser warns once. In Chrome or Edge choose Advanced, then Continue to 127.0.0.1. To avoid the warning on your own machine, import `docker/secrets/tls/tls.crt` as a trusted certificate. To add a Wi-Fi address for the phone test run `python tools/setup_env.py --lan-ip <address>` (a new certificate for that address only; `docker/compose.phone.yml` explains the rest).
- **A real certificate.** Put your certificate chain in `docker/secrets/tls/tls.crt` and its key in `docker/secrets/tls/tls.key`, then `docker compose up -d frontend`. Both are mounted read-only into the frontend container only. Publish port 8443 on the address you serve (`PRAMAAN_HTTP_BIND`). If you publish HTTPS on a host port other than 8443, also change the port in the redirect in `frontend/nginx.conf`. Hops between containers stay plain HTTP on internal networks (D169).
- **Rate limits** (nginx, per client address, answer 429): sign-in steps 10 a minute with a burst of 8, uploads and verify copies 30 a minute with a burst of 10, everything else under /api 20 a second. The numbers are at the top of `frontend/nginx.conf`. The public check page has its own two limits (sending a photo 6 a minute, asking for the answer 60 a minute).
- **Virus scan.** Every upload and every verify copy is scanned by ClamAV before it is stored. An infected file is refused (`virus_found`), kept encrypted in the separate `pramaan-quarantine` bucket and logged. If ClamAV cannot be reached the upload is refused (`scanner_unavailable`); `PRAMAAN_CLAMAV_REQUIRED=false` turns that off for offline development only. ClamAV downloads its signatures on first start, which needs internet and several minutes.
- **Headers.** Every response carries a Content-Security-Policy, Strict-Transport-Security, nosniff, Referrer-Policy, Permissions-Policy and Cross-Origin-Opener-Policy.

## QR-sealed copies and the public check page (Phase 23)

- **Issue.** A Supervisor of the case opens a sealed, read document and chooses "Issue a QR-sealed copy". The server builds a PDF of the stored original with a QR (32 mm, bottom right) and the printed copy ID, after checking the stored original's hash and seal. An IO of the case can ask; the Supervisor issues or declines. Case members with a read role download the PDF.
- **Check, no sign-in.** Open https://127.0.0.1:8443/check (on a phone: the laptop's address, see `docker/compose.phone.yml`). Take a photo of each page, with the QR in view, and press "Check this copy". The page shows one fixed message ("This copy matches the sealed record.", "A critical field was changed." and so on) and the copy ID, nothing else. The photos are deleted when the check ends. Officers of the case see the full change list on the document page, under the copy.
- **Hand check.** `docs/TESTING_GUIDE.md` section 11g.

## Reports (Phase 26)

- **Forensic report.** One signed PDF for each finished check: verdict, each change with the old and new value, the could-not-verify list, hashes, seal and time-stamp, the custody history, tool and model versions and thresholds, and the known error rates (`app/reports/error_rates.json`, from `docs/RESULTS.md` section 5; Phase 27 replaces them). Marked Restricted. Made by an IO, Supervisor or Court Clerk member of the case: `POST /api/verifications/<id>/report`.
- **Section 63 draft.** One PDF for each stored version, on every page marked "DRAFT FOR OFFICER REVIEW. NOT A CERTIFICATE.". It holds only facts the system stores (the SHA-256, identifiers, times in IST, seal facts). Every declaration, name, designation, signature and place is a blank line for the officer and the expert. IO and Supervisor only: `POST /api/documents/<id>/versions/<n>/section-63-draft`.
- **Signed.** Each report has a manifest (its SHA-256 and facts) signed with Ed25519 by the OpenBao key `pramaan-seal`. Check one on the server (`GET /api/reports/<id>/verify`) or offline: save the PDF (`/download`), the JSON of `GET /api/reports/<id>` and `GET /api/seal/public-keys`, then `python tools/verify_report.py --pdf r.pdf --report r.json --public-keys keys.json`. One changed byte fails.
- **Before a report is made** the stored original is checked again (hash and seal). If it fails, no report is made and the refusal is recorded. Every report and download is a custody event.
- **Limit.** `PRAMAAN_REPORTS_PER_HOUR` (default 30) new reports for each person in an hour; over it the answer is 429.
- **Demo.** `python tools/demo_reports.py` makes a new demo case on the running stack, makes a forensic report of a Tampered and of an Equivalent check and a Section 63 draft, checks each on the server and offline, changes one byte, and shows that an Auditor and an Admin are refused. `docs/TESTING_GUIDE.md` section 11i.

## Date checks (Phase 25)

Each document page has a "Date checks" panel for case members with a read role (IO, Supervisor, Court Clerk). It compares the dates the reader found in the document with the law start dates (BNS, BNSS and BSA from 1 July 2024, from the Gazette notifications, `app/investigate/law_dates.json`), the FIR of the same case and the seal time. Rules: L1 and L2 (law and date), T1 to T4 (timeline), S1 (document date against the seal time). A value that is missing or read with low confidence gives no flag and is listed as "could not check". Flags are advice for the officer, never change a verdict and never reach the public page. `GET /api/documents/<id>/backdating`; reading is a custody event. `PRAMAAN_BACKDATING_MAX_DAYS` (default 365) sets the "dated long before it was received" flag.

## Tamper window (Phase 24)

- **Checkpoints.** Every staff check, public check, QR-sealed copy issue and download, and a re-check of the stored original every hour (`PRAMAAN_INTEGRITY_RECHECK_ENABLED`, `..._BATCH`, `..._HOURS`) is recorded with its result.
- **Window.** On the document page, "Tamper window" shows, when a check found a change, the time between the last check that found nothing changed and the first that did, the people who acted in that time, and each event with its transparency log proof. A copy has its own window. API: `GET /api/documents/<id>/tamper-window[?copy_id=...]`.
- **Demo.** `python tools/demo_tamper_window.py` makes a new demo case on the running stack, has the three demo users act, issues two copies, runs good and bad checks and prints the windows and the proof check. `docs/TESTING_GUIDE.md` section 11h.

## Final results and the attack demo (Phase 27)

`docs/RESULTS.md` sections 7 to 9 hold the one test run of the full Legal Hash at the frozen thresholds (on software-made scans and phone photos; no real captures were measured), the adversarial tests and the ZAP scans. On the test sample 0.873 of changed copies were caught and 0.301 of honest copies raised a false alarm, against 0.846 and 0.109 on val: the false alarm rate is worse on new documents, and the section says where. `python tools/attack_demo.py` runs five attacks on the live stack (a database edit, a stored file change, an Admin opening evidence, a model swap, a forged QR) and shows each one caught; steps are in `docs/ATTACK_DEMO.md`. `python tools/phase27_eval.py run` repeats the whole evaluation.

## Develop and test

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt     # Windows (use .venv/bin/python on Linux or macOS)
cd frontend && npm ci && cd ..                                   # Node 24 LTS
.venv/Scripts/python tools/ci.py                                 # every CI check: tests, ASVS check, frontend, Bandit, Semgrep, pip-audit, npm audit, gitleaks
.venv/Scripts/python tools/ci.py --only pytest                   # one step
```

Dataset tools (the dataset itself is built by the dataset owner):

```
.venv/Scripts/python -m ml.data.generator.build --out <folder>          # generate documents, versions and labels from a seed
.venv/Scripts/python -m ml.data.validate_labels --data <folder> --report <file> --sample-out <file>   # check labels against the tampering rules
```

### Evidence intake (Phase 5)

API routes (behind nginx at `/api/`): `POST /cases`, `GET /cases`, `GET /cases/{id}/members`, `POST /cases/{id}/members`, `POST /cases/{id}/documents` (multipart: `file`, `doc_type`, `title`), `POST /documents/{id}/versions` (multipart: `file`, `reason`), `GET /cases/{id}/documents`, `GET /documents/{id}`, `GET /documents/{id}/versions/{n}/pages/{p}` (PNG preview), and for OCR (Phases 6 and 7) `POST /documents/{id}/versions/{n}/ocr`, `GET /documents/{id}/ocr-jobs`, `GET /ocr-jobs/{id}`, `/result` and `/fields`. For verify (Phase 8, `docs/VERIFY_API.md`): `POST /documents/{id}/versions/{n}/verify` (multipart: `files`, `redacted`), `GET /documents/{id}/verifications`, `GET /verifications/{id}`, `POST /verifications/{id}/rerun`, and for the change view (Phase 9) `GET /verifications/{id}/values` and `GET /verifications/{id}/pages/{p}` (PNG). Access control (Phase 17, `docs/ACCESS_MATRIX.md`): `GET /custody/events` (Auditor only), `/admin/users` with `disable`, `enable`, `unlock` and `role` (Admin only, never evidence), and the two-person rule under `/approvals` (`POST /approvals`, `GET /approvals`, `/approvals/{id}/approve`, `/reject`, `/cancel`, `/execute`). Every refused access writes an `access.denied` custody event. Sign-in (Phase 16): `POST /auth/login`, `/auth/mfa`, `/auth/enrol/start`, `/auth/enrol/confirm`, `/auth/password`, `/auth/logout`, `/auth/logout-all`, `GET /auth/me`. The caller is the user of the session cookie. Every POST to `/auth/` and every POST sent with the cookie needs the header `X-Pramaan-CSRF: 1`. The `X-Pramaan-User` and `X-Pramaan-Role` headers (D82) work only for automated tests with `PRAMAAN_DEV_IDENTITY=true`; the stack keeps them off (D136).

Status: the app logic is tested without Docker (SQLite and an in-memory write-once store). These parts are **built, unverified until Docker**:

- the migration and the append-only grants on real PostgreSQL
- Object Lock on real SeaweedFS (overwrite and delete refused, `storage-init` bucket setup)
- a full upload through nginx, the API, PostgreSQL and SeaweedFS

Their tests are in `tests/integration` and skip until Docker is running:

```
docker compose -f docker-compose.yml -f docker/compose.integration.yml up -d --build --wait
PRAMAAN_IT=1 .venv/Scripts/python -m pytest tests/integration -v
```

### Demo (Phase 9)

`docs/DEMO_SCRIPT.md` walks through the working demo: upload in the browser, then verify a phone photo of a printed copy and see the change boxed on both pages. To open the app on a phone on the same Wi-Fi, `docker/compose.phone.yml` publishes it on the laptop's Wi-Fi address (opt in, dev only; read the warning in the file first, because the development identity is on).

### Augmentation and real captures (Phase 10)

- `python -m ml.data.augment.run --out data/augment_v1` runs the augmentation pipeline over every page of `dataset_v3` (seeded recipes; add `--write` to keep the images, `--split train` for training data only). A stopped run resumes when started again.
- Real captures: `python -m ml.data.capture.printpack` makes the print pack, `python -m ml.data.capture.ingest` matches photos to their source pages and removes their metadata, `python -m ml.data.capture.check` checks the set. The steps for the team are in `docs/CAPTURE_GUIDE.md`. Captures are for validation and testing only (D119).

### Baselines (Phase 11)

Six existing methods (SHA-256, ssdeep, TLSH, pHash, OCR text diff, MuRIL embedding cosine) measured on val with shared metrics (`ml/eval/metrics.py`). Results and every run command: `docs/RESULTS.md` section 1. They need a separate environment, because PyTorch is not in the dev set:

```
py -3.14 -m venv .venv-eval
.venv-eval/Scripts/python -m pip install -r ml/requirements-eval.txt
.venv-eval/Scripts/python -m ml.eval.baselines.embed --fetch        # MuRIL, about 950 MB, once
```

TLSH has no prebuilt package, so it runs in a small eval container: `docker compose -f docker/compose.eval.yml build`, then `docker compose -f docker/compose.eval.yml run --rm eval score --set val_sample --baselines tlsh,ssdeep_c`. The container is separate from the app and has no network.

### Narrative hash (Phase 12)

A learned 256-bit hash of the narrative wording, with a negation check and a word-swap check beside it (`app/legalhash/narrative.py`, `ml/train/narrative_hash/`). Trained on CPU in `.venv-eval`; the worker runs it as ONNX. Model card: `docs/MODEL_CARD.md`; results and commands: `docs/RESULTS.md` section 2.

### Field tagger (Phase 13)

A token tagger that fills fields the label rules miss and flags disagreements as low confidence (`app/legalhash/tagger.py`, `ml/train/field_tagger/`). Optional: without it, extraction is exactly the Phase 7 rules. Model card: `docs/MODEL_CARD.md` section 2; results: `docs/RESULTS.md` section 3.

### Stamp and signature check (Phase 14)

The visual check compares the coloured ink (stamps, signatures) of a copy with the stored original, page by page, and reports removed, changed or added seals with their boxes (`app/legalhash/visual.py`). Results: `docs/RESULTS.md` section 4.

### The full Legal Hash (Phase 15)

Verify combines F (fields), N (narrative wording) and V (stamps and signatures) with the thresholds of a signed config (`app/legalhash/verdict.py`, `app/legalhash/runtime.py`). The worker reads the model files from `data/models` (mounted read-only; not in git, see `docs/MODEL_CARD.md`) and checks them, and the config, against the signed registry `app/legalhash/model_registry.json`; it refuses a changed file. Without the model files the narrative check is reported as "could not verify". Results and the ablation: `docs/RESULTS.md` section 5. The model owner signs a new registry with `python -m ml.registry.sign build` and `sign` (the private key stays in git-ignored `data/keys/`).

If `docker compose up --build` stops with "additional privileges requested" (Docker 29.8 builds through bake), build the images directly and start without `--build` (D135):

```
docker build -f docker/api.Dockerfile --target worker -t pramaan-worker:dev .
docker build -f docker/api.Dockerfile --target api -t pramaan-api:dev .
docker build -t pramaan-frontend:dev ./frontend
docker compose up -d --wait
```

`tools/ci.py` is the same script GitHub Actions runs (`.github/workflows/ci.yml`). It looks for tools on PATH first, then in a git-ignored `.tools/` folder (portable Node, gitleaks, and Semgrep in its own environment, because Semgrep's dependencies conflict with the app's). A missing tool fails the run; it is never skipped.

## Context pack

The rest of this file describes the context pack used to build the project with Claude Code. This folder gives Claude Code the full scope of the project, so every session builds the right thing.

## Files

| File | What it is |
|---|---|
| `CLAUDE.md` | Rules Claude Code follows every session |
| `PROJECT_BRIEF.md` | The final idea in one place |
| `BUILD_PLAN.md` | Master build plan: every phase card, dependencies, deliverables, definition of done |
| `LEGAL_HASH_SPEC.md` | How the Legal Hash works (research core) |
| `SECURITY_FORENSICS.md` | Security and forensic rules |
| `ARCHITECTURE.md` | Stack, modules, data flows |
| `PHASES.md` | Short summary of the 28 phases (BUILD_PLAN.md wins if they differ) |
| `DECISIONS.md` | Every decision and why |
| `PROGRESS.md` | What is done (Claude Code updates it) |
| `PROBLEM_STATEMENT.md` | SIH26190 text (paste the official text in) |

## How to use

1. Create an empty project folder and copy all these files into its root.
2. Paste the official SIH26190 text into `PROBLEM_STATEMENT.md`.
3. Open the folder in Claude Code.
4. Start each session with the prompt below. Change the phase number each time.

## Session prompt (copy, change the number)

```
We are building Pramaan DMS. Read CLAUDE.md first, then PROJECT_BRIEF.md,
BUILD_PLAN.md (overview, dependency map, definition of done, and the full
card for this phase), PROGRESS.md and DECISIONS.md. Read LEGAL_HASH_SPEC.md
and SECURITY_FORENSICS.md if this phase touches them.

Today we do Phase <N> only.

Before writing any code:
1. Check this phase's dependencies against PROGRESS.md.
2. Restate the phase goal, deliverables and exit criteria in your own words.
3. List the steps you will take.
4. List any questions, missing info, or conflicts with earlier decisions.
Wait for my go-ahead.

Then build step by step, test each step, and finish by checking every exit
criterion, updating PROGRESS.md and DECISIONS.md, and committing.
```

## Tips

- Use the strongest model for Phases 12, 15, 17, 18, 19, 20 (training, crypto, access control, log).
- If a session goes off track, stop it, fix `PROGRESS.md`, and start a fresh session for the same phase.
- Do not skip exit criteria. They are your self-review.

- Do not ask Claude Code to build the whole plan in one go. It reads the full plan for context, then builds only the phase you name.
- The human copy of BUILD_PLAN.md lives in Claude Docs. If you edit one, update the other in the same sitting.
