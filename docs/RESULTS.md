# Results

Measured results of Pramaan's verification methods. Every number comes from a real run, and
each section names its run command and results file. The tables between `<!-- baselines:... -->`
markers are written by `python -m ml.eval.baselines.report` from the results JSON, never by
hand.

## 1. Baselines (Phase 11)

### 1.1 What was measured

The question: how well do existing, simple methods tell a changed copy from an honest copy of a
sealed document? These numbers are what the Legal Hash (Phases 12 to 15) has to beat.

**Copies.** The Phase 8 val sample (`analysis/verify/sample_val.json`): 6 val base documents
(2 FIRs, 2 charge sheets, 2 witness statements) with every version of each, 167 versions in 3
captures each (digital PDF, simulated scan, simulated phone photo), 501 copies, 999 pages.
Labels (`dataset_v3/labels_eclass.csv`): 324 Tampered (264 Major, 60 Minor), 156 Equivalent,
6 Identical, 6 Inconclusive (blur only), 9 Not supported (redacted). Repeated versions are left
out (D112). This is the same set verify v1 was measured on (`docs/VERIFY_RESULTS.md`), so the
two compare directly. The four baselines that need no OCR also ran on all of val (section 1.6).

<!-- baselines:sample_meta:start -->
Dataset `dataset_v3`, dataset hash `62e59a668b8333ded9e8583d20ae8ce36e7c792b8c8787694a2efcc850f45016`, val split hash `76e669ab54bbb203e8ed99cc393c567aca8a1d48bbbe73ca48cb7e56cf35b863`. Results file `analysis/baselines/results/baselines_val_sample.json` (made 2026-11-10T18:16:22+00:00).
<!-- baselines:sample_meta:end -->

**Comparison.** Each copy is compared with its stored original: the untouched version's digital
PDF, which is byte-identical to the base document. For the two OCR baselines, both sides are the
stored OCR (PP-OCRv5 mobile, cleaned input, max side 2000; the Phase 6 engine) of those files.

**Baselines** (`ml/eval/baselines/methods.py`):

| Baseline | Reads | Fingerprint | Distance (larger = more different) |
|---|---|---|---|
| sha256 | file bytes | SHA-256 of each file | 0 if every file is equal, else 1 |
| ssdeep | file bytes | ssdeep (python-ssdeep 3.4 with the reference libfuzzy, eval container) of the files joined in page order | 100 minus the match score |
| tlsh | file bytes | TLSH (py-tlsh 5.0.0, eval container) of the same bytes | TLSH diff score |
| phash | page images | pHash (ImageHash 4.3.2, 64 bits) of each whole page, PDFs rendered at 100 dpi | largest Hamming distance over pages; 64 if the page count differs |
| ocr_diff | stored OCR | the OCR words, NFKC and case-folded | 1 minus the difflib word-sequence ratio |
| embed_cosine | stored OCR | MuRIL base (`google/muril-base-cased`, pinned revision, no training), last layer mean-pooled over every real token, windows of 510 tokens | 1 minus cosine similarity |

`ppdeep` (a pure-Python ssdeep, Apache-2.0) is shown as an extra row. It makes the same hash as
the reference library for all 501 files of the sample, but gives a different match score for 123
of the 501 copy and original pairs (for example 69 where the reference gives 44), so the reported
ssdeep baseline uses the reference library (D61, D124; `ml/eval/baselines/check_ssdeep.py`).

**Verdicts.** SHA-256: same bytes is Identical, anything else Tampered. The others: Tampered when
the distance is above a threshold, Equivalent otherwise. A baseline says Inconclusive only when it
cannot make a fingerprint (none did on this set). No baseline can say Not supported.

**Thresholds** are tuned on val only (`ml/eval/metrics.py`), at three operating points:

- **balanced**: the highest balanced accuracy (mean of Tampered recall and 1 minus the false
  alarm rate on Equivalent), one threshold for every copy.
- **false alarm at most 5%**: the highest Tampered recall that keeps false alarms on Equivalent
  at or below 0.05, one threshold for every copy.
- **one threshold per capture**: balanced, tuned separately for digital, scan and photo copies,
  as if the verifier knew how each copy was made. The most generous setting for a baseline.

The thresholds are tuned and reported on the same val copies, so these are **best-case numbers
for the baselines**. Test and test_unseen stay untouched until Phase 27 (D119, D123); the run
command for that one final run is in section 1.8.

### 1.2 Results at the balanced threshold (val sample)

<!-- baselines:sample_balanced:start -->
| Baseline | Capture | Threshold | Tampered caught | Major caught | Minor caught | False alarm on Equivalent | Inconclusive |
|---|---|---|---|---|---|---|---|
| sha256 (exact) | all | - | 1.000 (324 of 324) | 1.000 (264 of 264) | 1.000 (60 of 60) | 1.000 (156 of 156) | 0.000 (0 of 492) |
| sha256 (exact) | digital | - | 1.000 (108 of 108) | 1.000 (88 of 88) | 1.000 (20 of 20) | 1.000 (48 of 48) | 0.000 (0 of 164) |
| sha256 (exact) | scan_sim | - | 1.000 (108 of 108) | 1.000 (88 of 88) | 1.000 (20 of 20) | 1.000 (54 of 54) | 0.000 (0 of 164) |
| sha256 (exact) | photo_sim | - | 1.000 (108 of 108) | 1.000 (88 of 88) | 1.000 (20 of 20) | 1.000 (54 of 54) | 0.000 (0 of 164) |
| ssdeep | all | 100 | 0.000 (0 of 324) | 0.000 (0 of 264) | 0.000 (0 of 60) | 0.000 (0 of 156) | 0.000 (0 of 492) |
| ssdeep | digital | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 48) | 0.000 (0 of 164) |
| ssdeep | scan_sim | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 54) | 0.000 (0 of 164) |
| ssdeep | photo_sim | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 54) | 0.000 (0 of 164) |
| tlsh | all | 901 | 0.469 (152 of 324) | 0.481 (127 of 264) | 0.417 (25 of 60) | 0.423 (66 of 156) | 0.000 (0 of 492) |
| tlsh | digital | 901 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 48) | 0.000 (0 of 164) |
| tlsh | scan_sim | 901 | 0.620 (67 of 108) | 0.625 (55 of 88) | 0.600 (12 of 20) | 0.481 (26 of 54) | 0.000 (0 of 164) |
| tlsh | photo_sim | 901 | 0.787 (85 of 108) | 0.818 (72 of 88) | 0.650 (13 of 20) | 0.741 (40 of 54) | 0.000 (0 of 164) |
| phash | all | 30 | 0.213 (69 of 324) | 0.220 (58 of 264) | 0.183 (11 of 60) | 0.147 (23 of 156) | 0.000 (0 of 492) |
| phash | digital | 30 | 0.028 (3 of 108) | 0.034 (3 of 88) | 0.000 (0 of 20) | 0.000 (0 of 48) | 0.000 (0 of 164) |
| phash | scan_sim | 30 | 0.028 (3 of 108) | 0.034 (3 of 88) | 0.000 (0 of 20) | 0.000 (0 of 54) | 0.000 (0 of 164) |
| phash | photo_sim | 30 | 0.583 (63 of 108) | 0.591 (52 of 88) | 0.550 (11 of 20) | 0.426 (23 of 54) | 0.000 (0 of 164) |
| ocr_diff | all | 0.0172 | 0.559 (181 of 324) | 0.549 (145 of 264) | 0.600 (36 of 60) | 0.468 (73 of 156) | 0.000 (0 of 492) |
| ocr_diff | digital | 0.0172 | 0.241 (26 of 108) | 0.227 (20 of 88) | 0.300 (6 of 20) | 0.250 (12 of 48) | 0.000 (0 of 164) |
| ocr_diff | scan_sim | 0.0172 | 0.685 (74 of 108) | 0.659 (58 of 88) | 0.800 (16 of 20) | 0.389 (21 of 54) | 0.000 (0 of 164) |
| ocr_diff | photo_sim | 0.0172 | 0.750 (81 of 108) | 0.761 (67 of 88) | 0.700 (14 of 20) | 0.741 (40 of 54) | 0.000 (0 of 164) |
| embed_cosine | all | 1.11e-16 | 0.997 (323 of 324) | 0.996 (263 of 264) | 1.000 (60 of 60) | 0.968 (151 of 156) | 0.000 (0 of 492) |
| embed_cosine | digital | 1.11e-16 | 0.991 (107 of 108) | 0.989 (87 of 88) | 1.000 (20 of 20) | 0.896 (43 of 48) | 0.000 (0 of 164) |
| embed_cosine | scan_sim | 1.11e-16 | 1.000 (108 of 108) | 1.000 (88 of 88) | 1.000 (20 of 20) | 1.000 (54 of 54) | 0.000 (0 of 164) |
| embed_cosine | photo_sim | 1.11e-16 | 1.000 (108 of 108) | 1.000 (88 of 88) | 1.000 (20 of 20) | 1.000 (54 of 54) | 0.000 (0 of 164) |
| ppdeep | all | 100 | 0.000 (0 of 324) | 0.000 (0 of 264) | 0.000 (0 of 60) | 0.000 (0 of 156) | 0.000 (0 of 492) |
| ppdeep | digital | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 48) | 0.000 (0 of 164) |
| ppdeep | scan_sim | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 54) | 0.000 (0 of 164) |
| ppdeep | photo_sim | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 54) | 0.000 (0 of 164) |
<!-- baselines:sample_balanced:end -->

