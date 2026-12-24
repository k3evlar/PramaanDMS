# 9. Dataset: FIR-Tamper v3

## 9.1 Why a synthetic dataset

Real FIRs, witness statements and charge sheets hold personal data and are not available for research. No public dataset pairs Indian legal documents with labelled honest and tampered copies. So the project built its own dataset, **FIR-Tamper**, with a generator (`ml/data/generator/`). All names, places, phone numbers and case details are invented. An automated check confirms that the dataset contains no real personal data.

## 9.2 What it contains

Table: FIR-Tamper v3 at a glance

| Item | Value |
|---|---|
| Original (base) documents | 230: 92 FIRs, 69 witness statements, 69 charge sheets |
| Narratives | 230 distinct, 154 words on average, from 12 incident scenarios |
| Versions | 6,560: honest copies, changed copies and special cases of each original |
| Samples | 19,680: each version as a digital PDF, a simulated scan and a simulated phone photo |
| Change classes | E0 to E19 (table below) |
| Language | English only |
| Reproducible | The same seed (20261018) rebuilds byte-identical files. Every split has a recorded SHA-256 |

Table: Splits

| Split | Base documents | Samples | Use |
|---|---|---|---|
| train | 140 | 11,994 | Training the two models only |
| val | 30 | 2,565 | Choosing every threshold and setting |
| test | 30 | 2,571 | One final run at frozen settings (Phase 27) |
| test_unseen | 30 | 2,550 | Written only from a second template family (B) that train never sees |
| **all** | **230** | **19,680** | |

No base document appears in more than one split. The test_unseen split uses three scenarios and sentence templates that never appear in train, to measure how well the models handle wording they have not seen. It was used once for the OCR choice (Phase 6) and for field extraction (Phase 7). The final Legal Hash run on test_unseen was **not** done (decision D220, lack of time).

## 9.3 Change classes

Table: Change classes E0 to E19

| Class | Meaning | Expected verdict |
|---|---|---|
| E0 | Format only: font, reflow, spacing, date and number formats, section format, name case, metadata, honorifics; or an exact copy | Equivalent or Identical |
| E1 | Name changed or added | Tampered, Major |
| E2 | Date changed | Tampered, Major |
| E3 | Time changed | Tampered, Major |
| E4 | Amount, age, ID or vehicle number changed | Tampered, Major |
| E5 | Law section changed or added | Tampered, Major |
| E6 | Negation flip ("did" to "did not") | Tampered, Major |
| E7 | Roles swapped (accused and complainant) | Tampered, Major |
| E8 | Place changed | Tampered, Major |
| E9 | Exhibit ID or description edited | Tampered, Major |
| E10 | Clause inserted | Tampered (Major when it adds a date, name, number or section) |
| E11 | Clause deleted | Tampered (Major when it removes a date, name, number or section) |
| E12 | Modal or quantifier shift ("may" to "must") | Tampered, Minor |
| E13 | Custody chain edited | Tampered, Major |
| E14 | Backdating (date moved before the new laws while citing them) | Tampered, Major |
| E15 | Stamp or signature removed, swapped or added | Tampered, Major |
| E16 | Wording change: word swap, rewording, punctuation, name order, address, rank | Tampered, Minor |
| E17 | Page added, removed or reordered | Tampered, Major |
| E18 | Pen annotation: margin note, or note over a field | Tampered: Minor, or Major over a critical field |
| E19 | Blurred, blurred with an edit, or redacted | Inconclusive, Tampered or Not supported |

**Equivalence traps.** The E0 versions are the hardest test of the "ignore format" goal. They change how a page looks without changing what it says. A good method must call them Equivalent.

**Label checks.** Every label is checked by a validator that encodes the tampering rules of section 5.1. A separate audit runs 18 checks, for example that no class code is printed on the page or hidden in metadata, and that no document leaks between splits. All 18 pass. A human re-check of 10% of the labels is still open.

## 9.4 Simulated captures

The scan and photo samples are made by software, not by a scanner or a camera:
- **Simulated scan:** a flat, often grey image with scan noise.
- **Simulated phone photo:** perspective, uneven lighting, shadow, blur, noise and JPEG compression.

For training, an augmentation tool (`ml/data/augment`) makes further captures of train pages. Each recipe is recorded with its seeds, so every image can be rebuilt byte for byte.

**The real capture set was cut.** The plan included 400 real captures of printed val and test pages, taken by team members with phones and scanners. None were taken (decision D218). Every scan and photo result in this report therefore comes from **simulated** captures. This is the most important limit of the evaluation.

## 9.5 Data used for training

The models trained only on the train split and its augmentation. Val was used for tuning. Test was not touched until the final run.

Table: Training data of the two models

| Model | Training data |
|---|---|
| Narrative hash | 1,503 clean narrative windows, 13,020 noisy OCR reads of them, 3,807 windows with real edits |
| Field tagger | 2,099 pages, 372,182 OCR words |

Details of both models are in section 5.8, section 5.9 and `docs/MODEL_CARD.md`.
