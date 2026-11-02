# Verify v1: measured results (Phase 8)

Every number here comes from a real run on 2026-11-02. Rules and the threshold were built and
tuned on **val only**; test and test_unseen were not touched (they are run once, in Phase 27).
The result is an aid to investigation, not a legal ruling.

## 1. What was measured

**Sample** (`analysis/verify/make_sample.py`): the six val base documents of the Phase 7 sample
(2 FIRs, 2 charge sheets, 2 statements) with every version of each base: 167 versions (field 51,
narrative 38, format 48, annotation 8, page 6, untouched 6, visual 4, blur 3, redaction 3), each in
three captures (digital, scan_sim, photo_sim), 999 pages. Repeated versions (D112) are left out.
486 pages were already read for Phase 7; the other 513 were read now with the same engine
(PP-OCRv5 mobile, cleaned input, max side 2000), with no page failures.

**Method** (`analysis/verify/evaluate_verify.py`): the steps of the worker, run on the stored OCR
pages. The original is the untouched version's digital PDF (byte-identical to the base document),
read by OCR exactly as a stored original is. Identical by SHA-256; Not supported when the
redaction check found a box; otherwise `app/verify/rules.py`. Field maps use a measurement-only
key. Expected results are the dataset labels (`expected_verdict`).

**Small sample.** Six bases is enough to find systematic failures, not to give tight rates.
Treat these as first estimates; Phase 27 measures on the full test splits.

## 2. Results at min_conf 0.80 (the chosen threshold, D114)

| Capture | Copies | Tampered caught | False alarm on Equivalent | Inconclusive on Equivalent | Changed fields located |
|---|---|---|---|---|---|
| digital | 167 | 62 of 108 (0.574) | 1 of 48 (0.021) | 14 of 48 (0.292) | 0.911 of 79 |
| scan_sim | 167 | 69 of 108 (0.639) | 5 of 54 (0.093) | 20 of 54 (0.370) | 0.924 of 79 |
| photo_sim | 167 | 67 of 108 (0.620) | 7 of 54 (0.130) | 25 of 54 (0.463) | 0.934 of 76 |

Every Identical copy (6 of 6, digital), every blur-only copy (Inconclusive, 2 of 2 per capture)
and every redacted copy in the sample (3 of 3 per capture) got the right result. "Changed fields
located" is the share of labelled changed fields that appear in the change list of a correct
Tampered result. All 211 Tampered results on val name a field and a page and box (or the page
count) for every change.

**Tampered caught, by kind of change** (caught of labelled, at 0.80):

| Group | digital | scan_sim | photo_sim | Compared in v1? |
|---|---|---|---|---|
| field (critical field values) | 43 of 51 | 43 of 51 | 44 of 51 | yes |
| page (added, removed, reordered) | 3 of 6 | 3 of 6 | 4 of 6 | page count only; reorder is not |
| blur plus edit | 1 of 1 | 1 of 1 | 1 of 1 | yes |
| narrative | 15 of 38 | 21 of 38 | 16 of 38 | entities only; wording is Phase 12 |
| annotation | 0 of 8 | 1 of 8 | 2 of 8 | no (Phase 14) |
| visual (stamp, signature) | 0 of 4 | 0 of 4 | 0 of 4 | no (Phase 14) |

Most misses are kinds of change v1 does not compare yet. On scans and photos a few narrative and
annotation versions are "caught" through an OCR difference near the change rather than the change
itself; the localization column counts field changes only.

## 3. Threshold sweep (val)

Tampered caught, false alarm on Equivalent, Inconclusive on Equivalent:

| min_conf | digital | scan_sim | photo_sim |
|---|---|---|---|
| 0.50 | 0.639, 0.021, 0.292 | 0.732, 0.130, 0.333 | 0.704, 0.148, 0.444 |
| 0.60 | 0.593, 0.021, 0.292 | 0.685, 0.130, 0.333 | 0.667, 0.130, 0.463 |
| 0.70 | 0.574, 0.021, 0.292 | 0.639, 0.111, 0.352 | 0.639, 0.130, 0.463 |
| 0.75 | 0.574, 0.021, 0.292 | 0.639, 0.111, 0.352 | 0.630, 0.130, 0.463 |
| **0.80** | **0.574, 0.021, 0.292** | **0.639, 0.093, 0.370** | **0.620, 0.130, 0.463** |
| 0.85 | 0.574, 0.021, 0.292 | 0.639, 0.093, 0.370 | 0.602, 0.130, 0.463 |
| 0.90 | 0.574, 0.021, 0.292 | 0.611, 0.093, 0.370 | 0.602, 0.111, 0.481 |
| 0.95 | 0.556, 0.021, 0.292 | 0.593, 0.093, 0.370 | 0.556, 0.018, 0.574 |

