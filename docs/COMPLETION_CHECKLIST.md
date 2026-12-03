# Completion checklist

Everything left to finish Pramaan DMS, as of 25 November 2026. Phases 1 to 17 are built; 18 to 28 and the stretch phase are not started. The source for each phase is its card in `BUILD_PLAN.md`; this list adds who does each item, what is already done, and an alternative where a task was waiting on the team.

**Who does it**
- **[C]**: Claude can do it in a session.
- **[C, alt]**: the team's task, replaced by an alternative Claude can do. The docs and the paper must say it is the alternative, not the original.
- **[T]**: only a person can do it.
- **[Decide]**: a choice for the owner. The recommended answer is given, so work can go on if you accept it.

## 1. Open items from Phases 1 to 17

| # | Item | Phase | Alternative and status | Who |
|---|---|---|---|---|
| 1.1 | Official text for the 18 BNS section numbers the dataset uses | 4 | **Done 2026-11-25 by machine** against archived byte copies of the official MHA PDFs: all 18 match their use (`docs/LEGAL_TEXT_CHECK.md`) | [C, alt] done |
| 1.2 | Citation spot-check sign-off | 1 | 79 references machine-checked in October (0 not found). BSA section 63 and its hash certificate now checked on the archived official text. A person's signature is still the original task; recommended before the paper is submitted | [C, alt] done; [T] signature optional |
| 1.3 | Second-person review of sign-in and access code | 16, 17 | **Done 2026-11-25** as an independent AI review: 7 findings (2 medium, 5 low), all fixed with tests and checked on the real stack (`PROGRESS.md`, D143, D144). The BUILD_PLAN gate asks for a team member; the report must say "AI review" | [C, alt] done; [T] optional |
| 1.4 | 10% human re-check of dataset labels (1,968 rows) | 4 | Automated checks already cover 100% of digital versions (0 failures, `dataset_v3/qa/report.md`). Alternative: an AI-assisted spot check of a stratified sample (2 rows per class per capture type, about 240 rows), with page images read, recorded in `recheck_10pct.csv` as reviewer "AI". The paper must not call it a human re-check | [C, alt] to do |
| 1.5 | Real phone run and demo recording | 9 | Alternative: run the demo flow on the real stack in headless Chrome as a phone (390 x 844, touch) and record it to MP4 with ffmpeg; it uses the simulated photo copies. Label it "emulated phone". A real phone is still needed later for the Phase 23 exit criterion | [C, alt] to do |
| 1.6 | 400 real phone and scanner captures | 10 | No honest machine alternative: synthetic photos are not real photos. **[Decide]** recommended: cut the real capture set, report every photo and scan result as "simulated capture", and record the cut in `PROGRESS.md`, `LIMITATIONS.md` and the paper. Better if possible: the team takes a small real set (for example 40 photos of 10 documents) so the paper has one real-capture row | [Decide], [T] optional |
| 1.7 | Off-laptop copies of key material | 15, 16, 18 | Registry signing key and demo passwords: no backup needed, the recovery path is written down (`docs/KEY_MANAGEMENT.md` section 6). **But since Phase 18 the OpenBao volume and its unseal key must be backed up**: if either is lost, all encrypted evidence is unreadable for good | [T] backup needed |
| 1.8 | How the model files (about 1.8 GB, not in git) reach another machine | 15 | Needed only for the fresh-machine install (Phase 28). **[Decide]** recommended: a GitHub release asset when you push; meanwhile any machine without them runs with the narrative check "could not verify" (D134) | [Decide] |
| 1.9 | Merge phase branches to `main` | 8 to 17 | `phase-17` contains all of Phases 8 to 17 (36 commits ahead of `main`). Claude can fast-forward `main` locally when you say so | [Decide], then [C] |
| 1.10 | Push to GitHub | all | Your call only (standing instruction: Claude never pushes) | [T] |

## 2. Project facts only the team has

These come from the "Open items" list in `BUILD_PLAN.md`. They set dates and formats, not code.

- [ ] Industry presentation date [T]
- [ ] Final submission date [T]
- [ ] Team members and owners per workstream [T]
- [ ] Official SIH26190 text pasted into `PROBLEM_STATEMENT.md` [T]. Alternative: Claude can search for the published text; a person confirms it
- [ ] Target conference: name, deadline, page limit [T]. Default if not given: the IEEE conference template, 6 pages
- [ ] College report format [T]. Default if not given: the chapter list in `BUILD_PLAN.md`

