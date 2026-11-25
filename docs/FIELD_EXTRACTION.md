# Field extraction and fingerprints (Phase 7)

Status: done on clean input; numbers through OCR are reported, not gated (D108).

## 1. What was built

| Part | File | What it does |
|---|---|---|
| Normalization | `app/legalhash/normalize.py` | The rules of `docs/CRITICAL_FIELDS.md` section 3. A value that does not parse becomes `raw:<text>`, so it never equals the real value |
| Extraction | `app/legalhash/fields.py` | Finds the 31 critical fields of our three templates by their printed labels, and the narrative entities (dates, times, amounts, vehicle numbers, sections, numbers, and names that match a person field) |
| Fingerprints | `app/legalhash/fingerprint.py` | `HMAC-SHA-256(k_field, name ":" value)` per field item and per entity (D105); comparison on fingerprints alone, with the list rules of `CRITICAL_FIELDS.md` section 4 |
| Storage | migration 0004, `app/legalhash/ocr_task.py` | After every OCR job the worker stores the full field map (`field_maps`) and its content-free fingerprint part (`fingerprints`, kind `F`) (D106) |
| API | `GET /ocr-jobs/{id}/fields` | The field map, for case members |

The key is given to the worker only. Since Phase 18 it lives in OpenBao (named secret `field_hmac`), not in `.env` (docs/KEY_MANAGEMENT.md).

## 2. How it was measured

| Item | Value |
|---|---|
| Data | FIR-Tamper v3 (`dataset_v3/`), labels SHA-256 `d0bedf37...61b6` (`analysis/ocr/sample.json`) |
| Clean input | The digital PDF's text layer (`analysis/fields/textlayer.py`): what a perfect reader would see. Used for the two 100% exit gates |
| OCR input | PP-OCRv5 mobile with cleanup (the Phase 6 setup, D103). Single pages from the Phase 6 sample, and whole documents from a fixed sample (`make_pairs.py`, seed 20261026: per split 6 base documents with every format version and every single-character edit, all pages, in all three captures) |
| Extraction accuracy | An extracted value equals the label's canonical value, in the form that is fingerprinted |
| Equivalence trap | A format-only version (classes `F_*`) compared with its untouched base: must give no change |
| Single-character edit | A labelled field or entity change whose old and new values differ by one character: must be caught on its own field |
| Injected traps | On each base: a zero-width character inside a value word (must give no change and a warning), and one Cyrillic look-alike letter or digit (must be flagged) |
| Protocol | Rules built on train, tuned on val. test and test_unseen were run once, after the rules were fixed at commit 5b9188d. Blurred versions are image-only PDFs, so they are measured through OCR only |

Scans and photos are simulated by the dataset generator, so numbers on them are probably better
than on real captures (same caveat as `docs/OCR_BENCHMARK.md`).

## 3. Results on clean input (exit gates)

| Split | Bases | Versions | Field values | Extraction | Traps failed | Single-character edits caught | Zero-width traps | Homoglyphs flagged |
|---|---|---|---|---|---|---|---|---|
| train | 140 | 3,905 | 98,978 | 1.0 | 0 of 1,140 | 714 of 714 | 140 of 140 | 110 of 110 |
| val | 30 | 835 | 21,272 | 1.0 | 0 of 240 | 152 of 152 | 29 of 29 | 25 of 25 |
| **test** | 30 | 837 | 21,348 | **1.0** | **0 of 240** | **154 of 154** | 29 of 29 | 23 of 23 |
| **test_unseen** | 30 | 830 | 21,479 | **1.0** | **0 of 240** | **155 of 155** | 30 of 30 | 27 of 27 |

Change detection per class on clean input (versions with the expected change on the expected key,
or for classes that F must ignore, versions with no F change):

