# 8. Implementation

## 8.1 Process model

The project used the **Incremental model with phase gates**. The system was built as six increments made of 28 phases. Each increment adds working capability to the one before it. Inside each phase the team iterated: plan, build in small steps, test, review against the exit criteria, and fix. A gate (M1 to M6) closes each increment.

![Figure: Process model: six increments, an iteration loop inside each phase, and a gate after each increment](../cca/diagrams/fig1_process_model.png)

Table: Increments and what each one delivers

| Increment | Phases | What can be shown at its end |
|---|---|---|
| 1. Foundation | 1 to 3 | Scope, tampering definition, threat model, requirements, running skeleton with CI |
| 2. Working demo | 4 to 9 | Upload, check a copy, see the changed field in the browser |
| 3. AI core | 10 to 15 | The full Legal Hash with an ablation table |
| 4. Security core | 16 to 22 | Sign-in, insider controls, encryption, seals, log, custody, hardening |
| 5. Investigation | 23 to 26 | QR-sealed copy, tamper window, date checks, reports |
| 6. Proof | 27 to 28 | Final results, attack demo, clean install, paper |

Table: Why the Incremental model was chosen

| Model | Strength | Why not chosen |
|---|---|---|
| Waterfall | Clear documents and stages | Testing and a demo come late. Model results are not known in advance |
| Prototyping | Fast feedback on screens | The main risks are accuracy and security, not screen design |
| Spiral | Strong focus on risk | Full risk cycles are heavy for a student team. A risk register was kept instead |
| Agile (Scrum) | Short cycles, frequent change | Needs fixed sprints and daily coordination that a part-time team could not keep. Security work has a hard order |
| **Incremental (chosen)** | Working software early, ordered growth, gates | Needs a good early architecture. Increment 1 was spent on it |

**Why it fits:**
- The parts depend on each other in a clear order: store, read, compare, secure, investigate.
- "Working demo first": if time had run out after increment 2, there would still have been a demonstration of the main idea.
- The learned model is the least certain part. It came after a rule-based check that already worked, so a weak model could not block the system.

**Iteration in practice:**
- Verify v1 (Phase 8) caught 0.611 of changed validation copies. The full Legal Hash (Phase 15) caught 0.846 on the same copies.
- A placeholder sign-in (Phase 9) was replaced by password and one-time code sign-in (Phase 16).
- Independent reviews found 7 problems in Phases 16 and 17, and 8 in Phases 19 to 22. Fix rounds closed them with tests.

## 8.2 Phases and their status

Every phase has a card in `BUILD_PLAN.md` with a goal, dependencies, tasks, deliverables, tests and exit criteria. `PROGRESS.md` records what was built, how to run it, the test results and known issues.

Table: Build phases and status on 5 December 2026

| No. | Phase | Status |
|---|---|---|
| 1 | Scope, tampering definition, literature, novelty | Done |
| 2 | Threat model, requirements, licences | Done |
| 3 | Project setup | Done |
| 4 | FIR-Tamper dataset | Done (a human re-check of labels is open) |
| 5 | Evidence intake (basic) | Done |
| 6 | OCR pipeline | Done (weak spot on photos accepted) |
| 7 | Fact check (field fingerprints) | Done |
| 8 | Verify v1 | Done |
| 9 | Basic UI (working demo milestone) | Built. A run on a real phone is open |
| 10 | Real capture set and augmentation | Tools built. Real captures cut (0 of 400) |
| 11 | Baselines | Done |
| 12 | Narrative hash model | Done |
| 13 | Smarter field extraction (field tagger) | Done |
| 14 | Stamp and signature check | Done |
| 15 | Final verdict logic and model integrity | Done |
| 16 | Authentication | Built. A team member's review is open |
| 17 | Access control and insider controls | Done |
| 18 | Encryption and keys | Done |
| 19 | Sealing | Done |
| 20 | Transparency log | Done |
| 21 | Chain of custody, legal hold, archive | Done |
| 22 | Application hardening | Done |
| 23 | QR-sealed copy | Done (a real phone run is open) |
| 24 | Tamper window | Done |
| 25 | Backdating checks | Done |
| 26 | Reports and UI polish | Done (a real phone run is open) |
| 27 | Evaluation and security testing | Done (real captures cut; false alarms higher on test) |
| 28 | Wrap up: paper, report, user guide, restore test, clean install | Not started |
| S | Contradiction check between statements (stretch) | Not started |

## 8.3 Repository structure

Table: Main folders and files