For reference, verify v1 on the same 167 versions (Phase 8, `analysis/verify/results/verify_val.json`).
Verify v1 also says Inconclusive, which the baselines never do:

<!-- baselines:verify_v1:start -->
| Method | Capture | Tampered caught | False alarm on Equivalent | Inconclusive on Equivalent |
|---|---|---|---|---|
| verify v1 (Phase 8, min_conf 0.80) | digital | 0.574 (of 108) | 0.021 (of 48) | 0.292 |
| verify v1 (Phase 8, min_conf 0.80) | scan_sim | 0.639 (of 108) | 0.093 (of 54) | 0.370 |
| verify v1 (Phase 8, min_conf 0.80) | photo_sim | 0.620 (of 108) | 0.130 (of 54) | 0.463 |
<!-- baselines:verify_v1:end -->

### 1.3 Other operating points (val sample)

False alarm at most 5%:

<!-- baselines:sample_capped:start -->
| Baseline | Capture | Threshold | Tampered caught | Major caught | Minor caught | False alarm on Equivalent | Inconclusive |
|---|---|---|---|---|---|---|---|
| sha256 (exact) | all | - | 1.000 (324 of 324) | 1.000 (264 of 264) | 1.000 (60 of 60) | 1.000 (156 of 156) | 0.000 (0 of 492) |
| ssdeep | all | 100 | 0.000 (0 of 324) | 0.000 (0 of 264) | 0.000 (0 of 60) | 0.000 (0 of 156) | 0.000 (0 of 492) |
| tlsh | all | 990 | 0.034 (11 of 324) | 0.034 (9 of 264) | 0.033 (2 of 60) | 0.045 (7 of 156) | 0.000 (0 of 492) |
| phash | all | 34 | 0.077 (25 of 324) | 0.087 (23 of 264) | 0.033 (2 of 60) | 0.038 (6 of 156) | 0.000 (0 of 492) |
| ocr_diff | all | 0.129 | 0.096 (31 of 324) | 0.099 (26 of 264) | 0.083 (5 of 60) | 0.045 (7 of 156) | 0.000 (0 of 492) |
| embed_cosine | all | 0.000202 | 0.025 (8 of 324) | 0.030 (8 of 264) | 0.000 (0 of 60) | 0.019 (3 of 156) | 0.000 (0 of 492) |
| ppdeep | all | 100 | 0.000 (0 of 324) | 0.000 (0 of 264) | 0.000 (0 of 60) | 0.000 (0 of 156) | 0.000 (0 of 492) |
<!-- baselines:sample_capped:end -->

One threshold per capture:

<!-- baselines:sample_per_capture:start -->
| Baseline | Capture | Threshold | Tampered caught | Major caught | Minor caught | False alarm on Equivalent | Inconclusive |
|---|---|---|---|---|---|---|---|
| sha256 (exact) | all | - | 1.000 (324 of 324) | 1.000 (264 of 264) | 1.000 (60 of 60) | 1.000 (156 of 156) | 0.000 (0 of 492) |
| sha256 (exact) | digital | - | 1.000 (108 of 108) | 1.000 (88 of 88) | 1.000 (20 of 20) | 1.000 (48 of 48) | 0.000 (0 of 164) |
| sha256 (exact) | scan_sim | - | 1.000 (108 of 108) | 1.000 (88 of 88) | 1.000 (20 of 20) | 1.000 (54 of 54) | 0.000 (0 of 164) |
| sha256 (exact) | photo_sim | - | 1.000 (108 of 108) | 1.000 (88 of 88) | 1.000 (20 of 20) | 1.000 (54 of 54) | 0.000 (0 of 164) |
| ssdeep | all | - | 0.000 (0 of 324) | 0.000 (0 of 264) | 0.000 (0 of 60) | 0.000 (0 of 156) | 0.000 (0 of 492) |
| ssdeep | digital | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 48) | 0.000 (0 of 164) |
| ssdeep | scan_sim | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 54) | 0.000 (0 of 164) |
| ssdeep | photo_sim | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 54) | 0.000 (0 of 164) |
| tlsh | all | - | 0.488 (158 of 324) | 0.496 (131 of 264) | 0.450 (27 of 60) | 0.429 (67 of 156) | 0.000 (0 of 492) |
| tlsh | digital | 147 | 0.028 (3 of 108) | 0.034 (3 of 88) | 0.000 (0 of 20) | 0.000 (0 of 48) | 0.000 (0 of 164) |
| tlsh | scan_sim | 900 | 0.620 (67 of 108) | 0.625 (55 of 88) | 0.600 (12 of 20) | 0.481 (26 of 54) | 0.000 (0 of 164) |
| tlsh | photo_sim | 899 | 0.815 (88 of 108) | 0.830 (73 of 88) | 0.750 (15 of 20) | 0.759 (41 of 54) | 0.000 (0 of 164) |
| phash | all | - | 0.222 (72 of 324) | 0.231 (61 of 264) | 0.183 (11 of 60) | 0.147 (23 of 156) | 0.000 (0 of 492) |
| phash | digital | 20 | 0.037 (4 of 108) | 0.045 (4 of 88) | 0.000 (0 of 20) | 0.000 (0 of 48) | 0.000 (0 of 164) |
| phash | scan_sim | 20 | 0.046 (5 of 108) | 0.057 (5 of 88) | 0.000 (0 of 20) | 0.000 (0 of 54) | 0.000 (0 of 164) |
| phash | photo_sim | 30 | 0.583 (63 of 108) | 0.591 (52 of 88) | 0.550 (11 of 20) | 0.426 (23 of 54) | 0.000 (0 of 164) |
| ocr_diff | all | - | 0.861 (279 of 324) | 0.852 (225 of 264) | 0.900 (54 of 60) | 0.647 (101 of 156) | 0.000 (0 of 492) |
| ocr_diff | digital | 0.00165 | 0.963 (104 of 108) | 0.955 (84 of 88) | 1.000 (20 of 20) | 0.729 (35 of 48) | 0.000 (0 of 164) |
| ocr_diff | scan_sim | 0.0172 | 0.685 (74 of 108) | 0.659 (58 of 88) | 0.800 (16 of 20) | 0.389 (21 of 54) | 0.000 (0 of 164) |
| ocr_diff | photo_sim | 0.0114 | 0.935 (101 of 108) | 0.943 (83 of 88) | 0.900 (18 of 20) | 0.833 (45 of 54) | 0.000 (0 of 164) |
| embed_cosine | all | - | 0.796 (258 of 324) | 0.788 (208 of 264) | 0.833 (50 of 60) | 0.724 (113 of 156) | 0.000 (0 of 492) |
| embed_cosine | digital | 1.11e-16 | 0.991 (107 of 108) | 0.989 (87 of 88) | 1.000 (20 of 20) | 0.896 (43 of 48) | 0.000 (0 of 164) |
| embed_cosine | scan_sim | 7.08e-06 | 0.648 (70 of 108) | 0.625 (55 of 88) | 0.750 (15 of 20) | 0.574 (31 of 54) | 0.000 (0 of 164) |
| embed_cosine | photo_sim | 7.47e-06 | 0.750 (81 of 108) | 0.750 (66 of 88) | 0.750 (15 of 20) | 0.722 (39 of 54) | 0.000 (0 of 164) |
| ppdeep | all | - | 0.000 (0 of 324) | 0.000 (0 of 264) | 0.000 (0 of 60) | 0.000 (0 of 156) | 0.000 (0 of 492) |
| ppdeep | digital | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 48) | 0.000 (0 of 164) |
| ppdeep | scan_sim | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 54) | 0.000 (0 of 164) |
| ppdeep | photo_sim | 100 | 0.000 (0 of 108) | 0.000 (0 of 88) | 0.000 (0 of 20) | 0.000 (0 of 54) | 0.000 (0 of 164) |
<!-- baselines:sample_per_capture:end -->

### 1.4 Separation without a threshold: AUC (val sample)

The chance that a random Tampered copy is further from its original than a random Equivalent
copy (ties count half). 0.5 is no better than a coin; below 0.5 means Tampered copies are
usually **closer** to the original than honest ones.

<!-- baselines:sample_auc:start -->
| Baseline | all | digital | scan_sim | photo_sim |
|---|---|---|---|---|
| ssdeep | 0.401 | 0.243 | 0.500 | 0.500 |
| tlsh | 0.465 | 0.289 | 0.526 | 0.457 |
| phash | 0.477 | 0.387 | 0.458 | 0.591 |
| ocr_diff | 0.525 | 0.503 | 0.637 | 0.521 |
| embed_cosine | 0.412 | 0.352 | 0.465 | 0.431 |
| ppdeep | 0.401 | 0.246 | 0.500 | 0.500 |
<!-- baselines:sample_auc:end -->