| Class group | train | val | test | test_unseen |
|---|---|---|---|---|
| Field edits (T_*, E_*, C_*, 22 classes) | all caught | all caught | all caught | all caught |
| Narrative entity edits (N_ENTITY_*, N_SENTENCE_*_ENTITY) | all caught | all caught | all caught | all caught |
| Format only (F_*, 9 classes) | no change in all | no change in all | no change in all | no change in all |
| Wording only (N_REWORD, N_WORD_SWAP, N_PUNCT, N_MODAL, N_NEGATION, N_SENTENCE_ADD/REMOVE) | no F change in all | no F change in all | no F change in all | no F change in all |
| Stamps, signatures, margin notes (V_*, A_COURT_STAMP, A_MARGIN_NOTE) | no F change in all | no F change in all | no F change in all | no F change in all |
| Note over a field (A_NOTE_OVER_FIELD) | 43 of 70 changed | 12 of 15 | 11 of 15 | 10 of 15 |

Wording-only and negation edits are N's job (Phase 12); stamps, signatures and notes are V's job
(Phase 14, D46). A note over a field changes a field only when its word lands on the field's row.
Full per-class numbers: `analysis/fields/results/text_<split>.json`.

## 4. Results through OCR (reported, not gated)

Extraction accuracy on single OCR pages (Phase 6 samples):

| Pages | Digital | Scan (sim) | Photo (sim) | Same pages on clean text |
|---|---|---|---|---|
| train/val (120 pages, 1,561 values) | 0.998 | 0.994 | 0.962 | 1.0 |
| **test_unseen** (60 pages, 707 values) | **0.992** | **1.0** | **0.922** | 1.0 |

Whole documents (base and versions read separately by OCR, then compared):

| Split | Capture | Single-character edits caught | Traps with no change | Extraction |
|---|---|---|---|---|
| val | digital | 30 of 30 | 33 of 48 | 0.996 |
| val | scan (sim) | 30 of 30 | 17 of 48 | 0.993 |
| val | photo (sim) | 30 of 30 | 16 of 48 | 0.947 |

| **test** | digital | **33 of 33** | **32 of 48** | 0.996 |
| **test** | scan (sim) | **33 of 33** | **25 of 48** | 0.991 |
| **test** | photo (sim) | **33 of 33** | **8 of 48** | 0.959 |
| **test_unseen** | digital | **26 of 26** | **39 of 48** | 0.994 |
| **test_unseen** | scan (sim) | **26 of 26** | **27 of 48** | 0.976 |
| **test_unseen** | photo (sim) | **26 of 26** | **14 of 48** | 0.931 |

Counts of single-character edits are labelled changes (a version can carry more than one). test
and test_unseen were each read once (498 and 456 pages, no page failures).

What the false changes on traps are: OCR misreads that turn into a different value, in the base or
in the version, for example "19.1l.2025" (a letter l), "18:08.2024", a vehicle number misread so
its digits fall apart, an amount split into two OCR words ("Rs. 14,00" and "00"), or an item row
whose number was not read so two items join. One misread in a base document makes every trap of
that base fail. Many have high word confidence (above 0.999), so a confidence threshold alone will
not remove them. This is the main input for Phase 8: a field read differently with low agreement
should lead to Inconclusive, not Tampered, and the scale of the problem is measured here.

## 5. Decisions taken in this phase

D105 (entity fingerprints without position, name index), D106 (storage and key), D107 (extraction
and normalization rules, each fixing a measured failure), D108 (measurement protocol).

## 6. Known limits

- The rules cover our three templates only (BUILD_PLAN fallback). Other layouts need the field
  tagger of Phase 13. test_unseen uses new narratives but the same page layout.
- Through OCR, format-only copies often show false changes (section 4). Phase 8 must handle this.
- Names in the narrative are found only when they match a person field of the same document.
- A note written over a field is attributed to the row it lands on, which may be the row above.
- OCR word boxes can split a value with no visible gap, so joined words cannot be told apart.
- Look-alike digits such as "l" for "1" are not corrected; they count as a change.
- Field values are stored as read until Phase 18 encrypts them (threat T15).
