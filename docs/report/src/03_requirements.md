# 3. Requirements

## 3.1 How requirements were gathered

The requirements (`docs/REQUIREMENTS.md`) came from five sources:
- the SIH26190 problem statement [1];
- the agreed project brief (`PROJECT_BRIEF.md`);
- the STRIDE threat model (`docs/THREAT_MODEL.md`);
- the OWASP Application Security Verification Standard (ASVS) [39];
- official legal texts [40 to 43].

No interviews or surveys were held with police or court staff. User needs are therefore the team's best assumption until real users review them. This is stated as a limitation (Chapter 12).

Each requirement has an ID, an acceptance test and the build phase that delivers it. Automated document tests check that every requirement has a test and a valid phase.

## 3.2 The verdicts the system must give

Table: The verdicts

| Verdict | Meaning |
|---|---|
| Identical | Exactly the same file (SHA-256 match) |
| Equivalent (Format) | Same content. Only the capture or format differs: a rescan, a photo, a font, a date format, spacing |
| Tampered: Major | Content changed seriously: a critical field; a date, name, number or section in the narrative; a negation flip; a page added, removed or reordered; a stamp or signature; an annotation over a critical field |
| Tampered: Minor | Content changed in a smaller way: wording, punctuation, name order, a non-critical field, an annotation outside critical fields |
| Inconclusive | No clear change, but some critical items could not be read clearly. A person must review |
| Not supported | A redacted (blacked-out) copy. Rejected with a clear message in version 1 |

Two rules apply to every verdict:
- **A reworded statement with the "same meaning" is Tampered.** In legal documents the exact wording matters.
- **A clear change always wins over unreadable items.** Blur cannot be used to hide an edit.

## 3.3 Functional requirements

The table shows the status on 5 December 2026, after Phase 27.

Table: Functional requirements and final status

| ID | The system shall | Status |
|---|---|---|
| FR-01 | Let an IO or Supervisor member upload PDF, PNG, JPEG or TIFF to a case; refuse other roles and log it | Built |
| FR-03 | Compute SHA-256 before any processing, store the original write-once, record a custody event | Built |
| FR-04 | Seal every version with an Ed25519 signature and an RFC 3161 timestamp | Built (local test time service) |
| FR-06 | Store a correction as a new version and keep earlier versions | Built |
| FR-07/08 | Verify a copy and return one of four verdicts, with severity for Tampered | Built |
| FR-09/10 | Let a clear change win; return Inconclusive only when nothing clearly changed | Built |
| FR-11 to 18 | Treat format changes as Equivalent; catch changed fields, narrative entities, negation, wording and pages | Built. Accuracy and false alarms in Chapter 10 |
| FR-19 | Report a removed, added or swapped stamp or signature | Built. Stamp swaps often missed (7 of 21) |
| FR-20 | Flag a pen annotation; Major when it covers a critical field | **Not met.** The visual check does not catch pen marks |
| FR-21 | Reject a redacted copy with a message | Built |
| FR-22/23 | Show changes only to case members; store versions so a verdict can be re-run | Built |
| FR-24 to 26 | Let only a Supervisor issue a QR-sealed copy built from the sealed original | Built |
| FR-PUB | Offer a public page that returns one fixed message and no content | Built. Not yet tried on a real phone |
| FR-27/28 | Let the Clerk verify only; let the Auditor read logs and proofs but no content | Built, with role screens |
| FR-29/30 | Block Admin access to evidence; require a second person for risky actions | Built |
| FR-31 | Never delete evidence; support archive and legal hold | Built |
| FR-32/33 | Log every action in a Merkle log with proofs and a daily signed tree head export | Built |
| FR-34 | Show the tamper window and who acted in it | Built |
| FR-35 | Export the custody history of a document | Partly: timeline view and the history inside the forensic report. No separate file export |
| FR-36/37 | Generate a signed forensic report and a Section 63 draft for officer review | Built |
| FR-38 | Flag dates that do not make sense (backdating checks) | Built |

## 3.4 Non-functional requirements

The targets were set before building. The "Measured" column holds real results only.

Table: Non-functional requirements, targets and measured results

| ID | Quality and target | Measured | Met? |
|---|---|---|---|
| NFR-01/02 | Speed: at most 5 s per page for a digital PDF, 15 s for a scan or photo | Median with OCR: 11.8 s (digital), 9.8 s (scan), 10.2 s (photo) per page | Scan and photo yes; digital no |
| NFR-03 | A public check of 2 pages answers within 60 s | 19 to 60 s once models are loaded; about 210 s for the first check after a start | Partly |
| NFR-04 | Every one-digit change to a critical field on clean input is caught | 1,175 of 1,175 | Yes |
| NFR-05 | False alarms at most 5% (scan) and 10% (photo); Inconclusive at most 15% (photo) | Test: false alarms 31.5% (scan), 42.6% (photo); Inconclusive 24.1% (photo) | **No** |
| NFR-06 | Upload limits: 25 MB, 30 pages, 40 megapixels per page, 200 MB decompressed PDF | Built and tested | Yes |
| NFR-07 | Start with Docker Compose on a 16 GB machine | Runs on the 16 GB development laptop; fresh-clone run passed in Phase 3 | Yes (final clean install is Phase 28) |
| NFR-08 | Restore from daily backup within 2 hours | Not yet tested | Open (Phase 28) |
| NFR-09 | Same input and versions give the same verdict | Met on re-run tests and the "Run again" button | Yes |
| NFR-12 | Public page works on a 360 px wide phone | Checked at 390 px in a headless browser | Partly (no real phone yet) |
| NFR-13/14 | Plain English; no restricted or non-commercial licences | Checked by automated document tests | Yes |

## 3.5 Security requirements

Table: Security requirements

| ID | Requirement | Status |
|---|---|---|
| SR-01 | Password (Argon2id) and one-time code (TOTP) for all staff | Built |
| SR-02 | Role and case check on every route; deny by default | Built |
| SR-03 | AES-256-GCM encryption, one data key per object, keys held in OpenBao | Built |
| SR-04 | SHA-256, HMAC fingerprints, Ed25519 signatures, Merkle log, standard libraries only | Built |
| SR-05 | TLS on external and internal connections | Partly: HTTPS at the edge. Hops between containers are plain HTTP on an internal network |
| SR-06 | File type, size and virus checks with quarantine | Built |
| SR-07 | Security headers, CSRF protection, rate limits | Built |
| SR-08 | Automated tests and security scanners in CI | Built |

## 3.6 Assumptions and constraints

- **Team:** a student team working part time around exams.
- **Hardware:** development and demonstration on a laptop with 16 GB RAM and no GPU. All models run on the CPU.
- **Data:** all documents are synthetic. No real FIR or personal data is used.
- **The original:** it is assumed genuine when uploaded. The system checks later copies against it.
- **Timestamps:** the default timestamp service is a local test service, not a trusted authority.
- **Licences:** every library and model must allow commercial use. Non-commercial licences are rejected.
- **Purpose:** this is a demonstration deployment, not a production system.
