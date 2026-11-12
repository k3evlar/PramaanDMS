# Model cards

Two trained models: the narrative hash (Phase 12) and the field tagger (Phase 13).

# 1. Narrative hash (Phase 12)

## What it does

The narrative hash (N in `LEGAL_HASH_SPEC.md` section 7) turns a window of three narrative
sentences into a 256-bit code. Two windows with the same wording give codes that differ in few
bits, even when one was read by OCR from a scan or a phone photo. A real wording change (a
modal or quantifier changed, a sentence added or removed, a reworded clause) should move the
code further. Entities (dates, times, amounts, numbers, vehicle and section numbers, names of
persons in the fields) are replaced by placeholders before the text reaches the model, because
F already compares them exactly.

Two deterministic checks sit beside the model and do not depend on it:
- **negation check**: a different count of negation cues in an aligned sentence pair (D42);
- **word-swap check**: a real English word replaced by another real word in an aligned
  sentence pair (D127). The model tolerates single-word changes, because OCR misreads change
  single words too; misreads almost always give non-words, so this check catches the swaps the
  model lets through.

It is an aid to verification. A changed window is reported for an officer to look at; it is
not a finding about the document.

## Model

| Item | Value |
|---|---|
| Encoder | `google/muril-base-cased` (Apache-2.0), revision `afd9f36c7923`, files pinned by SHA-256 |
| Head | mean pooling over tokens, centring and scaling fixed on 512 training texts before training, linear 768 to 256, tanh in training, sign at use |
| Trained | top 6 of 12 encoder layers and the head; embeddings and bottom 6 layers frozen |
| Loss | triplet loss on the code distance (1 - cosine) / 2, margin 0.15, plus quantization loss mean((abs(h) - 1)^2), weight 0.1 |
| Optimizer | AdamW, encoder learning rate 2e-5, head 1e-3, weight decay 0.01, 100 warm-up steps then linear decay, gradient clipping 1.0 |
| Steps | 1,200 of 16 triplets; the checkpoint with the best val AUC was kept (step 800) |
| Seed | 20261112 |
| Hardware | laptop CPU (Intel Core i5-12450H, 8 threads), 8,628 s of training |
| Software | Python 3.14.7, PyTorch 2.15.0 (CPU), Transformers 5.22.2 |
| Shipped file | ONNX (opset 17), fp32, 948,884,565 bytes, SHA-256 `a309986d112020fd2f2816a2d626bb742456edf0d19e240fddcd3ab9506b3b54`; vocab SHA-256 `b96cc938b4009d063a605930cb82aef2c91ee52a94e94e6fcb78510d4ee5310b` |
| PyTorch checkpoint | SHA-256 `80c267b7a61c4bcc4d5a3d500e84ed239d100cb47fca1221d223b88f6a958875` |
| Threshold | a window pair is changed when more than 13 of 256 bits differ (0.0508), chosen on val (balanced accuracy; the 5% false-alarm rule picks the same value) |

The ONNX file gives the same bits as the PyTorch model on all 380 distinct val windows. An int8
copy (238 MB) was tried and rejected: 40% of its bits differ from the PyTorch model's (D126).
The worker tokenizes with a plain-Python WordPiece tokenizer (`app/legalhash/wordpiece.py`)
that gives the same ids as the Hugging Face tokenizer on 3,987 test texts.

Run record (config, summary, export manifest, training log): `ml/train/narrative_hash/runs/muril_v1/`.
The weights are not in git (they are large); `data/models/narrative_hash/muril_v1/` holds them
on the build machine and is checked by SHA-256 before use.

## Training data

Only the `dataset_v3` train split (D119). Data digest (SHA-256 of all pools):
`37eaffb1efa7a0d12345e845a4253392d2ca70a26adfa9b3a84814ff87ff4c8e`. Dataset hash
`62e59a668b8333ded9e8583d20ae8ce36e7c792b8c8787694a2efcc850f45016`.

