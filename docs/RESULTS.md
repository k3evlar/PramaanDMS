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
Dataset `dataset_v3`, dataset hash `62e59a668b8333ded9e8583d20ae8ce36e7c792b8c8787694a2efcc850f45016`, val split hash `76e669ab54bbb203e8ed99cc393c567aca8a1d48bbbe73ca48cb7e56cf35b863`. Results file `analysis/baselines/results/baselines_val_sample.json` (made 2026-11-10T17:42:15+00:00).
<!-- baselines:sample_meta:end -->

**Comparison.** Each copy is compared with its stored original: the untouched version's digital
PDF, which is byte-identical to the base document. For the two OCR baselines, both sides are the
stored OCR (PP-OCRv5 mobile, cleaned input, max side 2000; the Phase 6 engine) of those files.

**Baselines** (`ml/eval/baselines/methods.py`):

| Baseline | Reads | Fingerprint | Distance (larger = more different) |
|---|---|---|---|
| sha256 | file bytes | SHA-256 of each file | 0 if every file is equal, else 1 |
| ssdeep | file bytes | ssdeep (ppdeep 20260221) of the files joined in page order | 100 minus the match score |
| tlsh | file bytes | TLSH (py-tlsh 5.0.0, eval container) of the same bytes | TLSH diff score |
| phash | page images | pHash (ImageHash 4.3.2, 64 bits) of each whole page, PDFs rendered at 100 dpi | largest Hamming distance over pages; 64 if the page count differs |
| ocr_diff | stored OCR | the OCR words, NFKC and case-folded | 1 minus the difflib word-sequence ratio |
| embed_cosine | stored OCR | MuRIL base (`google/muril-base-cased`, pinned revision, no training), last layer mean-pooled over every real token, windows of 510 tokens | 1 minus cosine similarity |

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
| tlsh | all | not run yet | | | | | |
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
| tlsh | all | not run yet | | | | | |
| phash | all | 34 | 0.077 (25 of 324) | 0.087 (23 of 264) | 0.033 (2 of 60) | 0.038 (6 of 156) | 0.000 (0 of 492) |
| ocr_diff | all | 0.129 | 0.096 (31 of 324) | 0.099 (26 of 264) | 0.083 (5 of 60) | 0.045 (7 of 156) | 0.000 (0 of 492) |
| embed_cosine | all | 0.000202 | 0.025 (8 of 324) | 0.030 (8 of 264) | 0.000 (0 of 60) | 0.019 (3 of 156) | 0.000 (0 of 492) |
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
| tlsh | all | not run yet | | | | | |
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
<!-- baselines:sample_per_capture:end -->

### 1.4 Separation without a threshold: AUC (val sample)

The chance that a random Tampered copy is further from its original than a random Equivalent
copy (ties count half). 0.5 is no better than a coin; below 0.5 means Tampered copies are
usually **closer** to the original than honest ones.

<!-- baselines:sample_auc:start -->
| Baseline | all | digital | scan_sim | photo_sim |
|---|---|---|---|---|
| ssdeep | 0.401 | 0.246 | 0.500 | 0.500 |
| phash | 0.477 | 0.387 | 0.458 | 0.591 |
| ocr_diff | 0.525 | 0.503 | 0.637 | 0.521 |
| embed_cosine | 0.412 | 0.352 | 0.465 | 0.431 |
<!-- baselines:sample_auc:end -->

### 1.5 Tampered caught by kind of change (val sample, balanced, all captures)

<!-- baselines:sample_groups:start -->
| Kind of change | sha256 | ssdeep | phash | ocr_diff | embed_cosine |
|---|---|---|---|---|---|
| annotation | 24 of 24 | 0 of 24 | 4 of 24 | 17 of 24 | 24 of 24 |
| blur | 3 of 3 | 0 of 3 | 0 of 3 | 0 of 3 | 3 of 3 |
| field | 153 of 153 | 0 of 153 | 26 of 153 | 80 of 153 | 153 of 153 |
| narrative | 114 of 114 | 0 of 114 | 26 of 114 | 62 of 114 | 114 of 114 |
| page | 18 of 18 | 0 of 18 | 12 of 18 | 18 of 18 | 18 of 18 |
| visual | 12 of 12 | 0 of 12 | 1 of 12 | 4 of 12 | 11 of 12 |
<!-- baselines:sample_groups:end -->

### 1.6 Byte and image baselines on all of val

