# 5. The Legal Hash: Core Method

## 5.1 Tampering definition

The method starts from a definition of what counts as tampering in a legal document (`docs/TAMPERING_DEFINITION.md`, with 51 worked examples). The verdicts are listed in Table 3.1.

Severity decides how serious a change is:

Table: Severity rules

| Major | Minor |
|---|---|
| A critical field changed (any of the 31 in section 5.5) | Wording or punctuation in the narrative changed |
| A date, time, name, number, amount or law section inside the narrative changed | The order of names in a list changed |
| A negation flip ("did" became "did not") | A non-critical field changed (for example the complainant address) |
| A page added, removed or reordered | An annotation outside the critical fields |
| A stamp or signature removed, added or swapped | |
| An annotation over a critical field | |

Three rules complete the definition:
1. **A reworded statement with the same meaning is Tampered**, not Equivalent. Exact words matter in law.
2. **A clear edit always wins over an unreadable field.** If one change is read clearly, the verdict is Tampered, even when other fields are unreadable. They are listed as "could not verify".
3. **A verdict is advice for an officer.** It is never a legal ruling.

## 5.2 Overview of the Legal Hash

The Legal Hash combines four fingerprints. Each is built for a different kind of content.

Table: The four parts of the Legal Hash

| Part | Looks at | Method | Catches |
|---|---|---|---|
| **S** | The exact bytes | SHA-256 [2] | Exact copies (the Identical verdict) |
| **F** (fact check) | 31 critical fields, and the dates, times, names, numbers, vehicle numbers and law sections inside the narrative | Normalize each value, then HMAC-SHA-256 with a secret key [3] | Any change to a key fact, even one digit |
| **N** (story check) | The free-text narrative | A trained MuRIL model gives a 256-bit code per 3-sentence window; a negation rule and a word-swap rule sit beside it | Wording edits, added or removed sentences, negation flips, word swaps |
| **V** (stamp check) | Stamp and signature regions | Region detection, alignment, perceptual hash and ink measures | Stamps or signatures removed, added or swapped |

**Why a hybrid and not one AI model.** A learned model is smooth by design: to an embedding model, "12/03/2026" and "13/03/2026" are almost the same text. In a legal document that one digit may be the most important change on the page. So:
- exact facts are compared by exact rules (F);
- the learned model is used only for the flowing narrative (N), where tolerance to OCR noise is needed;
- images of stamps and signatures are compared with image methods (V).

Each part covers a blind spot of the others. The ablation in section 10.6 measures what each adds.

## 5.3 The pipeline

![Figure: The Legal Hash pipeline: from a copy to a verdict](img/pipeline.svg)

The same pipeline runs once on the original at upload. Its fingerprints are stored, encrypted. A later check then processes only the copy and compares.

```
Copy (PDF, scan or phone photo)
  1. SHA-256 of the exact bytes        equal to the original?  ->  Identical, stop
  2. Clean the image                   deskew, perspective correction, denoise, split pages
  3. OCR                               words + boxes + a confidence for each word
  4. Redaction check                   blacked-out regions?    ->  Not supported, stop
  5. Find critical fields              label rules first, then the field tagger fills gaps
  6. Normalize values                  one canonical form per value (section 5.6)
  7. F: field fingerprints             HMAC-SHA-256(k_field, name : normalized value)
  8. N: narrative hash                 256-bit code per 3-sentence window + 2 rule checks
  9. V: visual hash                    perceptual hash and ink measures per stamp or signature
 10. Compare with the stored original  change list  ->  verdict and severity
```

## 5.4 OCR

OCR uses **PP-OCRv5 mobile** [22]: the PaddleOCR models, run through RapidOCR and ONNX Runtime.

**How it was chosen.** It was compared with Tesseract 5 [23] on our dataset (`docs/OCR_BENCHMARK.md`). It scored 0.966 against 0.942 on the selection measure.

**What it returns:** every word with its box on the page and a confidence score.

**How confidence is used.** A value read below the confidence threshold (0.7, set in the signed registry) is never reported as changed. It is reported as "could not verify".

Before OCR, the page image is cleaned:
- straightened (deskew and perspective correction);
- denoised;
- split into pages.

A page that cannot be straightened is marked as low quality.

## 5.5 Critical fields and narrative entities

The 31 critical fields are defined in `docs/CRITICAL_FIELDS.md`.

Table: The critical fields by group

| Group | Fields |
|---|---|
| Identity of the case | FIR number with year; police station; district; charge sheet number and date; court name |
| When and where | Date and time of report; date and time of incident; place of incident; date of statement; date of seizure |
| People | Complainant; father's or husband's name of the complainant; accused names with father's name and age; victim names; witness names |
| Law | Law sections cited (BNS, BNSS, BSA, IPC, CrPC and others) |
| Property | Property or amount values; property items; exhibit IDs; vehicle numbers |
| Contact | Phone numbers |
| Officer | Officer name, rank and ID |
| Evidence trail | Chain of custody entries (holder and date) |
| Not critical | Complainant address (fingerprinted, but a change is Minor) |