## 3. Stage 4 security (Phases 18 to 22), gate M4 Secure core

### Phase 18: Encryption and keys: **done 2026-11-25** (PROGRESS.md)

- [x] Decided: OpenBao on disk; dev data reset (D145, D148)
- [x] Key hierarchy, per-object data keys, AES-256-GCM on every original, copy and page image (D146)
- [x] Field HMAC key, record signing key and sign-in secret in OpenBao, not in `.env`
- [x] KEK rotation through the two-person rule with re-wrap; every key use logged
- [x] Migration tool for files stored before Phase 18
- [x] Document content in the database encrypted (threat T15, D147)
- [x] Exit: raw objects unreadable; rotation with no data loss; no keys in code or env files
- [x] `docs/KEY_MANAGEMENT.md`
- [ ] [T] Back up the OpenBao volume `pramaan_baodata` and `docker/secrets/openbao/bootstrap/unseal.key`, apart from each other and off the laptop
- [ ] [T] Second team member's review (an independent AI review was done and its findings fixed)

### Phase 19: Sealing: **done 2026-11-26** (PROGRESS.md)

- [x] Decided: a local test TSA, clearly labelled, by default; FreeTSA only through an optional overlay (D64, D73, D152)
- [x] Ed25519 signature on every intake record (OpenBao key `pramaan-seal`) and on every fingerprint record
- [x] RFC 3161 timestamp at intake; retry queue and "timestamp pending" when the TSA is down
- [x] Verify functions for signatures and timestamp tokens; offline tool `tools/verify_seal.py`
- [x] Exit: every new document has a signed intake record and a timestamp token
- [x] Exit: a tampered seal is caught in tests
- [ ] [T] Back up `GET /seal/public-keys` output with each backup (needed to check old seals if the OpenBao volume is lost)
- [ ] [T] If a public TSA is wanted for the demo: download its certificates and check them, then use `docker/compose.freetsa.yml` (TODO: verify)

### Phase 20: Transparency log [C]

- [x] [Decide] Where the daily signed tree head goes. Recommended: a dated file in an export folder that the Auditor copies. A public git repo needs you to push
- [x] Append-only Merkle tree (RFC 6962 style), each entry signed
- [x] Signed tree head per batch; inclusion and consistency proof APIs
- [x] Every custody event routed through the log
- [x] Background checker that alerts on a mismatch
- [x] Exit: a direct database edit and a delete are both caught
- [x] Exit: proofs verify with a standalone script
- [x] Exit: the daily export runs
- [x] Docs: `docs/TRANSPARENCY_LOG.md`

### Phase 21: Chain of custody, legal hold, archive: **done 2026-11-27** (PROGRESS.md)

- [x] Custody timeline screen per document (a section of the live document page): who, what, when, where from, why
- [x] Legal hold blocks archive; releasing it needs two people (`legal_hold.release`, already registered)
- [x] Archive instead of delete everywhere; archived items stay verifiable (`document.archive`, already registered)
- [x] Custody search by user, document and date range
- [x] The REQUIREMENTS 4.2 rule: a hold and an archive request cannot both be active (ASVS V2.2.3, moved here)
- [x] Exit: the timeline covers every action type
- [x] Exit: no route deletes evidence (the route test already exists)
- [x] Exit: legal hold is enforced and tested

### Phase 22: App hardening [C]

- [x] TLS in Compose: self-signed for local use, documented for real certificates
- [x] Security headers: CSP (report-only first, then enforced), HSTS, nosniff, frame-ancestors
- [x] Rate limits on sign-in, upload and the public verify page (also closes the "no per-address limit" gap, D139)
- [x] ClamAV scan with quarantine before intake; EICAR test file
- [x] Decompression and zip-bomb limits; malformed PDFs rejected cleanly
- [x] Log scrubbing check: no passwords, tokens or content
- [x] Moved ASVS items:
  - [x] longer common-password list (V6.2.4)
  - [x] own-session list (V7.5.2)
  - [x] browser storage review and Clear-Site-Data (V14.3.1)
- [x] Exit: ASVS Level 2 items in scope done or justified
- [x] Exit: EICAR quarantined
- [x] Exit: CI scanners clean

