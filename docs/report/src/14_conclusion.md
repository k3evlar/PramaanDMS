# 14. Conclusion and Future Work

## 14.1 Conclusion

Pramaan DMS set out to answer one question for legal documents: is this copy the same as the original, and if not, what changed? An exact hash cannot answer it, because it treats every rescan as an edit and cannot explain a difference.

The project built a complete, working system around a new answer, the **Legal Hash**:
- exact keyed fingerprints (F) for the facts that matter in law;
- a learned binary hash (N) for the wording of the narrative;
- perceptual hashes (V) for stamps and signatures;
- four verdicts with a clear legal meaning, and a change list that names each field, its values and its place on the page.

Around it, the project built a secure evidence store designed for an insider threat: two-factor sign-in, per-file encryption with keys in a vault, write-once storage, signed and timestamped seals, a Merkle transparency log with exported tree heads, a two-person rule, and no delete. On top of it sit QR-sealed copies with a public check page, the tamper window, date checks, signed forensic reports and Section 63 drafts.

**What was measured.** On the held-out test sample, run once at frozen settings, the Legal Hash caught 87.3% of changed copies and 89.4% of Major changes, and named the changed field in 89.4% of cases. Every existing method in the benchmark either flagged almost every copy or missed most changes. All five live attacks were caught, the ZAP scans found no High or Medium issues, and 2,039 automated tests passed.

**What was not achieved.** The false alarm rate on honest test copies was 30.1%, against 10.9% on validation, and the targets of 5% (scans) and 10% (photos) were not met. No real scans or photos were measured. Pen marks are not caught.

**Overall.** The project shows that a hybrid of exact and learned fingerprints, tied to a tamper-evident log, can tell an honest copy from an edited one far better than existing methods, and can explain its answer. It is not yet accurate enough to run without an officer's review, and it is presented as a tool that supports officers, not one that replaces them.

## 14.2 Remaining work (Phase 28)

- The research paper draft and the final college format of this report.
- `docs/LIMITATIONS.md` and a user guide.
- Final demonstration data.
- A backup and restore test, and a clean install on a fresh machine.
- The real phone runs that are still open.

## 14.3 Future work

Table: Future work

| Area | Work | Expected benefit |
|---|---|---|
| Real data | A real capture set of scans and phone photos; a study with police and court staff | Honest numbers for real use; real user needs |
| Accuracy | Re-tune on more documents and templates; error analysis of the false alarms; run test_unseen | Fewer false alarms on new documents |
| Languages | Hindi and other Indian languages; MuRIL already covers them | Wider use |
| Coverage | Handwriting, pen marks, redacted copies, better stamp swap detection | Fewer known gaps |
| Speed | A GPU or a smaller model | Faster checks |
| Integration | A link to CCTNS, ICJS and e-Sakshya through the existing API | Use inside national systems |
| Analysis | A contradiction check between witness statements (stretch Phase S) | Help for investigators |
| Infrastructure | A hardware security module, a trusted time-stamp authority, TLS between containers, full log shipping | Production-grade trust |