0.80 is the lowest value at which false alarms on scans reach their lowest level. Higher values
lower photo false alarms only slowly while catching fewer changes and leaving more copies
Inconclusive; 0.95 cuts photo false alarms to 0.018 but leaves 57% of honest photo copies
Inconclusive. A false alarm on an honest copy costs the most trust, so the threshold may move up
when Phase 10 adds real photos.

## 4. How the rules got here (val, three rounds)

| Round | Change | False alarm on Equivalent at 0.80 (digital, scan, photo) |
|---|---|---|
| 1 | Rules as in LEGAL_HASH_SPEC.md section 9 with confidence and parse checks | 0.167, 0.296, 0.426 |
| 2 | An entity difference that changes entity types, or only adds or removes plain numbers, is not clear (OCR split a vehicle number or date into numbers) | 0.021, 0.093, 0.222 |
| 3 | A whole field or narrative found on one side only is not clear (label not read; a cropped photo) | 0.021, 0.093, 0.130 |

Tampered caught on digital stayed 0.574 through all three rounds. What still causes false alarms:
names and items misread with high confidence on photos (`accused_names` 4 times), and a few
narrative entities. Phase 13 (smarter extraction) and Phase 15 (final verdict logic) address them.

## 5. Redaction check (val, `analysis/verify/check_redaction.py`)

Run inside the worker image on every page of the sample and of all 10 val redacted versions.

| | digital | scan_sim | photo_sim |
|---|---|---|---|
| Redacted copies found | 10 of 10 | 10 of 10 | 8 of 10 |
| Copies wrongly called redacted | 0 of 164 | 0 of 164 | 0 of 164 |

The two missed photo copies are then compared like any other copy.

## 6. End to end on the running stack (`analysis/verify/stack_samples.py`)

Dataset copies sent through nginx, the API, Valkey and the worker (real OCR, real field key),
each re-run once. The first nine were chosen before running; the last three were added for a
second run because the first gave no Equivalent. The second run repeated the first nine results
exactly.

| Version (class) | Capture | Files | Labelled | Result | Re-run matches |
|---|---|---|---|---|---|
| CS-0028 (untouched) | digital | 1 | Identical | Identical | yes |
| CS-0028 (untouched) | scan_sim | 1 | Equivalent | Inconclusive (custody_dates, narrative) | yes |
| CS-0028 (untouched) | photo_sim | 2 | Equivalent | Inconclusive (narrative) | yes |
| FIR-0038 (T_DATE) | digital | 1 | Tampered | Tampered Major: date_of_report | yes |
| FIR-0038 (T_DATE) | photo_sim | 2 | Tampered | Tampered Major: date_of_report | yes |
| CS-0028 (P_PAGE_REMOVED) | scan_sim | 1 | Tampered | Tampered Major: pages | yes |
| CS-0048 (B_BLUR_ONLY) | digital | 1 | Inconclusive | Inconclusive (charge_sheet_number) | yes |
| FIR-0010 (R_REDACTED) | digital | 1 | Not supported | Not supported (box found) | yes |
| CS-0028 (F_DATETIME_FORMAT) | scan_sim | 1 | Equivalent | Inconclusive (custody_dates, vehicle_numbers, narrative) | yes |
| CS-0028 (F_NAME_CASE) | digital | 1 | Equivalent | Inconclusive (custody_dates) | yes |
| CS-0028 (F_SPACING) | digital | 1 | Equivalent | Inconclusive (narrative) | yes |
| CS-0028 (F_METADATA) | digital | 1 | Equivalent | Equivalent | yes |

From upload to result, a copy that needed reading took 6.2 to 14.3 seconds on this laptop
(second run); an Identical copy took 0.1 s. Latency per page is measured properly in Phase 27. Most Inconclusive
results here come from one charge sheet (CS-0028) whose stored original has a custody date read
as "19.1l.2025" (a letter l): no copy matches it there, so none can be Equivalent on that field.

## 7. Known limits of v1

- Narrative wording, stamps, seals, signatures, annotations and page order are not compared
  (Phases 12, 14, 15).
- About a third of honest scans and almost half of honest photos come out Inconclusive.
- A field whose label is not found on the copy is "could not verify", so a copy with a whole
  field erased is Inconclusive, not Tampered (D114).
- Redaction boxes are found only when solid and dark; a white-out is not a redaction box.
- Only synthetic scans and photos; real phone photos arrive in Phase 10.