**Gate M4 for Phases 16 to 22:**
- [ ] Review by a second team member; alternative [C, alt]: independent AI review per phase
- [ ] Threat model rows marked mitigated, with the test that proves each
- [ ] gitleaks clean
- [ ] The current demo run end to end

## 4. Stage 5 features (Phases 23 to 26), gate M5 Feature complete

### Phase 23: QR-sealed copy [C], plus [T] for one exit item

- [x] Issue a QR-sealed PDF (document ID, version, record hash, signature); only Supervisors issue, IOs may request
- [x] Public verify page, no sign-in: scan or upload a photo, check the signature, run the Legal Hash, show one fixed message per outcome
- [x] Public answers never show content, field names, values or locations; signed-in staff see the full change list
- [x] Every public verify rate-limited and logged
- [x] Tests: forged QR rejected; QR moved to another document gives Tampered; a valid copy gives Equivalent
- [x] Exit: print, pen edit, phone photo gives "A critical field was changed."; a signed-in clerk sees the field. [C, alt] with the simulated photo pipeline; [T] for a real printout
- [x] Exit: forged and replayed QR both handled
- [ ] Exit: works end to end on a real phone [T]. [C, alt] emulated phone until then. Pending owner: steps in `docs/TESTING_GUIDE.md` 11g item 10

### Phase 24: Tamper window [C]

- [x] Checkpoints recorded at every verify, copy issue and download, and by an hourly re-check (no route exports evidence yet, so `export` is not written: D194)
- [x] Window between the last Equivalent and the first Tampered check, with every user and event in it
- [x] Window view with log proofs linked
- [x] Exit: the 3-user scripted scenario shows the right window and users
- [x] Exit: every event in the window has a verifiable log proof

### Phase 25: Backdating checks [C] (built after Phase 26)

- [x] Law anachronism rule: dated before 1 July 2024 but citing BNS, BNSS or BSA
- [x] Timeline sanity: report before incident, statement before FIR, charge sheet before FIR
- [x] Claimed date compared with the RFC 3161 sealing time
- [x] One plain sentence per flag
- [x] The 1 July 2024 start date from an official source. It is not in the Act's text (`docs/LEGAL_TEXT_CHECK.md`). [C, alt]: archived copy of gazette notification S.O. 850(E); [T] confirms (archived copy read and recorded in `docs/LEGAL_TEXT_CHECK.md`; the person's confirmation and a check against a live download are still open, TODO: verify)
- [x] Exit: positive and negative tests for every rule
- [x] Exit: false flag rate on clean samples recorded (0 of 230; what it does not show is in `docs/RESULTS.md` section 6)

### Phase 26: Reports and UI polish [C]

- [x] Signed forensic PDF report: verdict, changes, custody, hashes, times, versions, error rates (`app/reports/`, D198 to D203; the error rates are the Phase 27 test numbers, D224)
- [x] BSA section 63 certificate as "Draft for officer review", filled with hash values. The Schedule format is already confirmed (`docs/LEGAL_TEXT_CHECK.md`). Only the confirmed headings are used; every declaration and signature is blank. TODO: verify the full Schedule text before any use beyond a demo (D203)
- [x] Role dashboards: IO, Supervisor (approvals, flags, QR copies), Clerk, Auditor (log and proofs), Admin (users, health)
- [x] Approvals screen (owner choice in Phase 17) and Admin screens
- [x] Explain in the UI that a role change needs re-adding to cases
- [x] Polish: phone layout, empty, error and loading states. Settings moved out of "Demo": no screen of the live build shows demo data. Checked at 1280 px and at 390 px in headless Chrome (an emulated phone)
- [x] Exit: report and section 63 draft generate and verify (route, offline tool, failing tamper test)
- [x] Exit: every role completes its main task in the UI (one Vitest test per role, and the real stack run)
- [ ] Exit: the demo looks clean on laptop and phone. Done on a laptop-sized and an emulated phone window; a real phone is the owner's [T]. [C, alt] emulated phone until then

**Gate M5:**
- [ ] The full 5-minute demo flow from `BUILD_PLAN.md` runs end to end

## 5. Stage 6 proof and finish (Phases 27 and 28), gate M6 Submission ready

### Phase 27: Evaluation and security testing [C]