All 30 val bases, 839 versions, 2,517 copies (`analysis/baselines/results/baselines_val.json`),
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
| tlsh | all | not run yet | | | | | |
| phash | all | 30 | 0.190 (313 of 1647) | 0.198 (269 of 1362) | 0.154 (44 of 285) | 0.147 (115 of 780) | 0.000 (0 of 2487) |
| phash | digital | 30 | 0.036 (20 of 549) | 0.044 (20 of 454) | 0.000 (0 of 95) | 0.000 (0 of 240) | 0.000 (0 of 829) |
| phash | scan_sim | 30 | 0.036 (20 of 549) | 0.044 (20 of 454) | 0.000 (0 of 95) | 0.000 (0 of 270) | 0.000 (0 of 829) |
| phash | photo_sim | 30 | 0.497 (273 of 549) | 0.504 (229 of 454) | 0.463 (44 of 95) | 0.426 (115 of 270) | 0.000 (0 of 829) |
<!-- baselines:val_balanced:end -->

AUC on all of val:

<!-- baselines:val_auc:start -->
| Baseline | all | digital | scan_sim | photo_sim |
|---|---|---|---|---|
| ssdeep | 0.425 | 0.281 | 0.500 | 0.500 |
| phash | 0.461 | 0.354 | 0.440 | 0.545 |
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
| ssdeep | 1 | 186.2 | 502.1 | - |
| phash | 1 | 59.2 | 107.5 | - |
| ocr_diff | 1 | 0.5 | 1.2 | 6.48 |
| embed_cosine | 1 | 512.5 | 1010.3 | 6.66 |
<!-- baselines:sample_latency:end -->

How each score file was made:

<!-- baselines:sample_runs:start -->
| Baseline | Python | Platform | Libraries | git commit | Wall time (s) |
|---|---|---|---|---|---|
| sha256 | 3.14.7 | Windows-11-10.0.26200-SP0 | standard library | 9e2dfa0c24 | 6.3 |
| ssdeep | 3.14.7 | Windows-11-10.0.26200-SP0 | ppdeep 20260221 | 9e2dfa0c24 | 199.3 |
| phash | 3.14.7 | Windows-11-10.0.26200-SP0 | imagehash 4.3.2, pypdfium2 5.14.0, pillow 13.0.0 | 9e2dfa0c24 | 61.0 |
| ocr_diff | 3.14.7 | Windows-11-10.0.26200-SP0 | standard library | 9e2dfa0c24 | 0.6 |
| embed_cosine | 3.14.7 | Windows-11-10.0.26200-SP0 | torch 2.15.0, transformers 5.22.2 | 9e2dfa0c24 | 484.5 |
<!-- baselines:sample_runs:end -->

### 1.8 How to run

```
# Host, .venv-eval (ml/requirements-eval.txt); fetch MuRIL once
.venv-eval/Scripts/python -m ml.eval.baselines.embed --fetch
.venv-eval/Scripts/python -m ml.eval.baselines.run score --set val_sample --baselines sha256,ssdeep,phash,ocr_diff,embed_cosine --workers 1
.venv-eval/Scripts/python -m ml.eval.baselines.run score --set val --baselines sha256,ssdeep,phash --workers 8

# Eval container (TLSH, and the reference ssdeep check)
docker compose -f docker/compose.eval.yml build
docker compose -f docker/compose.eval.yml run --rm eval score --set val_sample --baselines tlsh,ssdeep_c --workers 1
docker compose -f docker/compose.eval.yml run --rm eval score --set val --baselines tlsh --workers 8

# Thresholds, metrics and these tables
.venv-eval/Scripts/python -m ml.eval.baselines.run evaluate --tune val_sample --eval val_sample
.venv-eval/Scripts/python -m ml.eval.baselines.run evaluate --tune val --eval val --baselines sha256,ssdeep,tlsh,phash
.venv-eval/Scripts/python -m ml.eval.baselines.report
```

Phase 27 (the one test run, after `analysis/verify/make_sample.py --split test` and OCR of those
pages): the same `score` commands with `--set test_sample --phase27`, then
`evaluate --tune val_sample --eval test_sample --phase27`. Thresholds stay the val ones.

### 1.9 What the baselines show

PENDING: written after the TLSH run.

### 1.10 Limits

- Six val bases are enough to show how each method behaves, not to give tight rates. The
  intervals in the results JSON (95% Wilson) are wide for the small groups.
- Thresholds are tuned and reported on the same copies, which favours the baselines.
- Scans and photos are simulated (`scan_sim`, `photo_sim`), not real. The real capture set
  (Phase 10, 0 of 400 captures so far) will add rows per light, angle and condition; the metrics
  already group by any condition word.
- The original is a digital PDF. For a scan or photo, the byte baselines compare a JPEG or a
  raster PDF with that PDF, so they cannot match by design. That is the situation the system
  faces, so it is measured as it is.