**Narrative entities.** Dates, times, names, amounts, vehicle numbers and law sections *inside* the narrative are fingerprinted exactly, like fields. An entity changed, added or removed is Major. The rest of the narrative is compared by N.

**How fields are found.** Label rules find each field first, using the printed labels ("FIR No.", "Date of report", "u/s"). A trained field tagger (section 5.9) then fills fields the rules missed.

## 5.6 Normalization

One value can be written in many ways. Normalization turns each way into one canonical form, so a format change never looks like a content change.

Table: Normalization examples

| Type | Written as | Becomes |
|---|---|---|
| Date | "12/03/2026", "12-03-2026", "12 March 2026", "12th Mar 2026" | `2026-03-12` |
| Time | "2:30 PM", "14.30 hrs" | `14:30` |
| Amount | "Rs 5,00,000/-", "500000", "5 lakh" | `500000` |
| Law section | "u/s 303(2) BNS", "Section 303 (2) of BNS" | `BNS:303(2)` |
| FIR number | "FIR No. 0142/2026" | `142/2026` |
| Phone | "+91 10879 32910" | `1087932910` |
| Vehicle | "ZZ-01-AB-1234", "ZZ 01 AB 1234" | `ZZ01AB1234` |
| Name | "Shri R. Kumar", "R KUMAR" | the same name (titles and case removed for matching; the raw text is kept) |
| Rank | "Sub-Inspector", "SI" | `SUB_INSPECTOR` |

**Rules for lists:**
- Law sections are compared as a set: order is format, and a section added or removed is Major.
- Names are compared as a multiset: an order change is Minor.

**Spacing.** Spacing between words is format. Inside a number, date or ID, only the standard separators of that type are format.

**Attack tricks are flagged, never silently fixed:**
- Unicode text is normalized (NFC) first.
- Zero-width characters are removed, with a warning flag.
- Mixed-script look-alike letters (homoglyphs, such as a Cyrillic letter inside a Latin word) are flagged.

On 1,860 format-only changes ("equivalence traps"), the rules produced no false changes.

## 5.7 F: field fingerprints

Each field and each narrative entity is fingerprinted as:

```
F = HMAC-SHA-256( k_field , field_name || ":" || normalized_value )
```

**Why HMAC and not a plain hash.** Dates and numbers are short, so they are easy to guess. With a plain hash, anyone holding the fingerprint could try every date and find the value. The secret key `k_field` stops this.

**Where the key lives.** It is held in OpenBao, never in code.

**What else is stored.** The record keeps the page and box of each value, so a change can be shown in place. The record itself is encrypted in the database.

**Measured.** A one-character change to a critical field on clean input was caught 1,175 of 1,175 times. Field extraction on clean text was exact (1.0). Through OCR it was 0.992 to 1.0 on digital and scan pages, and 0.922 on photo pages (test_unseen split).

## 5.8 N: the narrative hash

N turns each window of three narrative sentences into a 256-bit code (`docs/MODEL_CARD.md`).

**The idea.** Two windows with the same wording get codes that differ in few bits, even when one was read by OCR from a photo. A real wording change moves the code further away.

**Placeholders.** Entities are replaced by placeholders such as `<DATE>` before the model sees the text, because F already compares them exactly.

Table: Narrative hash model

| Item | Value |
|---|---|
| Encoder | MuRIL base, cased [21] (Apache-2.0), files pinned by SHA-256 |
| Head | Mean pooling; fixed centring and scaling; linear 768 to 256; tanh while training, sign at use |
| Trained layers | Top 6 of 12 encoder layers and the head; embeddings and bottom 6 layers frozen |
| Loss | Triplet loss on code distance, margin 0.15, plus a quantization loss (weight 0.1) that pushes outputs towards plus or minus 1 |
| Optimizer | AdamW; encoder learning rate 2e-5, head 1e-3; 100 warm-up steps then linear decay |
| Training | 1,200 steps of 16 triplets; the checkpoint with the best validation AUC kept (step 800) |
| Hardware and time | Laptop CPU (Intel Core i5-12450H, no GPU), 8,628 s (about 2.4 hours) |
| Shipped as | ONNX, 32-bit floats, about 905 MB; same bits as the PyTorch model on all 380 distinct validation windows |
| Threshold | A window pair is changed when more than 13 of 256 bits differ (0.0508), chosen on validation |

**Training data** (train split only, so validation and test stay clean):