- [x] Freeze code, models and thresholds; record the commit (`e05bb28`, D219; the thresholds are the signed val ones)
- [x] First and only run on the locked test split, per tamper type and capture condition, with latency (`docs/RESULTS.md` section 7). The result is worse than val on false alarms (0.301 against 0.109); it is reported as it is
- [x] All 6 baselines re-run on the same commit; ablation F, N, V, F+N, F+V, F+N+V on test (baseline latency on test was not reported, D222)
- [x] Real capture set, or the "simulated capture only" statement if item 1.6 is cut. Cut (D218): every scan and photo number is labelled "simulated"
- [x] Adversarial tests: homoglyphs, zero-width characters, single-pixel digit edits, screen re-photo, QR replay (`docs/RESULTS.md` section 8; the screen photo is simulated; a one-pixel mark is not reported, and half of the unchanged simulated screen photos raised a false alarm)
- [x] Attack demo, each caught and shown (`tools/attack_demo.py`, `docs/ATTACK_DEMO.md`, run output in `analysis/attack_demo/run_output.txt`):
  - [x] direct database edit
  - [x] stored file swap (Object Lock refuses the delete; a changed pointer is caught by the live check; a new version under the same key is allowed)
  - [x] Admin opens evidence (already blocked and logged in Phase 17)
  - [x] model swap (already refused in Phase 15)
  - [x] forged QR
- [x] OWASP ZAP scan: no High finding, so nothing to fix; two Low findings listed and not fixed. [ ] The final ASVS checklist: 6 items stay Planned for Phase 28 (V1.2.2, V14.3.3, V15.2.3, V15.3.6, V16.2.2, V16.5.3). Only a passive baseline and a passive API scan without sign-in were run
- [x] Known error rates written in plain language (`docs/RESULTS.md` 7.10)
- [x] Exit: every results table comes from a real run, with the command that made it
- [x] Exit: `docs/ATTACK_DEMO.md` runs end to end (run on 2026-12-04, A to E and the smoke check all caught)
- [ ] Exit: results reproduce with one command

### Phase 28: Wrap up

- [ ] Research paper draft in the conference format: [C] drafts from `RESULTS.md` and the docs; [T] edits, adds authors, submits
- [ ] Project report in the college format: [C] drafts; [T] finalises
- [ ] OpenAPI export, `docs/USER_GUIDE.md` per role, `docs/LIMITATIONS.md` (lists every cut and alternative above) [C]
- [ ] Seeded demo data and the 5-minute `docs/DEMO_SCRIPT.md` [C]
- [ ] Backup and restore drill: Postgres, SeaweedFS, OpenBao [C]
- [ ] Fresh install from README only: [C, alt] a clean clone with empty volumes on this laptop; [T] a second machine
- [ ] Pitch deck: [C] makes it; [T] presents
- [ ] 2-minute backup demo video: [C, alt] emulated recording; [T] a real phone recording is better
- [ ] Exit: fresh machine runs the demo in one command
- [ ] Exit: restore works
- [ ] Exit: paper, report, deck and video complete

### Phase S (stretch): contradiction check

Only if time is left after Phase 27, time-boxed to one week. [C]

## 6. Every phase, every time (Definition of done)

- [ ] Exit criteria shown with test output, numbers or screenshots
- [ ] Tests for new logic pass; all 9 CI steps pass
- [ ] `PROGRESS.md` and `DECISIONS.md` updated; new libraries in `docs/LICENCES.md` (no non-commercial licences)
- [ ] Merged to `main` from its `phase-NN` branch: waits on item 1.9
- [ ] `docker compose up` still works from a clean clone
- [ ] Security phases: second review (team member, or independent AI review labelled as such)

## 7. Order to continue

1. Finish the alternatives still open: 1.4 (AI label spot check), 1.5 (emulated phone recording), 1.7 (recovery path written). Item 1.3 is done.
2. Answer the [Decide] items: 1.6, 1.8, 1.9, and the Phase 18 to 20 choices. Each has a recommended default.
3. Build Phases 18 to 22 in order, one per session; gate M4.
4. Build Phases 23, 24 and 26, then 25; gate M5.
5. Phase 27, then 28; gate M6.
6. Team-only items (section 2, real phone, signatures, pushing) can happen in parallel at any time.
