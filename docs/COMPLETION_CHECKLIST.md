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
| 1.3 | Second-person review of sign-in and access code | 16, 17 | An independent AI review of `app/auth` and `app/access` is running (a fresh reviewer that did not write the code). Findings get fixed and recorded. The BUILD_PLAN gate asks for a team member; the report must say "AI review" | [C, alt] in progress |
| 1.4 | 10% human re-check of dataset labels (1,968 rows) | 4 | Automated checks already cover 100% of digital versions (0 failures, `dataset_v3/qa/report.md`). Alternative: an AI-assisted spot check of a stratified sample (2 rows per class per capture type, about 240 rows), with page images read, recorded in `recheck_10pct.csv` as reviewer "AI". The paper must not call it a human re-check | [C, alt] to do |
| 1.5 | Real phone run and demo recording | 9 | Alternative: run the demo flow on the real stack in headless Chrome as a phone (390 x 844, touch) and record it to MP4 with ffmpeg; it uses the simulated photo copies. Label it "emulated phone". A real phone is still needed later for the Phase 23 exit criterion | [C, alt] to do |
| 1.6 | 400 real phone and scanner captures | 10 | No honest machine alternative: synthetic photos are not real photos. **[Decide]** recommended: cut the real capture set, report every photo and scan result as "simulated capture", and record the cut in `PROGRESS.md`, `LIMITATIONS.md` and the paper. Better if possible: the team takes a small real set (for example 40 photos of 10 documents) so the paper has one real-capture row | [Decide], [T] optional |
| 1.7 | Off-laptop copy of the registry signing key (`data/keys/`) and of `data/demo_accounts.txt` | 15, 16 | Alternative: no backup needed if the recovery path is written down. A lost registry key means a new key pair and a re-signed registry (`ml/registry/sign.py`). Lost demo accounts are reset through the two-person flow or re-seeded on a fresh database. To do: write this recovery path into `docs/KEY_MANAGEMENT.md` (Phase 18) | [C] |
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

### Phase 18: Encryption and keys [C]

**Decisions first:**
- [ ] [Decide] OpenBao keeps keys across restarts. Recommended: file storage in a Docker volume, unsealed at start from a git-ignored key file; production path documented. Today it runs in memory, so keys would vanish on restart.
- [ ] [Decide] Originals already stored unencrypted. Recommended: write encrypted copies and point the database at them; the old plaintext objects stay under the 10-year compliance lock in the dev volume and are listed as "legacy plaintext". The alternative is resetting the dev volumes, which deletes all stored data.

**Build:**
- [ ] Key hierarchy: master key in OpenBao, key encryption keys, a data key per document
- [ ] AES-256-GCM on every original before it reaches SeaweedFS
- [ ] Field HMAC key and Ed25519 signing key moved into OpenBao
- [ ] Key rotation with re-wrap of data keys, old keys kept for decrypt and verify only; rotation goes through the two-person rule (`key.rotate`, already registered)
- [ ] Every key use logged
- [ ] Migration that encrypts originals uploaded before this phase

**Exit:**
- [ ] Raw stored objects are unreadable
- [ ] Rotation tested with no data loss
- [ ] No keys in code or env files except the OpenBao bootstrap

**Docs:** `docs/KEY_MANAGEMENT.md`, including the recovery path from item 1.7.

### Phase 19: Sealing [C]

- [ ] [Decide] Trusted timestamps. The back-end network has no internet (D73). Recommended: a local TSA, clearly labelled "local", by default; FreeTSA through a narrow egress route when online (D64)
- [ ] Ed25519 signature on every intake record and every fingerprint record
- [ ] RFC 3161 timestamp at intake; retry queue and "timestamp pending" when the TSA is down
- [ ] Verify functions for signatures and timestamp tokens
- [ ] Exit: every new document has a signed intake record and a timestamp token
- [ ] Exit: a tampered seal is caught in tests

### Phase 20: Transparency log [C]

- [ ] [Decide] Where the daily signed tree head goes. Recommended: a dated file in an export folder that the Auditor copies. A public git repo needs you to push
- [ ] Append-only Merkle tree (RFC 6962 style), each entry signed
- [ ] Signed tree head per batch; inclusion and consistency proof APIs
- [ ] Every custody event routed through the log
- [ ] Background checker that alerts on a mismatch
- [ ] Exit: a direct database edit and a delete are both caught
- [ ] Exit: proofs verify with a standalone script
- [ ] Exit: the daily export runs
- [ ] Docs: `docs/TRANSPARENCY_LOG.md`

### Phase 21: Chain of custody, legal hold, archive [C]

- [ ] Custody timeline screen per document: who, what, when, where from, why
- [ ] Legal hold blocks archive; releasing it needs two people (`legal_hold.release`, already registered)
- [ ] Archive instead of delete everywhere; archived items stay verifiable (`document.archive`, already registered)
- [ ] Custody search by user, document and date range
- [ ] The REQUIREMENTS 4.2 rule: a hold and an archive request cannot both be active (ASVS V2.2.3, moved here)
- [ ] Exit: the timeline covers every action type
- [ ] Exit: no route deletes evidence (the route test already exists)
- [ ] Exit: legal hold is enforced and tested

### Phase 22: App hardening [C]