| Folder or file | Contents |
|---|---|
| `app/` | The FastAPI backend and the worker, one package per module (section 4.3) |
| `frontend/` | The React and TypeScript web app |
| `migrations/` | Alembic database migrations |
| `ml/` | Dataset generator, training code, evaluation code, baselines |
| `analysis/` | Result files of every measured run |
| `dataset_v3/` | The FIR-Tamper v3 dataset |
| `tests/` | Python tests (pytest); frontend tests sit in `frontend/` |
| `tools/` | Demo, attack, evaluation and offline verification scripts |
| `docker/`, `docker-compose.yml` | Container definitions and the service set |
| `docs/` | Requirements, threat model, results, model card, licences and other documents |
| `BUILD_PLAN.md`, `PROGRESS.md`, `DECISIONS.md` | Plan, progress and the 227 recorded decisions |
| `LEGAL_HASH_SPEC.md`, `SECURITY_FORENSICS.md`, `ARCHITECTURE.md` | Specifications of the method, the security rules and the architecture |

Secrets stay out of git: `.env`, `docker/secrets/`, keys and demo passwords are ignored, and gitleaks runs in CI.

## 8.4 Development practice

- **One branch per phase**, plus fix branches. Commit messages name the phase and the step.
- **History:** 128 commits on the current branch, the first on 18 October 2026.
- **Decisions:** every choice that affects behaviour, data or results is recorded in `DECISIONS.md` with a reason (D1 to D227).
- **Honesty rules:** numbers come only from real runs; failures and cuts are written in `PROGRESS.md`; restricted words are checked by automated document tests.
- **Continuous integration:** one script, `tools/ci.py`, runs the Python tests, the frontend build and tests, Bandit, Semgrep, pip-audit, npm audit, gitleaks and the ASVS checklist check. GitHub Actions runs the same script.
- **AI assistance:** AI coding assistants were used to write code, tests and documents. Their output was reviewed and tested, and citations were checked against publisher pages and DOI records. This is disclosed in the ethics chapter.

## 8.5 How to run it

**Requirements:** Docker Desktop on a machine with 16 GB RAM. No GPU is needed.

1. Start Docker Desktop.
2. In the project folder, run `start.cmd` on Windows, or `docker compose up -d --wait`.
3. Open `https://127.0.0.1:8443` and accept the local certificate.
4. Sign in with a demo account. The demo accounts are made by `docker compose exec -T api python -m app.auth.cli seed-demo`, which writes their passwords and one-time code secrets to `data/demo_accounts.txt`. On the laptop, `tools/demo_code.py` prints a current code.
5. To stop, run `docker compose stop` (or `start.cmd -Stop`).

> **Never run `docker compose down -v`.** The `-v` option deletes the data volumes: all evidence, keys and logs.

**Warm-up.** The first check after a start loads the models. It takes about 100 seconds for a staff check and about 3.5 minutes for a public check. Run one check before a demonstration.

**Demo scripts:**
- `tools/demo_tamper_window.py` builds a case where a copy was found changed (about 10 minutes).
- `tools/demo_reports.py` makes and checks reports.
- `tools/attack_demo.py` runs the five attacks of section 10.10.
- `tools/phase27_eval.py run` repeats the whole final evaluation.

Full steps are in `README.md` and `docs/TESTING_GUIDE.md`. A short user guide is in Appendix E.

## 8.6 User interface

Each role lands on its own dashboard, filled with live data from the server. The screens use plain English, keep the same layout on a narrow phone screen, and use the exact labels quoted in this report.

Table: Screens by role

| Role | Main screens |
|---|---|
| Investigating Officer | My cases, upload, document page (fields, seal, custody, tamper window, date checks), verify a copy, reports |
| Supervisor | Approvals waiting, QR-sealed copy requests (Issue, Decline), recent Tampered checks |
| Court Clerk | Check a copy, recent checks, download issued copies |
| Auditor | Latest signed tree head, alerts, Audit log with proof checks |
| Admin | Accounts, service health. No evidence |
| Public | The `/check` page only |

![Figure: The Investigating Officer's dashboard [shot]](img/io-dashboard-1280.png)

![Figure: Top of a document page: the write-once badge, the seal and the custody panel [shot]](img/io-document-top.png)

![Figure: The Supervisor's dashboard with approvals and QR-sealed copy requests [shot]](img/supervisor-dashboard-1280.png)

![Figure: The Court Clerk's dashboard [shot]](img/clerk-dashboard-1280.png)

![Figure: The Admin's dashboard: accounts and service health, with no access to evidence [shot]](img/admin-dashboard-1280.png)

**Known gaps in the interface:**
- The Ctrl+K search box in the top bar searches built-in sample data, not the server.
- The "Add a member" list offers only the demo people, not every account on the server.