Table: Triplet training data

| Role in the triplet | Source | Size |
|---|---|---|
| Anchor | Clean narrative windows of 140 untouched training documents | 1,503 windows |
| Positive (pull close) | The same windows read by OCR from digital, simulated scan, simulated photo and augmented copies | 13,020 windows |
| Negative (push away) | Windows with real wording edits: negation, modal, sentence added or removed, word swap, reword | 1,283 clean and 2,524 OCR windows |

Comma changes were never used as negatives, because OCR drops commas all the time.

**Two rule checks beside the model.** These catch edits even if the model misses them:
- **Negation check:** counts negation cues ("not", "never", "no" and similar) in each aligned sentence pair. A different count is a Major change.
- **Word-swap check:** a real English word (from MuRIL's vocabulary, 3 letters or more, not a function word) replaced by another real word with no close match is a change.

The word-swap rule was added because the model alone caught 0 of 6 word swaps on validation. OCR misreads also change single words, so the model learned to tolerate them. But misreads almost always produce non-words, so a swap between two real words is almost always a real edit.

**Validation result:** with both checks, 74 of 80 narrative edits were caught (0.925), with 2 false alarms in 159 honest copies (0.013). Plain MuRIL cosine similarity caught 59 of 80 (0.738).

## 5.9 The field tagger

The field tagger is a second MuRIL model (`docs/MODEL_CARD.md`, section 2):
- **What it does:** it tags each OCR word as the beginning (B), inside (I) or outside (O) of one of 32 field values, a 65-tag scheme.
- **How it was trained:** on 2,099 training pages (372,182 words), on the CPU, in 5,999 s.

**Rules always come first.** The tagger only fills a field the rules did not find. If it disagrees with a rule value, the rule value is kept, but flagged with its confidence capped at 0.5. The field then goes to "could not verify" instead of being guessed.

**The gain is small.** Field accuracy went from 0.9753 to 0.9777 overall, and from 0.9393 to 0.9464 on photos.

## 5.10 V: stamps and signatures

1. Find the coloured ink regions (stamps and signatures) on the original.
2. Align the copy to the original with ORB features and RANSAC.
3. For each region, compare:
   - how much ink is left;
   - a 64-bit perceptual hash;
   - how much the shapes overlap;
   - for round stamps, the ring pattern.
4. New ink outside the known regions is reported as an added stamp or mark.

**Validation:**
- stamp removed 24 of 24;
- court stamp added 24 of 24;
- signature swapped 21 of 21;
- stamp swapped only 7 of 21.

**Pen marks are not caught** (0 of 90): honest copies show as much stray ink as a thin pen note.

## 5.11 Verdict logic

```
if SHA-256(copy) == SHA-256(original):        Identical
if the copy is redacted:                       Not supported
changes    = clear field and entity changes + narrative changes + negation flips
             + stamp or signature changes + page count changes
unreadable = critical items read below the confidence threshold
if changes:            Tampered (Major if any change is Major, else Minor) + "could not verify" list
elif unreadable:       Inconclusive + "could not verify" list
else:                  Equivalent
```

Every change carries its field or region, the original value, the copy's value, the page and the box on both pages. The interface draws red boxes for clear changes and amber dashed boxes for items that could not be verified.

## 5.12 Repeatability and model integrity

**Repeatability.** Every verdict stores:
- the SHA-256 of the original and of the copy;
- the rule version;
- the model and OCR versions;
- the thresholds;
- the code version.

The copy itself is stored write-once, so a check can be re-run on the same bytes. The "Run again" button does this and reports "Same result as the first run" or the difference.

**Model integrity.** The models and thresholds are listed in a **signed registry** (`app/legalhash/model_registry.json` and its signature). The registry records:
- the SHA-256 of every model file;
- the thresholds: confidence 0.7, narrative threshold 0.0508, the photo mode of the visual check, and the tagger on or off.

Before loading, the worker checks the signature and every file hash. A swapped model file or an edited threshold is refused. This was shown in attack demo D (section 10.10).

## 5.13 A worked example

- **Stored original:** FIR-0038 from the dataset, with the date of report **08-10-2025**.
- **The copy:** a printout of a version where the date was changed to **09-10-2025**, photographed on a phone (two page photos, simulated).
- **What happens:**
  1. The SHA-256 differs, so the check continues.
  2. The photos are straightened and read by OCR.
  3. No redaction is found.
  4. The "date of report" field is found and normalized to `2025-10-09`.
  5. Its HMAC differs from the stored one.
- **Verdict:** **Tampered (Major)**.
- **Change list:** "Date of report: Value differs. Original: 08-10-2025, Copy: 09-10-2025", with a red box at the same place on both pages.
- **Re-run:** running the check again gives "Same result as the first run".
