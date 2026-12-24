# Document information

<p class="tcap">About this document</p>

| Item | Value |
|---|---|
| Title | Pramaan DMS: Project Report (complete project documentation) |
| Project | Pramaan DMS, a secure digital document management system for legal and investigation documents |
| Problem statement | Smart India Hackathon SIH26190, Ministry of Home Affairs: "Secure Digital Document Management System for Legal and Investigation Documents" |
| Programme | BE, Artificial Intelligence and Machine Learning, BMSIT&M, Bengaluru (capstone project) |
| Version and date | 1.0, 5 December 2026 |
| Project status | 27 of 28 build phases done. Phase 28 (paper, final report format, user guide, restore test, clean install) is open |
| Code reference | Git branch `phase-27`, latest commit `b09437e`. Final test results from the frozen commit `e05bb28` |
| Data used | Synthetic documents only (FIR-Tamper v3). No real person, case or police record is used anywhere |
| Sources of facts | Every number in this report comes from a real run recorded in the repository: `docs/RESULTS.md`, `PROGRESS.md`, `docs/MODEL_CARD.md`, `docs/ATTACK_DEMO.md`. Nothing is estimated |
| Wording | The system is described as tamper-evident and "designed in line with" standards. No legal standing or certification is claimed. Verdicts are advice for officer review |

**How to read this report.** Chapter 1 explains the problem and the goals. Chapter 2 places the work among existing methods. Chapter 3 lists the requirements. Chapters 4 to 7 describe the design: the architecture, the core method (the Legal Hash), the security design and the investigation features. Chapter 8 covers how it was built and how to use it. Chapters 9 and 10 describe the dataset and every measured result. Chapters 11 to 14 discuss the results, the limits, the ethical and legal points, and future work. The appendices hold reference material.

# Abstract

Police and courts keep First Information Reports (FIRs), witness statements and charge sheets as digital files, and check their integrity with a cryptographic hash such as SHA-256. Such a hash is too strict and says too little. A rescan, reprint or phone photo of an unchanged page gives a different hash, so an honest copy looks altered. And when the hash differs, it cannot say what changed or whether the change matters. Existing systems also give limited protection against insiders, and outsiders cannot check a paper copy without the original file.

Pramaan DMS addresses these gaps. Its core is a hybrid **Legal Hash** made of three parts:
- **F, the fact check:** exact keyed fingerprints (HMAC-SHA-256) of 31 normalized critical fields and of the dates, names, numbers and law sections inside the narrative.
- **N, the story check:** a learned 256-bit narrative hash. It is built on the MuRIL encoder and trained with a triplet loss to ignore OCR noise but react to real wording edits. Two rule checks sit beside it, one for negation and one for word swaps.
- **V, the stamp check:** perceptual hashes of stamp and signature regions.

A copy (PDF, scan or phone photo) is compared with the sealed original. The result is one of four verdicts: **Identical**, **Equivalent**, **Tampered** (Major or Minor) or **Inconclusive**. For a Tampered verdict, the system lists each change with its field, its old and new value, and its place on the page.

Around this method the project builds a secure evidence store:
- **Sign-in:** a password (Argon2id) plus a one-time code (TOTP).
- **Encryption:** each file has its own AES-256-GCM key, and the master keys stay in a key vault (OpenBao).
- **Storage:** originals go to write-once storage (S3 Object Lock, COMPLIANCE mode).
- **Seal:** every upload gets an Ed25519 signature and an RFC 3161 timestamp.
- **Log:** every action goes into a Merkle tree transparency log (RFC 6962 style) with signed tree heads exported outside the system.
- **Insider controls:** the admin cannot read evidence, risky actions need two people, and nothing can be deleted.

On top of this sit the investigation features:
- **QR-sealed copy:** an official copy that anyone can check on a public page, which shows only one fixed message.
- **Tamper window:** when a change is found, it shows when it could have happened and who acted in that time.
- **Date checks:** rule-based backdating flags.
- **Signed forensic report.**
- **Section 63 draft** for officer review.

The method was evaluated on FIR-Tamper v3, a synthetic dataset of 230 documents and 19,680 labelled samples. On the held-out test sample, run once at frozen thresholds:
- it caught **87.3%** of changed copies (89.4% of Major changes);
- it located the changed field in **89.4%** of cases;
- it raised a false alarm on **30.1%** of honest copies (10.9% on validation).

SHA-256 flagged 100% of honest copies, and plain embedding similarity flagged 94.9%. Five live attacks were all caught: a database log edit, a stored file swap, the admin reading evidence, an AI model swap and a forged QR. An OWASP ZAP scan found no High or Medium issues, and 2,039 automated tests passed.

The main limits:
- all scan and photo results come from simulated captures;
- the false alarm rate on new documents is high;
- the system handles English only.

**Keywords:** document integrity, digital forensics, chain of custody, semantic hashing, contrastive learning, OCR, transparency log, insider threat, FIR.

<div class="keybox">

**Key facts at a glance**

- **What:** a secure evidence system for FIRs, witness statements and charge sheets, with verification of paper and photo copies.
- **Core idea:** the Legal Hash = F (exact facts) + N (learned story hash) + V (stamps and signatures) + S (SHA-256).
- **Verdicts:** Identical, Equivalent, Tampered (Major or Minor), Inconclusive. Redacted copies: Not supported.
- **Test results:**
  - 0.873 changed copies caught;
  - 0.894 Major changes caught;
  - 0.750 Minor changes caught;
  - 0.301 false alarm on honest copies;
  - 0.894 of changed fields located.
- **Security tests:** 5 of 5 live attacks caught. ZAP: 0 High, 0 Medium. 2,039 Python tests passed.
- **Stack:** FastAPI, PostgreSQL 16, SeaweedFS, Valkey with Celery, OpenBao, ClamAV, React and TypeScript, nginx, Docker Compose. CPU only.

</div>