| Pool | Source | Size |
|---|---|---|
| Anchors | windows of the generator's clean narrative of the 140 untouched train versions | 1,503 windows |
| Noisy reads (positives) | the same windows read by OCR (PP-OCRv5, Phase 6 engine) from the digital PDF, scan_sim, photo_sim and two Phase 10 augmentations of each untouched version, and scan_sim and photo_sim of two format-only versions per base | 13,020 windows |
| Real edits (hard negatives) | windows that differ after a dataset wording edit (negation, modal, sentence added or removed, word swap, reword): clean text and OCR of the edited copies | 1,283 clean and 2,524 OCR windows, on 885 anchors |
| Synthetic | OCR-like character noise for positives; negation, modal or quantifier, word swap and sentence swap edits for negatives | made while training |

2,444 narrative pages were read by OCR for this (`ml/train/narrative_hash/select.py`); 39 copies
had no readable narrative label and were left out. Comma changes (N_PUNCT) were never used as
negatives, because OCR drops commas all the time.

## Results (val, the Phase 8 sample)

The same 501 copies (167 versions, 6 val bases) as the baselines and verify v1. Each copy is
compared with its stored original: both narratives read by OCR, split into windows, aligned in
order; a copy is changed when its most changed window pair is above the threshold, or a check
fires. 13 copies are left out because the narrative label was not read on one side. The
threshold was chosen on these copies, so these are val numbers; test is run once in Phase 27.

| Method | AUC | Narrative edits caught | False alarm on honest copies |
|---|---|---|---|
| Plain MuRIL cosine on the same windows, best point (with gaps and both checks) | 0.753 (0.800 with gaps) | 59 of 80 (0.738) | 5 of 159 (0.031) |
| Narrative hash alone | 0.960 | 68 of 80 (0.850) | 2 of 159 (0.013) |
| **Narrative hash with both checks** | | **74 of 80 (0.925)** | **2 of 159 (0.013)** |

