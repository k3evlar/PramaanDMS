# 1. Introduction

## 1.1 Background

FIRs, witness statements and charge sheets are the backbone of a criminal case. An FIR starts the investigation. Statements record what witnesses said. A charge sheet sets out what the police found and which laws were broken. A single changed date, name, amount or law section in one of these documents can change the course of a case.

These documents now live as digital files. Copies of them travel between police stations, prosecutors, courts and lawyers. They travel as PDFs, as printouts, as scans and very often as phone photos. Each time a copy moves, someone may need to answer a simple question: **is this copy the same as the original?**

India's new criminal laws came into force on 1 July 2024:
- the Bharatiya Nyaya Sanhita (BNS);
- the Bharatiya Nagarik Suraksha Sanhita (BNSS);
- the Bharatiya Sakshya Adhiniyam (BSA) [40 to 42].

Section 63 of the BSA deals with certificates for electronic records, which include hash values [40]. So the integrity of electronic records, and a way to show it, matters in day-to-day police and court work.

## 1.2 Problem statement

Today, integrity is usually checked with a cryptographic hash such as SHA-256 [2]. A hash is a short fingerprint of a file: change one byte and the fingerprint changes completely. That property is exactly right for an exact copy of a file. It is wrong for the copies that actually move around in legal work.

Table: What an exact hash says about common copies of an FIR

| What happened to the copy | What SHA-256 says | What is true |
|---|---|---|
| Nothing. It is the same file | Same | Same |
| Printed, then photographed. Nothing changed | Different | Same content |
| Re-typed with another font or date format. Nothing changed | Different | Same content |
| The date of report changed from 08-10-2025 to 09-10-2025 | Different | Changed |

This leads to four problems that this project addresses:

1. **Too strict.** Any scan, reprint or photo gives a new hash, so honest copies look altered. In our test, SHA-256 called 100% of honest copies different (section 10.5).
2. **Says too little.** A hash only says "different". It cannot say what changed, where, or whether the change matters.
3. **Insiders.** A person with access (an officer, a clerk or a system administrator) can quietly change or read a record. Most systems trust their own administrators fully.
4. **Outside checking.** A court clerk, a lawyer or a citizen holding a paper copy usually cannot check it without being given the original file.

> **Problem in one sentence:** build a secure store for legal documents that can tell a harmless copy from a real edit, explain what changed, show when it changed and who had access, and resist misuse by insiders.

## 1.3 Objectives

Table: Objectives and how each is checked

| ID | Objective | How it is checked |
|---|---|---|
| O1 | Store originals so that they cannot be quietly overwritten or deleted | Overwrite and delete attempts on the storage service; attack demo B |
| O2 | Tell a harmless copy from a changed one, with four clear verdicts | Tampered-caught rate and false-alarm rate on a labelled dataset, against six baselines |
| O3 | Show what changed and where, to authorised staff only | Change list with field, values, page and box; localisation rate |
| O4 | Let anyone check a paper copy without seeing any content | QR-sealed copy and a public page with one fixed message |
| O5 | Limit insider power | Access matrix tests, two-person rule, no delete route; attack demo C |
| O6 | Keep a tamper-evident record of who did what, and use it to narrow when a change happened | Merkle log checker finds edited and deleted rows; tamper window scenarios |

## 1.4 Scope

Table: Scope of the project

| In scope | Out of scope |
|---|---|
| FIRs, witness statements and charge sheets | Other police documents, audio and video evidence |
| English, typed or printed text. Inputs as PDF, scans and phone photos | Hindi and other languages. Fully handwritten documents |
| Field fingerprints, narrative hash, stamp and signature check, SHA-256 | Judging whether a statement is true, or whether the first upload was genuine |
| Sign-in, case access, encryption, seals, timestamps, transparency log, custody, legal hold, archive | Production hardware security module, high availability, multi-agency deployment |
| QR-sealed copy, public check page, tamper window, date checks, forensic report, Section 63 draft | Links to real police systems (CCTNS, e-Sakshya, ICJS). Redacted copies. Digital signatures under the IT Act 2000 |
| Synthetic documents built by the team | Real police documents or real personal data |

The system checks later copies **against the original it received**. It cannot tell whether the original was itself true or genuine at the time of upload.

## 1.5 Users and stakeholders

Table: Users of the system

| User | Main tasks | Cannot do |
|---|---|---|
| Investigating Officer (IO) | Create cases, add members, upload, check copies, ask for a QR-sealed copy, place a legal hold, make reports and Section 63 drafts | See cases they are not a member of. Approve their own requests. Issue a QR-sealed copy |
| Supervisor (Station House Officer) | Everything an IO does in their cases; approve sensitive actions; issue QR-sealed copies | Create a case. Approve their own request. Delete evidence |
| Court Clerk | Check copies, see the change list and reports of shared cases | Upload, issue or change anything. Make a Section 63 draft |
| Auditor | Read the custody log, transparency log, tree heads, proofs and tamper windows | Read document content or field values |
| System Admin | Manage accounts and see service health | Read evidence. Join a case. Grant high roles alone |
| Public verifier (no sign-in) | Photograph a QR-sealed copy and get one fixed message | See names, values, locations or history |

Table: Other stakeholders

| Stakeholder | Interest |
|---|---|
| People named in documents (complainants, witnesses, accused, officers) | Privacy, accuracy, no wrong suspicion from a wrong verdict |
| Ministry of Home Affairs (problem owner in SIH26190) | A practical answer to secure legal document handling |
| Courts | Clear, repeatable output with stated limits |
| Course instructor, industry panel, research reviewers | Honest evidence of engineering practice and results |
| Project team | A working system, a research paper and this report |

## 1.6 Contributions

The building blocks used here (SHA-256, HMAC, Ed25519, Merkle trees, MuRIL, triplet loss, perceptual hashing) all exist. The contribution is how they are defined, combined and applied to legal documents:

Table: Contributions of this work

| No. | Contribution | Where |
|---|---|---|
| C1 | A legal-domain **tampering definition**. It separates format changes from content changes, with Major and Minor severity, and it has two rules: a reworded statement is Tampered, and a clear edit wins over an unreadable field | Section 5.1 |
| C2 | The **hybrid Legal Hash**: exact keyed field fingerprints, a learned binary narrative hash and perceptual stamp hashes, combined so that the result says which part changed and where | Chapter 5 |
| C3 | The **FIR-Tamper dataset**: synthetic English FIRs, statements and charge sheets with labelled edits and "equivalence traps" | Chapter 9 |
| C4 | **Tamper window detection**: linking check results to a transparency log to show when a change happened and who had access | Section 7.2 |
| C5 | A **benchmark with published error rates** against six existing methods, on a test set used once | Chapter 10 |

The work is organised around three research questions:
- **RQ1:** Can the Legal Hash separate format changes from content changes better than existing methods?
- **RQ2:** Does a trained binary narrative hash catch small wording edits while ignoring OCR noise, and what does each part of the Legal Hash add?
- **RQ3:** Can linking checks to a transparency log narrow when a change happened and who had access?

## 1.7 Organisation of this report

- **Chapter 2:** existing work.
- **Chapter 3:** requirements, with their final status.
- **Chapter 4:** the system design.
- **Chapter 5:** the core method.
- **Chapter 6:** the security and forensic design.
- **Chapter 7:** the investigation features.
- **Chapter 8:** how the system was built and how each role uses it.
- **Chapter 9:** the dataset.
- **Chapter 10:** every measured result.
- **Chapter 11:** the research questions, discussed in the light of the results.
- **Chapters 12 and 13:** limits, and ethical and legal points.
- **Chapter 14:** conclusion.