- [ ] TLS in Compose: self-signed for local use, documented for real certificates
- [ ] Security headers: CSP (report-only first, then enforced), HSTS, nosniff, frame-ancestors
- [ ] Rate limits on sign-in, upload and the public verify page (also closes the "no per-address limit" gap, D139)
- [ ] ClamAV scan with quarantine before intake; EICAR test file
- [ ] Decompression and zip-bomb limits; malformed PDFs rejected cleanly
- [ ] Log scrubbing check: no passwords, tokens or content
- [ ] Moved ASVS items:
  - [ ] longer common-password list (V6.2.4)
  - [ ] temporary passwords that expire (V6.4.1)
  - [ ] own-session list (V7.5.2)
  - [ ] browser storage review and Clear-Site-Data (V14.3.1)
- [ ] Exit: ASVS Level 2 items in scope done or justified
- [ ] Exit: EICAR quarantined
- [ ] Exit: CI scanners clean

**Gate M4 for Phases 16 to 22:**
- [ ] Review by a second team member; alternative [C, alt]: independent AI review per phase
- [ ] Threat model rows marked mitigated, with the test that proves each
- [ ] gitleaks clean
- [ ] The current demo run end to end

## 4. Stage 5 features (Phases 23 to 26), gate M5 Feature complete

### Phase 23: QR-sealed copy [C], plus [T] for one exit item

- [ ] Issue a QR-sealed PDF (document ID, version, record hash, signature); only Supervisors issue, IOs may request
- [ ] Public verify page, no sign-in: scan or upload a photo, check the signature, run the Legal Hash, show one fixed message per outcome
- [ ] Public answers never show content, field names, values or locations; signed-in staff see the full change list
- [ ] Every public verify rate-limited and logged
- [ ] Tests: forged QR rejected; QR moved to another document gives Tampered; a valid copy gives Equivalent
- [ ] Exit: print, pen edit, phone photo gives "A critical field was changed."; a signed-in clerk sees the field. [C, alt] with the simulated photo pipeline; [T] for a real printout
- [ ] Exit: forged and replayed QR both handled
- [ ] Exit: works end to end on a real phone [T]. [C, alt] emulated phone until then

### Phase 24: Tamper window [C]

- [ ] Checkpoints recorded at every verify, export and QR-copy issue
- [ ] Window between the last Equivalent and the first Tampered check, with every user and event in it
- [ ] Window view with log proofs linked
- [ ] Exit: the 3-user scripted scenario shows the right window and users
- [ ] Exit: every event in the window has a verifiable log proof

### Phase 25: Backdating checks [C] (built after Phase 26)

- [ ] Law anachronism rule: dated before 1 July 2024 but citing BNS, BNSS or BSA
- [ ] Timeline sanity: report before incident, statement before FIR, charge sheet before FIR
- [ ] Claimed date compared with the RFC 3161 sealing time
- [ ] One plain sentence per flag
- [ ] The 1 July 2024 start date from an official source. It is not in the Act's text (`docs/LEGAL_TEXT_CHECK.md`). [C, alt]: archived copy of gazette notification S.O. 850(E); [T] confirms
- [ ] Exit: positive and negative tests for every rule
- [ ] Exit: false flag rate on clean samples recorded

### Phase 26: Reports and UI polish [C]

- [ ] Signed forensic PDF report: verdict, changes, custody, hashes, times, versions, error rates
- [ ] BSA section 63 certificate as "Draft for officer review", filled with hash values. The Schedule format is already confirmed (`docs/LEGAL_TEXT_CHECK.md`)
- [ ] Role dashboards: IO, Supervisor (approvals, flags, QR copies), Clerk, Auditor (log and proofs), Admin (users, health)
- [ ] Approvals screen (owner choice in Phase 17) and Admin screens
- [ ] Explain in the UI that a role change needs re-adding to cases
- [ ] Polish: phone layout, empty, error and loading states. Move the Settings page out of "Demo"
- [ ] Exit: report and section 63 draft generate and verify
- [ ] Exit: every role completes its main task in the UI
- [ ] Exit: the demo looks clean on laptop and phone

**Gate M5:**
- [ ] The full 5-minute demo flow from `BUILD_PLAN.md` runs end to end

## 5. Stage 6 proof and finish (Phases 27 and 28), gate M6 Submission ready

### Phase 27: Evaluation and security testing [C]

- [ ] Freeze code, models and thresholds; record the commit
- [ ] First and only run on the locked test split, per tamper type and capture condition, with latency
- [ ] All 6 baselines re-run on the same commit; ablation F, N, F+N, F+N+V on test
- [ ] Real capture set, or the "simulated capture only" statement if item 1.6 is cut
- [ ] Adversarial tests: homoglyphs, zero-width characters, single-pixel digit edits, screen re-photo, QR replay
- [ ] Attack demo, each caught and shown:
  - [ ] direct database edit
  - [ ] stored file swap
  - [ ] Admin opens evidence (already blocked and logged in Phase 17)
  - [ ] model swap (already refused in Phase 15)
  - [ ] forged QR
- [ ] OWASP ZAP scan: high findings fixed; final ASVS checklist
- [ ] Known error rates written in plain language
- [ ] Exit: every results table comes from a real run, with the command that made it
- [ ] Exit: `docs/ATTACK_DEMO.md` runs end to end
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

1. Finish the alternatives now open: item 1.3 (review findings fixed), 1.4 (AI label spot check), 1.5 (emulated phone recording), 1.7 (recovery path written).
2. Answer the [Decide] items: 1.6, 1.8, 1.9, and the Phase 18 to 20 choices. Each has a recommended default.
3. Build Phases 18 to 22 in order, one per session; gate M4.
4. Build Phases 23, 24 and 26, then 25; gate M5.
5. Phase 27, then 28; gate M6.
6. Team-only items (section 2, real phone, signatures, pushing) can happen in parallel at any time.