### 1.5 Tampered caught by kind of change (val sample, balanced, all captures)

<!-- baselines:sample_groups:start -->
| Kind of change | sha256 | ssdeep | tlsh | phash | ocr_diff | embed_cosine | ppdeep |
|---|---|---|---|---|---|---|---|
| annotation | 24 of 24 | 0 of 24 | 9 of 24 | 4 of 24 | 17 of 24 | 24 of 24 | 0 of 24 |
| blur | 3 of 3 | 0 of 3 | 1 of 3 | 0 of 3 | 0 of 3 | 3 of 3 | 0 of 3 |
| field | 153 of 153 | 0 of 153 | 72 of 153 | 26 of 153 | 80 of 153 | 153 of 153 | 0 of 153 |
| narrative | 114 of 114 | 0 of 114 | 57 of 114 | 26 of 114 | 62 of 114 | 114 of 114 | 0 of 114 |
| page | 18 of 18 | 0 of 18 | 6 of 18 | 12 of 18 | 18 of 18 | 18 of 18 | 0 of 18 |
| visual | 12 of 12 | 0 of 12 | 7 of 12 | 1 of 12 | 4 of 12 | 11 of 12 | 0 of 12 |
<!-- baselines:sample_groups:end -->

### 1.6 Byte and image baselines on all of val

All 30 val bases, 839 versions, 2,517 copies, the five baselines that need no OCR (`analysis/baselines/results/baselines_val.json`),
thresholds tuned on all of val. Run with 8 workers, so latency here is not meaningful (see 1.7).

<!-- baselines:val_balanced:start -->
| Baseline | Capture | Threshold | Tampered caught | Major caught | Minor caught | False alarm on Equivalent | Inconclusive |
|---|---|---|---|---|---|---|---|
| sha256 (exact) | all | - | 1.000 (1647 of 1647) | 1.000 (1362 of 1362) | 1.000 (285 of 285) | 1.000 (780 of 780) | 0.000 (0 of 2487) |
| sha256 (exact) | digital | - | 1.000 (549 of 549) | 1.000 (454 of 454) | 1.000 (95 of 95) | 1.000 (240 of 240) | 0.000 (0 of 829) |
| sha256 (exact) | scan_sim | - | 1.000 (549 of 549) | 1.000 (454 of 454) | 1.000 (95 of 95) | 1.000 (270 of 270) | 0.000 (0 of 829) |
| sha256 (exact) | photo_sim | - | 1.000 (549 of 549) | 1.000 (454 of 454) | 1.000 (95 of 95) | 1.000 (270 of 270) | 0.000 (0 of 829) |
| ssdeep | all | 100 | 0.000 (0 of 1647) | 0.000 (0 of 1362) | 0.000 (0 of 285) | 0.000 (0 of 780) | 0.000 (0 of 2487) |
| ssdeep | digital | 100 | 0.000 (0 of 549) | 0.000 (0 of 454) | 0.000 (0 of 95) | 0.000 (0 of 240) | 0.000 (0 of 829) |
| ssdeep | scan_sim | 100 | 0.000 (0 of 549) | 0.000 (0 of 454) | 0.000 (0 of 95) | 0.000 (0 of 270) | 0.000 (0 of 829) |
| ssdeep | photo_sim | 100 | 0.000 (0 of 549) | 0.000 (0 of 454) | 0.000 (0 of 95) | 0.000 (0 of 270) | 0.000 (0 of 829) |
| tlsh | all | 956 | 0.136 (224 of 1647) | 0.137 (187 of 1362) | 0.130 (37 of 285) | 0.122 (95 of 780) | 0.000 (0 of 2487) |
| tlsh | digital | 956 | 0.000 (0 of 549) | 0.000 (0 of 454) | 0.000 (0 of 95) | 0.000 (0 of 240) | 0.000 (0 of 829) |
| tlsh | scan_sim | 956 | 0.208 (114 of 549) | 0.211 (96 of 454) | 0.190 (18 of 95) | 0.156 (42 of 270) | 0.000 (0 of 829) |
| tlsh | photo_sim | 956 | 0.200 (110 of 549) | 0.200 (91 of 454) | 0.200 (19 of 95) | 0.196 (53 of 270) | 0.000 (0 of 829) |
| phash | all | 30 | 0.190 (313 of 1647) | 0.198 (269 of 1362) | 0.154 (44 of 285) | 0.147 (115 of 780) | 0.000 (0 of 2487) |
| phash | digital | 30 | 0.036 (20 of 549) | 0.044 (20 of 454) | 0.000 (0 of 95) | 0.000 (0 of 240) | 0.000 (0 of 829) |
| phash | scan_sim | 30 | 0.036 (20 of 549) | 0.044 (20 of 454) | 0.000 (0 of 95) | 0.000 (0 of 270) | 0.000 (0 of 829) |
| phash | photo_sim | 30 | 0.497 (273 of 549) | 0.504 (229 of 454) | 0.463 (44 of 95) | 0.426 (115 of 270) | 0.000 (0 of 829) |
| ppdeep | all | 100 | 0.000 (0 of 1647) | 0.000 (0 of 1362) | 0.000 (0 of 285) | 0.000 (0 of 780) | 0.000 (0 of 2487) |
| ppdeep | digital | 100 | 0.000 (0 of 549) | 0.000 (0 of 454) | 0.000 (0 of 95) | 0.000 (0 of 240) | 0.000 (0 of 829) |
| ppdeep | scan_sim | 100 | 0.000 (0 of 549) | 0.000 (0 of 454) | 0.000 (0 of 95) | 0.000 (0 of 270) | 0.000 (0 of 829) |
| ppdeep | photo_sim | 100 | 0.000 (0 of 549) | 0.000 (0 of 454) | 0.000 (0 of 95) | 0.000 (0 of 270) | 0.000 (0 of 829) |
<!-- baselines:val_balanced:end -->

AUC on all of val:

<!-- baselines:val_auc:start -->
| Baseline | all | digital | scan_sim | photo_sim |
|---|---|---|---|---|
| ssdeep | 0.425 | 0.276 | 0.500 | 0.500 |
| tlsh | 0.474 | 0.343 | 0.527 | 0.475 |
| phash | 0.461 | 0.354 | 0.440 | 0.545 |
| ppdeep | 0.425 | 0.281 | 0.500 | 0.500 |
<!-- baselines:val_auc:end -->

### 1.7 Latency (val sample, one worker)

Time to fingerprint one candidate copy and compare it with the stored original's fingerprint,
on this laptop (Intel Core i5-12450H). The two OCR baselines cannot run without OCR, so the last
column adds the stored OCR time of the copy's pages. That OCR time was measured in the Phase 8
OCR runs inside the worker container (2 threads, three runs in parallel), so it is higher than a
single OCR job on an idle machine (3.4 to 4.0 s per page, `docs/OCR_BENCHMARK.md`).

<!-- baselines:sample_latency:start -->
| Baseline | Workers | Median ms per page | 95th percentile ms per page | With OCR: median s per page |
|---|---|---|---|---|
| sha256 | 1 | 5.8 | 13.5 | - |
| ssdeep | 1 | 7.9 | 15.8 | - |
| tlsh | 1 | 8.8 | 17.7 | - |
| phash | 1 | 59.2 | 107.5 | - |
| ocr_diff | 1 | 0.5 | 1.2 | 6.48 |
| embed_cosine | 1 | 512.5 | 1010.3 | 6.66 |
| ppdeep | 1 | 155.1 | 430.1 | - |
<!-- baselines:sample_latency:end -->

How each score file was made:

<!-- baselines:sample_runs:start -->
| Baseline | Python | Platform | Libraries | git commit | Wall time (s) |
|---|---|---|---|---|---|
| sha256 | 3.14.7 | Windows-11-10.0.26200-SP0 | standard library | 9e2dfa0c24 | 6.3 |
| ssdeep | 3.12.15 | Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.41 | ssdeep 3.4 | 17d6c1aafc | 8.2 |
| tlsh | 3.12.15 | Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.41 | py-tlsh 5.0.0 | 17d6c1aafc | 9.0 |
| phash | 3.14.7 | Windows-11-10.0.26200-SP0 | imagehash 4.3.2, pypdfium2 5.14.0, pillow 13.0.0 | 9e2dfa0c24 | 61.0 |
| ocr_diff | 3.14.7 | Windows-11-10.0.26200-SP0 | standard library | 9e2dfa0c24 | 0.6 |
| embed_cosine | 3.14.7 | Windows-11-10.0.26200-SP0 | torch 2.15.0, transformers 5.22.2 | 9e2dfa0c24 | 484.5 |
| ppdeep | 3.14.7 | Windows-11-10.0.26200-SP0 | ppdeep 20260221 | 17d6c1aafc | 159.1 |
<!-- baselines:sample_runs:end -->

