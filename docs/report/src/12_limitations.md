# 12. Limitations

The limits below are stated openly. Each one is also recorded in `PROGRESS.md` or `DECISIONS.md`.

## 12.1 Evaluation limits

1. **No real captures were measured.** Every scan and photo result comes from software-simulated captures. The planned real capture set (400 captures) was cut (D218).
2. **The test sample is small.** It has 6 documents (330 changed and 156 honest copies). Confidence intervals are given, but they are wide.
3. **The test_unseen split was not run** with the full Legal Hash (D220). How well the models handle unseen templates is measured only for OCR and field extraction.
4. **The data is synthetic.** Real FIRs may use layouts, wording and stamps that the generator never made.
5. **No user study.** No police officer, clerk or lawyer has used the system. User needs are the team's best assumption.
6. **The false alarm gap was not analysed** document by document (section 11.2).

## 12.2 Method limits

1. **False alarms:** about 30 in 100 honest test copies were flagged (11 in 100 on validation).
2. **Inconclusive answers:** about a quarter of honest test copies.
3. **Pen marks are not caught.** The visual check found 0 of 90 on validation. Stamp swaps were caught only 7 of 21 times.
4. **English only,** typed or printed. No Hindi or other Indian languages, and no handwriting.
5. **Redacted copies are not supported.** They are rejected with a message.
6. **A staff check of a QR-sealed PDF** reads the QR block as a new stamp and says Tampered. The public check page should be used for QR-sealed copies.
7. **A phone-like photo of an unchanged QR-sealed copy** once gave "We could not check this copy" on the running system, while the PDF of the same copy matched. This is under review.
8. **Text under the QR block** cannot be checked.
9. **Speed:** about 10 seconds per page with OCR on a laptop CPU. The first check after a start is slow while the models load.

## 12.3 System limits

1. **Demonstration infrastructure:**
   - the time service is a local test authority, not a trusted one;
   - OpenBao stands in for a hardware security module, and its unseal key is kept on the same laptop;
   - connections between containers are plain HTTP on an internal network.
2. **An insider with full server, database and key access** can still destroy data. The design detects this but cannot prevent it.
3. **Logs are not shipped** to a separate system. Only signed tree heads are exported.
4. **No link to real police systems** (CCTNS, ICJS, e-Sakshya), although the API could be called by such systems.
5. **No signed-in or active security scan** was run.
6. **Not tried on a real phone** by a person.
7. **Backup and restore** has not been tested yet (Phase 28).
8. **Small interface gaps:** the Ctrl+K search uses sample data, and the "Add a member" list shows only the demo people.

## 12.4 Scope limits

- **The original is trusted.** The system checks copies against the original. It cannot tell whether the original was true when it was uploaded.
- **No legal standing is claimed.** Verdicts are advice for officer review. The Section 63 output is a draft. The system is designed in line with standards and claims no certification.
