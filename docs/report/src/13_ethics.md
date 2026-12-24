# 13. Ethical, Legal and Professional Considerations

## 13.1 Ethical issues and how they are handled

Table: Ethical issues, mitigations and open points

| Area | Issue | Mitigation in place | Still open |
|---|---|---|---|
| Privacy | Legal documents hold names, addresses and allegations. A leak can harm people | Synthetic data only; content encrypted; case-level access; no content in logs or public answers; the public visitor's address stored only as a keyed hash | Real use would need a data protection review |
| Consent | Photographs and test accounts involve people | Public photos are deleted after the check; the capture tool removes photo metadata | Written consent from anyone who takes or appears in real captures; a privacy notice on the public page |
| Security | Stolen accounts or files could expose or alter evidence | One-time codes, lockout, encryption, virus scan, HTTPS, CI scanners, no secrets in git | TLS between containers; a team review; an authenticated security scan |
| Insider misuse | An admin or officer may read or change what they should not | Admin cannot read evidence; two-person rule; no delete; tamper-evident log exported daily | An attacker holding the database, the key service and the host together may go unnoticed unless kept tree heads are compared |
| Accuracy and safety | A wrong verdict could cast doubt on honest evidence or an officer, or miss a real change | Inconclusive instead of guessing; every change shown with its place; error rates printed in reports; a person decides | On test, 30% of honest copies raised a false alarm and 13% of changed copies were missed; pen marks are not caught |
| Fairness | English only; poor cameras and bad light give more Inconclusive answers; synthetic layouts may not match real police stations | Limits stated; results reported by capture type | Real captures; more layouts; Indian languages |
| Accessibility | Some users may not be able to use the screens | Plain English, ARIA labels, accessibility lint rules, narrow-screen layout | A screen reader test and a real phone test |
| Fair reading of the tamper window | Listing who had access may look like blame | The window shows access and time only, with log proofs | A clear statement on screen and in reports that presence is not proof of wrongdoing |
| Staff privacy | Logs record staff actions | Only metadata is logged; the full log is for the Auditor, a document timeline for case members | A retention and review policy for real use |
| Misuse of the public page | Probing, scraping or flooding | Fixed messages, rate limits, random tokens, a bounded queue | Protection against large distributed floods |
| Licences | Using code, models or data without permission | Licence table; non-commercial and restricted licences rejected; sources cited | The GPL tool ssdeep is used for evaluation only and must stay out of the product |
| Honesty and AI use | AI tools can invent facts or overstate results | Citations checked against publisher pages and DOI records; numbers only from real runs; AI use disclosed | A team member's sign-off on the citation and legal checks |
| Legal claims | Users might treat the output as legal proof | Words such as "tamper-evident" and "draft for officer review"; no claim about legal standing | A legal review before any real use |

## 13.2 Professional responsibilities

The team took the eight principles of the ACM and IEEE-CS Software Engineering Code of Ethics [44] as its guide.

Table: Commitments under the code of ethics

| Principle | Commitment in this project |
|---|---|
| Public | Protect people named in documents, and say clearly where the system can be wrong |
| Client and employer | Answer the problem statement, and say what is out of scope |
| Product | Test security and verification logic, record defects, and do not hide cut work |
| Judgment | Report real results, including targets that were missed |
| Management | Plan realistically, share the work, keep risks visible |
| Profession | Respect licences, cite sources, disclose AI assistance |
| Colleagues | Review each other's work and credit contributions fairly |
| Self | Understand the submitted work well enough to explain and defend it |

## 13.3 Legal context considered

- **Bharatiya Sakshya Adhiniyam 2023, Section 63** [40] concerns electronic records and a certificate that includes hash values. The system's output is only a draft for officer review.
- **Digital Personal Data Protection Act 2023** [43] sets duties to protect personal data with reasonable security safeguards. Parts of the Act come into force in phases. The design is made in line with the safeguard duty.
- **CERT-In Directions of 28 April 2022** [51] cover time synchronisation and log retention. They shaped the logging requirements.
- **Signatures.** The Ed25519 seals are system integrity signatures. They are not digital or electronic signatures under the Information Technology Act 2000.

This section is a student summary of the texts listed in `docs/REQUIREMENTS.md`. It is not legal advice.