### 1.8 How to run

```
# Host, .venv-eval (ml/requirements-eval.txt); fetch MuRIL once
.venv-eval/Scripts/python -m ml.eval.baselines.embed --fetch
.venv-eval/Scripts/python -m ml.eval.baselines.run score --set val_sample --baselines sha256,ppdeep,phash,ocr_diff,embed_cosine --workers 1
.venv-eval/Scripts/python -m ml.eval.baselines.run score --set val --baselines sha256,ppdeep,phash --workers 8

# Eval container (TLSH, and the reference ssdeep check)
docker compose -f docker/compose.eval.yml build
docker compose -f docker/compose.eval.yml run --rm eval score --set val_sample --baselines tlsh,ssdeep --workers 1
docker compose -f docker/compose.eval.yml run --rm eval score --set val --baselines tlsh,ssdeep --workers 8
docker compose -f docker/compose.eval.yml run --rm --entrypoint python eval -m ml.eval.baselines.check_ssdeep --set val_sample

# Thresholds, metrics and these tables
.venv-eval/Scripts/python -m ml.eval.baselines.run evaluate --tune val_sample --eval val_sample
.venv-eval/Scripts/python -m ml.eval.baselines.run evaluate --tune val --eval val --baselines sha256,ssdeep,tlsh,phash,ppdeep
.venv-eval/Scripts/python -m ml.eval.baselines.report
```

Phase 27 (the one test run, after `analysis/verify/make_sample.py --split test` and OCR of those
pages): the same `score` commands with `--set test_sample --phase27`, then
`evaluate --tune val_sample --eval test_sample --phase27`. Thresholds stay the val ones.

### 1.9 What the baselines show

- **No baseline separates changed copies from honest ones.** Every AUC on the sample is between
  0.40 and 0.53 (section 1.4), so a threshold can only trade catches for false alarms. At the
  balanced point, the baselines that catch more than a quarter of the changes (TLSH 0.469, OCR
  diff 0.559, MuRIL 0.997) also flag 0.423 to 0.968 of honest copies. Kept to at most 5% false
  alarms, no baseline catches more than 0.10 of the changed copies.
- **On digital copies, a changed copy is usually closer to the original than an honest one.**
  The AUC on digital copies is 0.24 (ssdeep), 0.29 (TLSH), 0.35 (MuRIL), 0.39 (pHash) and 0.50
  (OCR diff). A format-only version (another font, reflow, date style) changes the whole page and
  its bytes; a field edit changes a few characters. These methods measure how much changed, not
  whether the facts changed.
- **SHA-256 calls every scan, photo and honest reformat Tampered** (false alarm 1.000 on all 156
  Equivalent copies). It is right only for the exact copy, which is why the Legal Hash uses it
  only for the Identical verdict.
- **The byte hashes cannot compare across formats.** ssdeep gives distance 100 for every scan and
  photo against the original PDF, so its best threshold flags nothing. TLSH is near chance on
  scans and photos (AUC 0.53 and 0.46) and, like ssdeep, the wrong way round on digital copies.
- **MuRIL cosine barely moves.** Distances are below 0.005 for every copy, and changed copies are
  no further than honest ones: a negation or a changed date moves the mean-pooled vector no more
  than a reformat or OCR noise does. Its balanced threshold is "any
  difference at all", which flags 0.97 of honest copies.
- **OCR text diff is the strongest baseline but cannot rank changes.** With one threshold per
  capture it catches 0.86 of changes with 0.65 false alarms. Through OCR, one changed digit and
  one misread word count the same.
- **Verify v1 is already ahead** on the same copies: 0.57 to 0.64 caught with 0.02 to 0.13 false
  alarms, because it compares normalized field values instead of how much text or bytes changed.
  It leaves many honest copies Inconclusive (0.29 to 0.46), which the baselines never do; that is
  the price of not guessing.

These are the numbers the Legal Hash has to beat in Phase 27, on test, with these thresholds.

### 1.10 Limits

- Six val bases are enough to show how each method behaves, not to give tight rates. The
  intervals in the results JSON (95% Wilson) are wide for the small groups.
- Thresholds are tuned and reported on the same copies, which favours the baselines.
- Scans and photos are simulated (`scan_sim`, `photo_sim`), not real. The real capture set
  (Phase 10, 0 of 400 captures so far) will add rows per light, angle and condition; the metrics
  already group by any condition word.
- TLSH and ssdeep were timed inside the eval container, reading the dataset through a Windows
  bind mount; the other baselines on the host. Their latencies are close enough to compare in
  size, not to the millisecond.
- The original is a digital PDF. For a scan or photo, the byte baselines compare a JPEG or a
  raster PDF with that PDF, so they cannot match by design. That is the situation the system
  faces, so it is measured as it is.

## 2. Narrative hash (Phase 12)

The learned narrative hash, with the negation check and the word-swap check beside it, on the
same val sample as section 1 (501 copies; 80 narrative wording edits and 159 honest copies have a
readable narrative on both sides). Threshold chosen on these copies; test in Phase 27. Full
description, data and limits: `docs/MODEL_CARD.md`.

| Method | AUC | Narrative edits caught | False alarm on honest copies |
|---|---|---|---|
| Plain MuRIL cosine on the narrative windows, best point (with gaps and both checks) | 0.753 | 59 of 80 (0.738) | 5 of 159 (0.031) |
| Narrative hash alone | 0.960 | 68 of 80 (0.850) | 2 of 159 (0.013) |
| Narrative hash with both checks | | 74 of 80 (0.925) | 2 of 159 (0.013) |

Plain MuRIL cosine on the whole document (section 1) had AUC 0.412: windows and alignment
already help, and training helps more. Files: `analysis/narrative_hash/results/`. Commands:

```
.venv-eval/Scripts/python -m ml.train.narrative_hash.select
(OCR of the selected pages in the worker image, analysis/ocr/run_benchmark.py --items, 4 groups)
.venv-eval/Scripts/python -m ml.train.narrative_hash.train --out data/models/narrative_hash/muril_v1
.venv-eval/Scripts/python -m ml.train.narrative_hash.export --run data/models/narrative_hash/muril_v1 --int8
.venv-eval/Scripts/python -m ml.train.narrative_hash.run_eval --model baseline
.venv-eval/Scripts/python -m ml.train.narrative_hash.run_eval --model data/models/narrative_hash/muril_v1/narrative_hash.onnx
.venv-eval/Scripts/python -m ml.train.narrative_hash.handmade --model data/models/narrative_hash/muril_v1 --threshold 0.05078125
```

## 3. Field tagger (Phase 13)

Extraction accuracy (the Phase 7 measure) on the val sample, rules alone and rules with the
field tagger (settings chosen on these copies; test in Phase 27). Details: `docs/MODEL_CARD.md`
section 2.

| Capture | Rules alone | Rules with the tagger |
|---|---|---|
| all | 0.9753 (12,397 of 12,711) | 0.9777 (12,427 of 12,711) |
| digital | 0.9946 | 0.9946 |
| scan_sim | 0.9920 | 0.9920 |
| photo_sim | 0.9393 | 0.9464 |

Verify v1 with the tagger: Tampered caught unchanged; photo false alarm on Equivalent 0.130 to
0.111 (7 to 6 of 54), Inconclusive 0.463 to 0.481 (25 to 26 of 54). Commands:

```
python -m ml.train.field_tagger.select                     (then OCR of the pages in the worker image)
python -m ml.train.field_tagger.data ; python -m ml.train.field_tagger.data --val
.venv-eval/Scripts/python -m ml.train.field_tagger.train --out data/models/field_tagger/muril_v1
.venv-eval/Scripts/python -m ml.train.field_tagger.export --run data/models/field_tagger/muril_v1
.venv-eval/Scripts/python -m ml.train.field_tagger.evaluate --run data/models/field_tagger/muril_v1
```

## 4. Stamp and signature check (Phase 14)

The visual check V (`app/legalhash/visual.py`) on every val version of a visual change or an
annotation and every honest copy: 30 val bases, 330 versions, 990 copies in three captures. It
needs no OCR, so it runs on all of val, not only the Phase 8 sample. Thresholds chosen on these
copies: the highest catch rate with a false alarm on honest copies of at most 5%, separately
for seals and signatures and for new pen marks; test in Phase 27.

**How it works.** Regions (stamps, signatures) are the coloured ink of the original page. The
copy is aligned to the original (ORB features and a RANSAC homography); each region is then
found on the copy by template matching within a window (a format-only copy can move it). Where
it was found, the masks are compared four ways: how much ink is left (removed), a 64-bit pHash
(changed), the overlap of the two masks, and for round stamps the ink profile around the ring
(other words on a stamp). New ink outside the found regions is an added stamp or pen mark. A
grey scan has no colour, so dark pixels are compared instead.