By kind (hash with both checks): negation 15 of 15, modal or quantifier 14 of 14, sentence
added 18 of 18, sentence removed 18 of 18, word swap 6 of 6, reword 2 of 3, comma change 1 of 6.
By capture: digital 24 of 27, scan 25 of 26, photo 25 of 27. AUC per capture: digital 0.970,
scan 0.978, photo 0.936. Entity-only changes (F's job) are flagged by N in 3 of 33 copies.

**Hand-made set** (`tests/fixtures/`): 50 wording edits written by hand (43 on real val windows,
7 written in the same style) and 50 real OCR reads of honest copies. Hash alone: 32 of 50 edits
caught; hash with both checks: 48 of 50 (word swaps 13 of 15). False alarms: the hash flags 2
of 50 noisy reads, the checks 0 of 50.

Files: `analysis/narrative_hash/results/` (`muril_v1_narrative_hash.json` for the shipped ONNX
file, `plain_muril_cosine.json`, `handmade.json`).

## Limits

- **Comma changes are missed** (1 of 6 on val). They are Minor (E16) and look like OCR noise.
- **Small samples.** 80 edits and 159 honest copies on val; the intervals are wide.
- **Simulated captures only.** Real photos (Phase 10, 0 of 400 so far) may be harder.
- **The val narratives read cleanly.** 4,299 val windows hold only 380 distinct texts: the OCR
  reads most narrative text exactly. Harder photos will give more noise than this measured.
- **Same template family.** Train and val share sentence templates (family A). test_unseen
  (family B) measures how it does on unseen wording in Phase 27.
- **Role swaps are invisible to N.** Names are placeholders, so "A hit B" and "B hit A" give the
  same text; F compares names as a set, so they do not see it either.
- **The word-swap check needs real words.** A swap to a word outside MuRIL's vocabulary, or an
  OCR misread that happens to make another real word, is missed or flagged wrongly.
- **Size.** The shipped file is 905 MB, which makes the worker image larger (Phase 15).
- **Language.** English only (D39).

# 2. Field tagger (Phase 13)

## What it does

Reads the OCR words of a page and tags each word as part of a critical field value (B- or I-
for each of the 32 fields) or not (O). It does not replace the label rules of Phase 7: the rules
go first, the tagger only fills a field the rules did not find and flags a disagreement
(`app/legalhash/tagger.py`, `fields.apply_tagger`). A disagreement never replaces the rule
value: the value is kept, flagged `tagger_conflict` and its confidence is capped at 0.5, so
verify reports the field as "could not verify" instead of picking one.

## Model

| Item | Value |
|---|---|
| Encoder | `google/muril-base-cased` (Apache-2.0), revision `afd9f36c7923`, files pinned by SHA-256 |
| Head | linear layer over 65 tags (O, and B and I for 32 fields), on the first word piece of each word |
| Input | the OCR words of a page in the reading order of the rules, as word pieces (the WordPiece tokenizer of the worker), in windows of 256 pieces with a stride of 192 |
| Trained | top 6 of 12 encoder layers and the head; embeddings and bottom 6 layers frozen |
| Loss and optimizer | cross-entropy; AdamW, encoder 3e-5, head 1e-3, weight decay 0.01, 60 warm-up steps then linear decay |
| Steps | 900 of 8 windows; the checkpoint with the best val field-word F1 was kept (step 900, F1 0.768) |
| Seed | 20261113 |
| Hardware | laptop CPU, 8 threads, 5,999 s of training |
| Shipped file | ONNX (opset 17), fp32, 948,293,049 bytes, SHA-256 `c561b4e9fe4e5ddf3eb0d62f32014f87477e47d3576be033ec2a4cbb034eec2a`; same tag as PyTorch for all 48,253 val words |
| PyTorch checkpoint | SHA-256 `28d4c6fb61d39d2085e844916aef9ff3cd4bfc84a477f61cc57e4e05c063ea86` |
| Settings | runs whose lowest word probability is below 0.3 are not used; an added value gets the lower of its OCR confidence and that probability (both chosen on val) |
| Speed | 0.33 s per page on this laptop (2 threads), against 3.4 to 4.0 s for OCR |

Run record: `ml/train/field_tagger/runs/muril_v1/`.

## Training data

Train split only (D119). 2,099 pages: page 1 (the field page) of 839 train copies read by OCR
for this phase (untouched scan, photo and one augmentation; a format-only photo; two field-edit
photos per base), and page 2 of 1,260 untouched, augmented and format-only copies read for
Phase 12. Word labels come from the printed field values of each version (the clean PDF text
layer read by the Phase 7 rules, which are exact on clean text), placed on the OCR words by fuzzy
matching, with the height of the value on the page to tell two equal values apart: 24,288 of
24,387 values placed (99.6%); the rest are left unlabelled, never guessed. 372,182 words, 56,570
in a field. Data digest `e149dccacbe7e52430581c03ad78cddfd2630ceb50b317928661b6241bbcc64a`.

## Results (val, the Phase 8 sample)

Extraction accuracy (the Phase 7 measure) on the same 501 copies:

| Capture | Rules alone (Phase 7) | Rules with the tagger |
|---|---|---|
| all | 0.9753 (12,397 of 12,711) | 0.9777 (12,427 of 12,711) |
| digital | 0.9946 | 0.9946 |
| scan | 0.9920 | 0.9920 |
| photo | 0.9393 | 0.9464 |

What it did on photos: 32 values added (all right against the labels), 133 conflicts flagged (19
where the rule value was wrong, 114 where it was right). Verify v1 on the same copies: Tampered
caught unchanged in every capture; on photos the false alarm on Equivalent copies went from 7 to
6 of 54 and Inconclusive from 25 to 26 of 54. File: `analysis/field_tagger/results/muril_v1_val_sample.json`.

## Limits

- **Small gain.** The tagger adds 0.24 points overall and 0.71 on photos. Most remaining errors
  are misread characters in the right place, which no tagger can fix.
- **Noisy conflicts.** Most conflicts (114 of 133 on photos) flag a value the rules read right,
  which can turn an Equivalent copy Inconclusive. The settings were chosen so that, on val, this
  never raised the false alarm or lowered Tampered caught.
- **Low confidence.** Field-word F1 0.768: its probabilities are low, which is why a low cut-off
  (0.3) was chosen on val; a value it adds keeps that low confidence.
- **Simulated captures only; same templates as train.** Real photos and test_unseen come later.
- **Size.** 905 MB more in the worker image if shipped (Phase 15 decides).
