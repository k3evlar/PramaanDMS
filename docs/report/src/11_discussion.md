# 11. Discussion

## 11.1 Answers to the research questions

**RQ1: Can the Legal Hash separate format changes from content changes better than existing methods?**

Yes, on the simulated data used here, with a clear caveat on false alarms.
- No existing method in the benchmark separated the two: every baseline AUC on validation was between 0.40 and 0.53.
- SHA-256 and embedding similarity flagged nearly every honest copy (1.000 and 0.949). Fuzzy hashes could not link a photo to a PDF.
- The Legal Hash caught 0.873 of changed test copies with 0.301 false alarms, and it named the changed field in 0.894 of cases. No baseline can name a field.

The answer holds for simulated scans and photos of synthetic documents. Real captures could change it in either direction.

**RQ2: Does a trained binary narrative hash catch small wording edits while ignoring OCR noise, and what does each part add?**

Partly.
- On validation, the narrative hash reached an AUC of 0.960, against 0.753 for plain MuRIL similarity on the same windows. With its two rule checks it caught 74 of 80 wording edits with 2 false alarms in 159 honest copies.
- In the full system, N is what catches Minor changes: Minor caught rose from 0.250 (F only) to 0.750 (F+N) on test.
- But N did not ignore noise as well on test as on validation. Its false alarm rate alone rose from 0.013 to 0.154.

So the trained hash clearly learned to see small edits. Its tolerance of noise did not fully carry over to new documents.

**RQ3: Can linking checks to a transparency log narrow when a change happened and who had access?**

Yes, in scripted scenarios. In a scripted test and on the running system (three demo users, two QR-sealed copies, good and bad checks), the window ran from the last good check to the first bad one and listed the right people (`tools/demo_tamper_window.py`, Phase 24). Every event in the window had a log proof that checked out. It was not tested on real incidents, and its usefulness depends on how often documents are checked: frequent checkpoints give a narrow window.

## 11.2 Why false alarms rose on test

The false alarm rate on honest copies was 0.109 on validation and 0.301 on test. The confidence intervals (0.07 to 0.17, and 0.23 to 0.38) do not overlap. This is the most important negative result of the project, and it is reported as it is.

**What the numbers show:**
- **Where:** mostly on simulated scans (0.111 to 0.315) and photos (0.148 to 0.426). Digital copies also rose (0.062 to 0.146).
- **Which honest changes:** font changes (4 of 15 flagged on validation, 13 of 18 on test), spacing changes (1 of 15 to 6 of 18), and the untouched original in a scan or photo (1 of 12 to 5 of 12).
- **Which parts:** the ablation shows two causes. N alone went from 0.013 to 0.154, and F alone from 0.077 to 0.147. V barely changed (0.026 to 0.038).

**Likely reason.** The thresholds were chosen on only 6 validation documents. A narrative threshold that gave 2 false alarms on those 6 documents gave 24 on 6 others. The settings fitted the validation documents more closely than intended.

**What was not done.** Which test documents or templates cause most of the extra false alarms, and how much is OCR noise, was not analysed document by document. Nothing was re-tuned, because a second run on test after tuning would no longer be a test.

**What it means in practice.** A Tampered verdict means "an officer should look at this copy", not "someone changed it". The change view makes this quick: the officer sees the flagged field on both pages side by side. The forensic report prints these error rates.

## 11.3 Inconclusive answers

About a quarter of honest test copies (0.237) came back Inconclusive. This is by design: a field read with low confidence is never called changed. It also has a cost, because each Inconclusive copy needs a person. There is a trade-off: lowering the confidence bar reduces Inconclusive answers but raises false alarms.

## 11.4 What the design got right

- **Exactness where it matters.** One-digit changes in critical fields on clean input were caught 1,175 of 1,175 times. No learned model is trusted to decide whether "08-10-2025" equals "09-10-2025".
- **Explanations.** Every Tampered verdict names the field, both values and the place on the page. This is what makes a false alarm cheap to clear.
- **Content, not just the QR.** The public check compares page content with the sealed record, which is why all 8 QR replay attempts were caught.
- **Detection where prevention is impossible.** The attacks that software cannot prevent, such as a database edit by an insider, were all detected.

## 11.5 Comparison with the gap in the literature

Chapter 2 found no approach that both ignores capture changes and catches small content edits while naming the changed legal field, and none that links verification to a tamper-evident custody log. Pramaan does all of these in one working system. The measured quality of the first part is the honest limit: it works, but with too many false alarms on new documents for unsupervised use.