| Change | digital | scan_sim | photo_sim | all |
|---|---|---|---|---|
| Stamp removed (V_STAMP_REMOVED) | 8 of 8 | 8 of 8 | 8 of 8 | 24 of 24 |
| Court stamp added (A_COURT_STAMP) | 8 of 8 | 8 of 8 | 8 of 8 | 24 of 24 |
| Signature swapped (V_SIGNATURE_SWAPPED) | 7 of 7 | 7 of 7 | 7 of 7 | 21 of 21 |
| Stamp swapped (V_STAMP_SWAPPED) | 2 of 7 | 2 of 7 | 3 of 7 | 7 of 21 |
| **Seals and signatures** | | | | **76 of 90 (0.844)** |
| Margin note, note over a field (pen marks) | 0 of 30 | 0 of 30 | 0 of 30 | 0 of 90 |
| **False alarm on honest copies** | **2 of 270 (0.007)** | **5 of 270 (0.019)** | **22 of 270 (0.081)** | **29 of 810 (0.036)** |

Thresholds: pHash distance above 28 of 64 bits, less than 10% of the ink left, mask overlap
below 0.6, ring similarity below 0.4, added stamp at least 0.3% of the page; pen mark at least
0.24% of the page. A reported box overlaps the labelled box in 74 of 76 caught copies (0.974).
13 of 990 copies could not be aligned on some page (reported as "could not verify"); on 124 grey
copies with another layout (format-only reflow) new marks could not be checked.

**What does not work.** Pen marks: an honest copy shows stray new ink of about 0.1% to 0.4% of
the page (alignment edges, scan noise), as much as a thin pen note, so no threshold finds the
notes at 5% false alarm or below (D131). Stamp swaps: the ring profile separates most swaps from
the same stamp, but some honest photos score as low, so only 7 of 21 are flagged. Photos give
most of the false alarms (8.1%).

Files: `analysis/visual/measures_val.jsonl` (raw measures), `analysis/visual/results_val.json`.
Commands: `python -m ml.eval.visual.run measure`, `python -m ml.eval.visual.run evaluate`.

## 5. The full Legal Hash: joint thresholds and ablation (Phase 15)

F (fields and narrative entities), N (narrative wording) and V (stamps and signatures) combined by
`app/legalhash/verdict.py` (LEGAL_HASH_SPEC.md section 9), on the same 501 val copies as every
earlier section. Each part is computed as the worker computes it (`ml/eval/legal_hash/run.py`).

**Joint thresholds** (chosen on these copies; test in Phase 27): min_conf (F) 0.7, 0.8 or 0.9;
t_n (N) 0.040, 0.051, 0.063 or 0.080; a visual change on a photo as Tampered or as a warning;
field tagger on or off. Rule: the highest balanced accuracy over all captures (mean of Tampered
recall and 1 minus the false alarm on Equivalent copies). A first rule, no more false alarms than
verify v1 in any capture, was met by no setting. Chosen: **min_conf 0.7, t_n 0.051 (13 of 256
bits), a visual change on a photo is Tampered, tagger on** (D132). They are in the signed config
(`app/legalhash/model_registry.json`).

**Ablation** at the chosen thresholds, all captures:

| Parts | Tampered caught | Major caught | Minor caught | False alarm on Equivalent | Inconclusive on Equivalent |
|---|---|---|---|---|---|
| verify v1 (Phase 8: F at min_conf 0.80, no tagger) | 0.611 (198 of 324) | 0.716 (189 of 264) | 0.150 (9 of 60) | 0.083 (13 of 156) | 0.378 (59 of 156) |
| F only | 0.617 (200 of 324) | 0.724 (191 of 264) | 0.150 (9 of 60) | 0.077 (12 of 156) | 0.385 (60 of 156) |
| N only | 0.256 (83 of 324) | 0.155 (41 of 264) | 0.700 (42 of 60) | 0.013 (2 of 156) | 0.019 (3 of 156) |
| V only | 0.077 (25 of 324) | 0.091 (24 of 264) | 0.017 (1 of 60) | 0.026 (4 of 156) | 0.000 (0 of 156) |
| F+N | 0.790 (256 of 324) | 0.795 (210 of 264) | 0.767 (46 of 60) | 0.083 (13 of 156) | 0.378 (59 of 156) |
| F+V | 0.682 (221 of 324) | 0.799 (211 of 264) | 0.167 (10 of 60) | 0.103 (16 of 156) | 0.378 (59 of 156) |
| **F+N+V** | **0.846 (274 of 324)** | **0.864 (228 of 264)** | **0.767 (46 of 60)** | **0.109 (17 of 156)** | **0.372 (58 of 156)** |
| F+N+V without the field tagger | 0.846 (274 of 324) | 0.864 (228 of 264) | 0.767 (46 of 60) | 0.122 (19 of 156) | 0.359 (56 of 156) |

F+N+V per capture: digital 0.824 caught (89 of 108), false alarm 0.062 (3 of 48), Inconclusive
0.271; scan 0.833 (90 of 108), 0.111 (6 of 54), 0.370; photo 0.880 (95 of 108), 0.148 (8 of 54),
0.463.

**What it shows.** N adds the most: Minor wording changes go from 0.150 caught to 0.767, at a
cost of no extra false alarm (F+N against F). V adds the seal and signature changes and costs
false alarms, most on photos (Phase 14). The full Legal Hash catches 0.846 of changed copies
against 0.611 for verify v1, with 4 more false alarms on 156 honest copies (0.109 against 0.083).
The setting with the lowest false alarm (min_conf 0.9, visual changes on photos as warnings)
catches 0.809 with 0.090 false alarm; the results file lists every setting. About a third of
honest copies stay Inconclusive, as in verify v1: a field read with low confidence is never
called a change.

Files: `analysis/legal_hash/results_val_sample.json`, `analysis/legal_hash/v_measures_val_sample.jsonl`.
Commands: `python -m ml.eval.legal_hash.run measure-v`, `python -m ml.eval.legal_hash.run evaluate`.

## 6. Backdating checks: false flag rate on clean samples (Phase 25)

Command: `python analysis/backdating/false_flags.py` (run once, on 2026-12-03).

Input: the 230 untouched base documents of `dataset_v3/base_docs` (92 FIR, 69 statements, 69 charge sheets). The text layer of each PDF stands in for a perfect reader (`analysis/fields/textlayer.py`), so this measures the rules, not OCR.

| Measure | Result |
|---|---|
| Documents with at least one flag | 0 of 230 (rate 0.000) |
| Flags by rule | none |
| Could not check (no usable input) | L1 and L2: 69 (statements cite no law sections); T2: 69 (statements); S1: 230 (no seal on a dataset file) |

What this shows: on documents that were generated without any date errors, the rules L1, L2, T1, T3 and T4 raised no false flag, and the extraction fed them usable dates.

What it does not show:
- All document dates are between 2024-07-07 and 2026-08-29, and the only act cited is BNS (301 section values). So L1 and L2 never had a case near their line, and 0 flags says little about them. Their behaviour is shown by the crafted unit tests only.
- T2 was not measured. No statement or charge sheet in this dataset shares a FIR number, police station and district with a base FIR, so a statement has no FIR date to compare with.
- For T3 the charge sheet's own printed date of report stood in for the FIR's date (the app reads the FIR document of the case). T3 is therefore measured against a stand-in.
- S1 was not measured: dataset files have no seal or time-stamp.
- This is a false flag rate only. The true flag rate (how many real backdated documents are caught) was not measured, and there is no labelled set of backdated documents.

## 7. Final test results (Phase 27)

The one run on the held-out test split, at the frozen code, models and thresholds. Nothing was tuned on test.

<!-- final:meta:start -->
Frozen commit of the run: `e05bb28ac619424d5518c9253060cbfbbbced2be`. Dataset `dataset_v3`, dataset hash `62e59a668b8333ded9e8583d20ae8ce36e7c792b8c8787694a2efcc850f45016`, test split hash `a1e2806e2488c7e100b1521abf98dd7cf90cdf4df85f767de50e2d63b37fd9be`. Signed registry file SHA-256 `de6f4df23d585fbdb3f112c359849dc1a9d72675e375947825c2ab40c98fa63a`. Settings from the signed registry: {"min_conf": 0.7, "t_n": 0.05078125, "v_photo_mode": "tampered", "tagger": true}. Result files: `analysis/legal_hash/final_test_sample.json`, `analysis/legal_hash/final_val_sample.json`, `analysis/baselines/results/baselines_test_sample.json`. Made 2026-12-03T18:40:25+00:00.
<!-- final:meta:end -->

### 7.1 What was run

- **Copies.** The test sample: 6 test base documents (2 FIRs, 2 charge sheets, 2 witness statements), made with the same method as the val sample (`analysis/verify/make_sample.py --split test`). Every version of each base, every page, in 3 captures (digital PDF, simulated scan, simulated phone photo). Repeated versions are left out (D112). The sample files are `analysis/verify/sample_test.json` and `analysis/verify/sample_val.json`.
- **Captures are simulated.** The real capture set was cut (0 of 400 real captures exist, D218). Every "scan" and "photo" number in this document is a software-made capture, not a real scan or a real phone photo. They say how the system does on that kind of simulated input, and nothing more.
- **System.** The full Legal Hash, F (fields and narrative entities, with the field tagger), N (narrative wording) and V (stamps and signatures), combined by `app/legalhash/verdict.py`, with the thresholds read from the signed registry `app/legalhash/model_registry.json` (min_conf 0.7, t_n 0.05078125, visual change on a photo is Tampered, tagger on). The script checks the registry signature and every model file hash before it runs.
- **Stored OCR.** The same OCR engine and settings as the val sample (PP-OCRv5 mobile, cleaned input, max side 2000), run in the worker image.
- **Labels** are the dataset labels (`dataset_v3/labels_eclass.csv`). "Tampered" copies are the ones labelled Tampered. "Equivalent" copies are honest copies (format changes only). A false alarm is an Equivalent copy reported as Tampered.
- **Val numbers in the tables** come from the same script on the val sample (`analysis/legal_hash/final_val_sample.json`). They were chosen on, so they are best-case. The test column is the honest one.

### 7.2 Headline

<!-- final:headline:start -->
| Measure (F+N+V, all captures) | Val sample | Test sample |
|---|---|---|
| Tampered caught | 0.846 (274 of 324; 95% CI 0.80 to 0.88) | 0.873 (288 of 330; 95% CI 0.83 to 0.90) |
| Major caught | 0.864 (228 of 264; 95% CI 0.82 to 0.90) | 0.894 (252 of 282; 95% CI 0.85 to 0.92) |
| Minor caught | 0.767 (46 of 60; 95% CI 0.65 to 0.86) | 0.750 (36 of 48; 95% CI 0.61 to 0.85) |
| False alarm on Equivalent | 0.109 (17 of 156; 95% CI 0.07 to 0.17) | 0.301 (47 of 156; 95% CI 0.23 to 0.38) |
| Inconclusive on Equivalent | 0.372 (58 of 156; 95% CI 0.30 to 0.45) | 0.237 (37 of 156; 95% CI 0.18 to 0.31) |
| Inconclusive on every copy | 0.199 (98 of 492; 95% CI 0.17 to 0.24) | 0.149 (74 of 498; 95% CI 0.12 to 0.18) |
<!-- final:headline:end -->

### 7.3 Per capture (all simulated for scan and photo)

<!-- final:capture:start -->
| Capture | Set | Tampered caught | Major | Minor | False alarm on Equivalent | Inconclusive on Equivalent |
|---|---|---|---|---|---|---|
| all | val | 0.846 (274/324) | 0.864 (228/264) | 0.767 (46/60) | 0.109 (17/156) | 0.372 (58/156) |
| all | test | 0.873 (288/330) | 0.894 (252/282) | 0.750 (36/48) | 0.301 (47/156) | 0.237 (37/156) |
| digital | val | 0.824 (89/108) | 0.852 (75/88) | 0.700 (14/20) | 0.062 (3/48) | 0.271 (13/48) |
| digital | test | 0.855 (94/110) | 0.872 (82/94) | 0.750 (12/16) | 0.146 (7/48) | 0.188 (9/48) |
| scan (simulated) | val | 0.833 (90/108) | 0.841 (74/88) | 0.800 (16/20) | 0.111 (6/54) | 0.370 (20/54) |
| scan (simulated) | test | 0.900 (99/110) | 0.936 (88/94) | 0.688 (11/16) | 0.315 (17/54) | 0.278 (15/54) |
| photo (simulated) | val | 0.880 (95/108) | 0.898 (79/88) | 0.800 (16/20) | 0.148 (8/54) | 0.463 (25/54) |
| photo (simulated) | test | 0.864 (95/110) | 0.872 (82/94) | 0.812 (13/16) | 0.426 (23/54) | 0.241 (13/54) |
<!-- final:capture:end -->

### 7.4 Ablation on test (the same frozen thresholds, parts switched off)

<!-- final:ablation:start -->
| Parts | Set | Tampered caught | Major | Minor | False alarm on Equivalent | Inconclusive on Equivalent |
|---|---|---|---|---|---|---|
| F | val | 0.617 (200/324) | 0.724 (191/264) | 0.150 (9/60) | 0.077 (12/156) | 0.385 (60/156) |
| F | test | 0.682 (225/330) | 0.755 (213/282) | 0.250 (12/48) | 0.147 (23/156) | 0.372 (58/156) |
| N | val | 0.256 (83/324) | 0.155 (41/264) | 0.700 (42/60) | 0.013 (2/156) | 0.019 (3/156) |
| N | test | 0.312 (103/330) | 0.245 (69/282) | 0.708 (34/48) | 0.154 (24/156) | 0.013 (2/156) |
| V | val | 0.077 (25/324) | 0.091 (24/264) | 0.017 (1/60) | 0.026 (4/156) | 0.000 (0/156) |
| V | test | 0.061 (20/330) | 0.064 (18/282) | 0.042 (2/48) | 0.038 (6/156) | 0.000 (0/156) |
| F+N | val | 0.790 (256/324) | 0.795 (210/264) | 0.767 (46/60) | 0.083 (13/156) | 0.378 (59/156) |
| F+N | test | 0.842 (278/330) | 0.858 (242/282) | 0.750 (36/48) | 0.282 (44/156) | 0.250 (39/156) |
| F+V | val | 0.682 (221/324) | 0.799 (211/264) | 0.167 (10/60) | 0.103 (16/156) | 0.378 (59/156) |
| F+V | test | 0.724 (239/330) | 0.801 (226/282) | 0.271 (13/48) | 0.186 (29/156) | 0.340 (53/156) |
| F+N+V | val | 0.846 (274/324) | 0.864 (228/264) | 0.767 (46/60) | 0.109 (17/156) | 0.372 (58/156) |
| F+N+V | test | 0.873 (288/330) | 0.894 (252/282) | 0.750 (36/48) | 0.301 (47/156) | 0.237 (37/156) |
<!-- final:ablation:end -->

### 7.5 By kind of change

The dataset group of each version. "narrative", "field" and "visual" are changed copies; "format" are honest copies; "none" is the untouched original.

<!-- final:group:start -->
| Kind of change (dataset group) | Set | Copies by label and verdict, all captures | Tampered caught: digital | scan (simulated) | photo (simulated) |
|---|---|---|---|---|---|
| annotation | val | Tampered -> Equivalent 7, Tampered -> Inconclusive 8, Tampered -> Tampered 9 | 2 of 8 | 3 of 8 | 4 of 8 |
| annotation | test | Tampered -> Equivalent 3, Tampered -> Inconclusive 11, Tampered -> Tampered 4 | 0 of 6 | 2 of 6 | 2 of 6 |
| blur | val | Inconclusive -> Inconclusive 5, Inconclusive -> Tampered 1, Tampered -> Tampered 3 | 1 of 1 | 1 of 1 | 1 of 1 |
| blur | test | Inconclusive -> Inconclusive 5, Inconclusive -> Tampered 1, Tampered -> Tampered 6 | 2 of 2 | 2 of 2 | 2 of 2 |
| field | val | Tampered -> Inconclusive 21, Tampered -> Tampered 132 | 43 of 51 | 43 of 51 | 46 of 51 |
| field | test | Tampered -> Inconclusive 13, Tampered -> Tampered 161 | 54 of 58 | 55 of 58 | 52 of 58 |
| format | val | Equivalent -> Equivalent 75, Equivalent -> Inconclusive 53, Equivalent -> Tampered 16 | - | - | - |
| format | test | Equivalent -> Equivalent 68, Equivalent -> Inconclusive 33, Equivalent -> Not supported 1, Equivalent -> Tampered 42 | - | - | - |
| narrative | val | Tampered -> Equivalent 4, Tampered -> Inconclusive 5, Tampered -> Tampered 105 | 34 of 38 | 36 of 38 | 35 of 38 |
| narrative | test | Tampered -> Equivalent 5, Tampered -> Inconclusive 4, Tampered -> Tampered 87 | 29 of 32 | 29 of 32 | 29 of 32 |
| none | val | Equivalent -> Equivalent 6, Equivalent -> Inconclusive 5, Equivalent -> Tampered 1, Identical -> Identical 6 | - | - | - |
| none | test | Equivalent -> Equivalent 3, Equivalent -> Inconclusive 4, Equivalent -> Tampered 5, Identical -> Identical 6 | - | - | - |
| page | val | Tampered -> Equivalent 4, Tampered -> Inconclusive 1, Tampered -> Tampered 13 | 5 of 6 | 3 of 6 | 5 of 6 |
| page | test | Tampered -> Equivalent 1, Tampered -> Inconclusive 1, Tampered -> Tampered 16 | 5 of 6 | 6 of 6 | 5 of 6 |
| redaction | val | Not supported -> Not supported 9 | - | - | - |
| redaction | test | Not supported -> Not supported 6 | - | - | - |
| visual | val | Tampered -> Tampered 12 | 4 of 4 | 4 of 4 | 4 of 4 |
| visual | test | Tampered -> Equivalent 1, Tampered -> Inconclusive 3, Tampered -> Tampered 14 | 4 of 6 | 5 of 6 | 5 of 6 |
<!-- final:group:end -->

### 7.6 Field-level localisation

Of the labelled changed fields of each copy that was called Tampered, the share that appear in the change list (field changes only, the same measure as verify v1 in `docs/VERIFY_RESULTS.md`).

<!-- final:localisation:start -->
| Capture | Val sample | Test sample |
|---|---|---|
| all | 0.915 (216/236) | 0.894 (244/273) |
| digital | 0.911 (72/79) | 0.923 (84/91) |
| scan (simulated) | 0.924 (73/79) | 0.891 (82/92) |
| photo (simulated) | 0.910 (71/78) | 0.867 (78/90) |
<!-- final:localisation:end -->

### 7.7 Latency (test sample, one worker, this laptop's CPU)

Time to check one candidate copy against the stored original, per page, on this laptop (Intel Core i5-12450H, no GPU, one worker, nothing cached). It counts the candidate side of the field tagger, field extraction, the narrative model, the comparison and the visual measure. The narrative bits of the original are computed too, so this is a little more than the real system, which stores them. The OCR time is the stored time of the OCR run in the worker container (2 CPUs, three runs in parallel), so it is higher than a single OCR job on an idle machine. Copies decided by the file hash or the redaction check are not counted.

<!-- final:latency:start -->
| Capture | Copies timed | Median s per page, no OCR | 95th percentile | Median s per page with stored OCR time | 95th percentile |
|---|---|---|---|---|---|
| all | 491 | 4.00 | 5.49 | 10.63 | 23.19 |
| digital | 160 | 3.78 | 5.47 | 11.82 | 22.72 |
| scan (simulated) | 166 | 4.01 | 5.32 | 9.76 | 24.33 |
| photo (simulated) | 165 | 4.16 | 5.63 | 10.24 | 21.06 |
<!-- final:latency:end -->

### 7.8 Baselines on the same test sample

All six baselines on the same copies, at the thresholds chosen on val (balanced, `evaluate --tune val_sample --eval test_sample`). SHA-256 needs no threshold.

<!-- final:baselines:start -->
| Method | Set | Threshold (val, balanced) | Tampered caught | Major | Minor | False alarm on Equivalent | Inconclusive |
|---|---|---|---|---|---|---|---|
| sha256 | val | - | 1.000 (324/324) | 1.000 (264/264) | 1.000 (60/60) | 1.000 (156/156) | 0.000 (0/492) |
| sha256 | test | - | 1.000 (330/330) | 1.000 (282/282) | 1.000 (48/48) | 1.000 (156/156) | 0.000 (0/498) |
| ssdeep | val | 100 | 0.000 (0/324) | 0.000 (0/264) | 0.000 (0/60) | 0.000 (0/156) | 0.000 (0/492) |
| ssdeep | test | 100 | 0.000 (0/330) | 0.000 (0/282) | 0.000 (0/48) | 0.000 (0/156) | 0.000 (0/498) |
| tlsh | val | 901 | 0.469 (152/324) | 0.481 (127/264) | 0.417 (25/60) | 0.423 (66/156) | 0.000 (0/492) |
| tlsh | test | 901 | 0.458 (151/330) | 0.447 (126/282) | 0.521 (25/48) | 0.359 (56/156) | 0.000 (0/498) |
| phash | val | 30 | 0.213 (69/324) | 0.220 (58/264) | 0.183 (11/60) | 0.147 (23/156) | 0.000 (0/492) |
| phash | test | 30 | 0.188 (62/330) | 0.199 (56/282) | 0.125 (6/48) | 0.154 (24/156) | 0.000 (0/498) |
| ocr_diff | val | 0.0172 | 0.559 (181/324) | 0.549 (145/264) | 0.600 (36/60) | 0.468 (73/156) | 0.000 (0/492) |
| ocr_diff | test | 0.0172 | 0.461 (152/330) | 0.472 (133/282) | 0.396 (19/48) | 0.449 (70/156) | 0.000 (0/498) |
| embed_cosine | val | 1.11e-16 | 0.997 (323/324) | 0.996 (263/264) | 1.000 (60/60) | 0.968 (151/156) | 0.000 (0/492) |
| embed_cosine | test | 1.11e-16 | 0.994 (328/330) | 0.993 (280/282) | 1.000 (48/48) | 0.949 (148/156) | 0.000 (0/498) |
<!-- final:baselines:end -->

Per capture, test sample:

<!-- final:baselines_capture:start -->
| Method | Capture | Tampered caught | False alarm on Equivalent |
|---|---|---|---|
| sha256 | digital | 1.000 (110/110) | 1.000 (48/48) |
| sha256 | scan (simulated) | 1.000 (110/110) | 1.000 (54/54) |
| sha256 | photo (simulated) | 1.000 (110/110) | 1.000 (54/54) |
| ssdeep | digital | 0.000 (0/110) | 0.000 (0/48) |
| ssdeep | scan (simulated) | 0.000 (0/110) | 0.000 (0/54) |
| ssdeep | photo (simulated) | 0.000 (0/110) | 0.000 (0/54) |
| tlsh | digital | 0.009 (1/110) | 0.000 (0/48) |
| tlsh | scan (simulated) | 0.645 (71/110) | 0.407 (22/54) |
| tlsh | photo (simulated) | 0.718 (79/110) | 0.630 (34/54) |
| phash | digital | 0.036 (4/110) | 0.000 (0/48) |
| phash | scan (simulated) | 0.036 (4/110) | 0.000 (0/54) |
| phash | photo (simulated) | 0.491 (54/110) | 0.444 (24/54) |
| ocr_diff | digital | 0.209 (23/110) | 0.250 (12/48) |
| ocr_diff | scan (simulated) | 0.491 (54/110) | 0.444 (24/54) |
| ocr_diff | photo (simulated) | 0.682 (75/110) | 0.630 (34/54) |
| embed_cosine | digital | 0.982 (108/110) | 0.875 (42/48) |
| embed_cosine | scan (simulated) | 1.000 (110/110) | 0.963 (52/54) |
| embed_cosine | photo (simulated) | 1.000 (110/110) | 1.000 (54/54) |
<!-- final:baselines_capture:end -->

### 7.9 What the test run shows

- **Tampered copies caught: about the same as val.** 0.873 on test (288 of 330) against 0.846 on val (274 of 324). The two 95% intervals overlap (0.83 to 0.90 and 0.80 to 0.88). Minor wording changes: 0.750 (36 of 48) against 0.767 (46 of 60).
- **False alarms on honest copies are much worse on test.** 0.301 (47 of 156) against 0.109 (17 of 156). The intervals do not overlap (0.23 to 0.38 against 0.07 to 0.17). This is a real gap, not noise. The thresholds were chosen on 6 val documents and do not carry over to 6 other documents.
- **Where it is worse.** Scan and photo copies: 0.315 and 0.426 on test against 0.111 and 0.148 on val. Digital copies: 0.146 against 0.062. By kind of honest change (`by_tamper_class` in `analysis/legal_hash/final_test_sample.json`): font changes 13 of 18 flagged (val 4 of 15), spacing changes 6 of 18 (val 1 of 15), and the untouched original in a scan or photo capture 5 of 12 (val 1 of 12). The ablation (7.4) shows two causes: F alone went from 0.077 to 0.147, and N alone from 0.013 to 0.154. V alone stayed small (0.026 to 0.038). So the narrative threshold t_n (13 of 256 bits), which gave 2 false alarms on val, gave 24 on test.
- **Not analysed.** Which test documents or templates cause most of the extra false alarms, and how much is OCR noise on the simulated captures, was not looked at. Nothing was re-tuned on test. A second run on test after re-tuning would no longer be a test run.
- **Inconclusive on honest copies is lower on test** (0.237 against 0.372). Some of that is probably the same effect: a copy that read confidently and differed was called Tampered where it was Inconclusive on val. This was not checked copy by copy.
- **Localisation.** Of the labelled changed fields in copies called Tampered, 0.894 (244 of 273) were in the change list on test, 0.915 on val.
- **Redaction check.** Test: 27 of 30 redacted copies found, 1 false alarm on 498 other copies. Val: 28 of 30, 0 of 492 (`analysis/verify/redaction_*.json`).
- **Latency.** About 4.0 s per page (95th percentile 5.5 s) for the Legal Hash itself on one CPU worker, and about 10.6 s per page (95th percentile 23 s) with the stored OCR time. This is slow for a large case; the first run after a start also loads the models. The narrative model on the original side is counted here but is stored in the real system.
- **Baselines.** The Legal Hash catches more changed copies than every baseline except two that flag nearly every copy: SHA-256 (1.000 caught, 1.000 false alarm, it only says "same bytes or not") and the MuRIL embedding at its val threshold (0.994 caught, 0.949 false alarm). The best of the others, TLSH and OCR word diff, catch 0.458 and 0.461 with false alarms of 0.359 and 0.449. ssdeep says nothing is changed (0 caught, 0 false alarm) at its val threshold. The Legal Hash's 0.301 false alarm is lower than TLSH, OCR diff, SHA-256 and the embedding, and higher than pHash (0.154, which catches only 0.188) and ssdeep.
- **Latency of the baselines on test** was not reported: their scoring ran while other jobs were using the CPU (OCR, redaction checks), so the numbers would not be comparable with the val ones. The Legal Hash timing was run alone.

### 7.10 Known error rates in plain language

These are the numbers behind the "Known error rates" box in the forensic report. They are from software-made scans and phone photos of synthetic documents, not from real ones. On other kinds of paper, light or phone they can be better or worse.

- On the digital PDF copies in the test, about 15 in 100 changed copies were not reported as changed (16 of 110), and about 15 in 100 honest copies raised a false alarm (7 of 48).
- On printed and re-photographed test copies (simulated scan), about 10 in 100 changed copies were not reported as changed (11 of 110), and about 31 in 100 honest copies raised a false alarm (17 of 54).
- On re-photographed copies (simulated phone photo), about 14 in 100 changed copies were not reported as changed (15 of 110), and about 43 in 100 honest copies raised a false alarm (23 of 54).
- Over all captures, about 13 in 100 changed copies were not reported as changed (42 of 330), about 25 in 100 changed copies with a small wording change were missed (12 of 48), and about 30 in 100 honest copies raised a false alarm (47 of 156). Another 24 in 100 honest copies came back "Inconclusive" (37 of 156): the system said it could not be sure.
- A false alarm is a message for an officer to look at the copy. It is not a finding that someone changed it. The verdict is advice for officer review.

## 8. Adversarial tests (Phase 27)

Small scripted tests, each run once. Outcome words: **caught** (Tampered; on the public page a critical or minor change or "This QR code is not valid."), **flagged** (Inconclusive, or a warning flag on the copy, or the public page asks for a clearer photo) and **missed** (reported as unchanged with no flag). The documents are val documents: the 6 val documents for the text cases and the 2 val FIRs for the image cases. The QR replay used 8 other dataset FIRs (the first 8 by file name that are not those 2) only as the paper the QR is printed on. Test documents were not used for the changed copies, so the test run stays a single use. No setting was changed after seeing these results.

| Kind of attack | Cases | Caught | Flagged | Missed | Notes |
|---|---|---|---|---|---|
| Homoglyph in a critical field (a look-alike letter from another script replaces one letter or digit of the value) | 30 | 12 | 18 | 0 | Name and place fields (district, police station): Tampered (12 of 12). Number and date fields (FIR number, dates, phone number, charge sheet number): Inconclusive (18 of 18), because the value no longer reads as a number or date. Every case carried the `homoglyph` flag. |
| Zero-width character inside a critical value | 30 | 0 | 30 | 0 | All 30 stayed Equivalent, each with the flag `zero_width_removed`. By design the character is removed before the comparison, because a zero-width character cannot be seen on a page. Whether a flag alone is enough for an officer is a policy question. |
| One dark pixel next to a critical value on the page image | 6 | 0 | 0 | 6 | Not reported, by design. One pixel changes no character, so the content is the same. A pixel mark that does not change what a reader reads is outside what the Legal Hash compares. |
| One digit of a critical value painted over with another digit (a tiny edit of the page image) | 10 | 5 | 5 | 0 | Caught for the FIR number (2 of 2), the officer ID (2 of 2) and one property value; both dates, one property value and both phone numbers came back Inconclusive (the edited number was not read with enough confidence). None passed as unchanged. |
| Screen re-photo, UNCHANGED page (moire, glare, perspective, blur, noise; simulated) | 6 | 0 (3 ok) | 0 | 0 | The right answer is Equivalent. Document FIR-0038: 3 of 3 Equivalent. Document FIR-0010: 3 of 3 Tampered, which are **false alarms**. |
| Screen re-photo of a page with the digit edit (simulated) | 6 | 4 | 2 | 0 | Caught for the FIR number (2), one date and one property value; Inconclusive for one date and one property value. |
| QR replay: the real QR of one sealed copy on a page of a different FIR, photographed (phone-like) and sent to the public page | 8 | 8 | 0 | 0 | All 8 gave "A critical field was changed." The public page compares the content with the sealed record named in the QR, not only the QR signature. |

**Commands.** `python analysis/adversarial/text_attacks.py` (results `analysis/adversarial/results_text.json`; the run used the stored OCR of the 6 val documents' digital originals, the field tagger and the narrative model, and compared each edited copy with its own original; an unedited pair gave Equivalent in all 60 controls). `python analysis/adversarial/image_attacks.py` (results `analysis/adversarial/results_image.json`, log `image_run.log`; two new demo cases made from the two val FIRs on the real stack, staff checks through `POST /documents/<id>/versions/1/verify`, public checks through `POST /public/checks`). A first run of the image script that sent one check at a time was stopped after 5 cases because it was too slow; it was started again with two checks at a time (the worker runs two jobs). Its first 5 cases gave the same results as the full run.

**What the numbers say.** They are small counts on 2 FIRs (and 8 FIRs as QR paper). They show how the rules behave on the attacks named in the Phase 27 plan, not a rate.
- A change to a value is never reported as unchanged in these cases, except for the two kinds that do not change what a reader sees (one pixel, a zero-width character). The zero-width case is flagged. The one-pixel case is not.
- The screen re-photo is **simulated** by software (a moire pattern, a glare patch, then the same phone-like capture used elsewhere). Nobody photographed a real screen. Half of the unchanged screen photos raised a false alarm, which matches the high false alarm rate on photo copies in section 7.
- The text-level cases edit the OCR words, not an image. They test the normalization rules, not the OCR engine.

## 9. OWASP ZAP scans (Phase 27)

Run on 2026-12-04 with the official Docker image `zaproxy/zap-stable` (ZAP 2.17.1, Apache-2.0, dev and test only) against the running stack at `https://127.0.0.1:8443` (from the container as `host.docker.internal:8443`; ZAP accepts the self-signed certificate). The stack was built from the frozen code plus the Phase 27 files. Reports are in `analysis/zap/`.

```
docker run --rm --add-host=host.docker.internal:host-gateway -v "<repo>\analysis\zap:/zap/wrk:rw" zaproxy/zap-stable zap-baseline.py -t https://host.docker.internal:8443 -r zap_baseline.html -J zap_baseline.json -w zap_baseline.md -I
# openapi.json made inside the api container: create_app().openapi(), with the server set to https://host.docker.internal:8443/api
docker run --rm --add-host=host.docker.internal:host-gateway -v "<repo>\analysis\zap:/zap/wrk:rw" zaproxy/zap-stable zap-api-scan.py -t /zap/wrk/openapi.json -f openapi -S -r zap_api_passive.html -J zap_api_passive.json -w zap_api_passive.md -I
```

| Scan | What it covers | High | Medium | Low | Informational | Rules passed |
|---|---|---|---|---|---|---|
| Baseline (passive) of the web app | The spider found 8 URLs of the single-page app. No sign-in. | 0 | 0 | 2 | 4 | 63 |
| API scan, safe mode (passive only), from the OpenAPI file | 76 paths, 80 endpoints, no sign-in; 96 percent of the answers were 4xx (every staff route refused the call) | 0 | 0 | 2 | 5 | 119 |

**Findings and what was done.** No High and no Medium finding, so nothing had to be fixed.

| Finding | Risk | Where | Decision |
|---|---|---|---|
| Cross-Origin-Embedder-Policy header missing | Low | web app, 3 URLs | Not fixed. This header is for pages that need cross-origin isolation. The app embeds nothing from another origin. |
| Cross-Origin-Resource-Policy header missing | Low | web app and 3 API URLs (health, public keys) | Not fixed. One line in `frontend/nginx.conf` would add `same-origin`. It was left for Phase 28 (a change to the web server needs a rebuild and a re-check of the app). The public key routes are meant to be read by anyone. |
| Unexpected Content-Type returned | Low | `GET /api/health` (a path from the scan that is not a route; 404) | Not fixed. A 404 page. |
| Suspicious comments in a script, cache-control and storable content, "modern web application", client error responses, authentication request identified | Informational | various | Not fixed. No action needed; the cache notes are for public, static files. |

**What this does not cover.** No sign-in was used, so the pages and routes behind the login were not crawled and no active (attack) scan was run. An authenticated active scan needs the sign-in code flow in ZAP and would send attack payloads at the demo data. It was not done. The routes behind the sign-in are covered by the access matrix tests, the Semgrep and Bandit runs in CI, and the attack demo (`docs/ATTACK_DEMO.md`).

**Static and dependency scans in CI (the freeze run, 2026-12-03 to 04).** Python tests 2039 passed and 21 skipped; ASVS checklist check, frontend build, Semgrep, pip-audit, npm audit (6 moderate, all in the TypeScript lint tool chain, dev only) and gitleaks passed; Bandit flagged only the new Phase 27 scripts (SQL text and a container path, both fixed with a reasoned note) and passed on a re-run of that step alone. The frontend tests had 5 timeouts of 5 s under load; see PROGRESS.md.
