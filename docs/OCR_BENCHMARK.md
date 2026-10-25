# OCR benchmark (Phase 6)

Status: done. Engine chosen on train/val; the single `test_unseen` run was made on 2026-10-25
after all settings were fixed (section 6a). The owner accepted the photo result as a known weak
spot (D104).

## 1. What was measured

| Item | Value |
|---|---|
| Data | FIR-Tamper v3 (`dataset_v3/`, labels SHA-256 `d0bedf37...61b6`) |
| Sample | `analysis/ocr/sample.json`, seed 20261024 (`make_sample.py`). train/val: 120 pages, 40 each of digital, scan_sim and photo_sim, spread over FIR, charge sheet and statement. test_unseen: 60 pages (template family B), kept for one final run |
| Ground truth | Text: the version's digital PDF text layer, in reading order. Critical fields: the values printed on that page, from `labels.json` and the generator's display format, 1,549 fields on the 120 pages |
| Critical-field exact match | The printed value appears exactly, case included, in the OCR text. Raw OCR output only (whitespace collapsed); normalisation is Phase 7 |
| CER, WER | Levenshtein on characters and on words, both sides in the same reading order |
| Confidence quality | AUROC of word confidence for "word is correct" |
| Machine | Intel Core i5-12450H (12 logical CPUs), 16 GB RAM, Windows 11, Docker Desktop (12 CPUs, 7.6 GB to Docker). CPU only, no GPU (owner choice) |
| Runtime | Worker image `pramaan-worker:dev`, Python 3.12.15, 2 threads per engine (`OMP_NUM_THREADS=2`), each engine in its own process |
| Engines | PP-OCRv5 mobile through RapidOCR 3.10.0 and ONNX Runtime 1.31.0 (models pinned by SHA-256, D102). Tesseract 5.5.0 (`eng`, `--oem 1 --psm 3`). Page orientation for both: Tesseract OSD |

**Scans and photos are simulated.** `scan_sim` and `photo_sim` are made by the dataset
generator, not by a scanner or a phone. Real captures have problems the simulator does not
make (glare, curled paper, motion blur, low light, stamps and handwriting over text), so these
numbers are **probably better than real life**. Real photos are measured separately (section 7).

## 2. Results on train/val (120 pages)

Critical-field exact match:

| Run | All (n=1,549) | Digital | Scan (sim) | Photo (sim) | Failures |
|---|---|---|---|---|---|
| **PP-OCRv5 mobile, cleanup, max side 2000** | **0.966** | 0.972 | 0.982 | **0.946** | 0 |
| Tesseract, cleanup | 0.942 | 0.984 | 0.975 | 0.871 | 0 |
| PP-OCRv5 mobile, no cleanup, max side 4000 | 0.946 | 0.988 | 0.986 | 0.869 | 0 |
| Tesseract, no cleanup | 0.896 | 0.984 | 0.963 | 0.750 | 0 |

Text accuracy, speed and memory:

| Run | WER digital / scan / photo | CER photo | Seconds per page, mean (p95): digital / scan / photo | Peak memory | Confidence AUROC |
|---|---|---|---|---|---|
| **PP-OCRv5 mobile, cleanup, 2000** | 0.064 / 0.054 / **0.141** | 0.091 | 3.78 (5.12) / 4.01 (5.60) / 3.42 (4.57) | 818 MB | 0.714 |
| Tesseract, cleanup | 0.097 / 0.080 / 0.233 | 0.164 | 2.45 (3.20) / 2.34 (3.54) / 1.87 (2.51) | 244 MB | 0.923 |
| PP-OCRv5 mobile, no cleanup, 4000 | 0.058 / 0.067 / 0.313 | 0.253 | 4.81 / 4.62 / 3.07 | 1,855 MB | 0.713 |
| Tesseract, no cleanup | 0.090 / 0.114 / 0.416 | 0.327 | 0.78 / 0.90 / 0.71 | 198 MB | 0.924 |

Seconds per page are cleanup plus OCR, measured inside the worker. Loading the models takes
0.7 s once per process. In the running stack the first OCR job took 4.4 s and the next 2.6 s
(models stay loaded).

Critical-field exact match on simulated photos, by field type:

| Field type | n | PP-OCRv5 mobile, cleanup, 2000 | Tesseract, cleanup |
|---|---|---|---|
| Dates | 115 | 0.974 | 0.930 |
| Times | 37 | 0.946 | 0.892 |
| Amounts | 26 | **0.846** (below 90%) | 0.846 |
| IDs | 128 | 0.914 | 0.742 |
| Names | 213 | 0.962 | 0.920 |
| Sections | 17 | 0.941 | 0.824 |

Raw per-page output: `analysis/ocr/results/trainval/*.jsonl.gz`; scores:
`analysis/ocr/results/trainval/metrics.json` (`python analysis/ocr/evaluate.py --group trainval`).

## 3. Tuning done on train/val only

1. **Image side.** PP-OCRv5 mobile with cleanup at max side 4000 (RapidOCR's input limit) and
   2000: 2000 was as accurate or better and about twice as fast (7.2 s to 3.8 s per digital page,
   1.9 GB to 0.8 GB memory). Measured with the old orientation threshold: 0.946 at 4000 against
   0.951 at 2000.
2. **Orientation threshold (D103).** With the old OSD confidence threshold (2.0), one upright
   photo was turned upside down (OSD said "180", confidence 2.55) and almost nothing on it was
   read. On the 80 scan and photo pages, upright and turned by 90, 180 and 270 degrees
   (360 checks), 5.0 was the lowest threshold with no wrong turns:

   | Threshold | Upright photos turned wrongly | Turned photos fixed | Turned photos turned wrongly | Turned scans and digital pages fixed |
   |---|---|---|---|---|
   | 2.0 | 1 of 40 | 90 of 120 | 8 | 240 of 240 |
   | 5.0 | 0 of 40 | 75 of 120 | 0 | 240 of 240 |

   With 5.0, photos rose from 0.901 to 0.946 (PP-OCRv5 mobile) and from 0.832 to 0.871
   (Tesseract). The superseded runs are kept in `results/trainval/superseded_osd_conf2/`. The
   "cleanup, max side 4000" run was not repeated with 5.0. A photo turned sideways that OSD is
   unsure about is left as it is.

## 4. Engines not chosen

| Engine | Result | Why not |
|---|---|---|
| PP-OCRv5 server (RapidOCR, ONNX) | About 150 to 230 s per page and up to about 5.7 GB memory on a short partial run at max side 4000. The raw output of that run was not kept, so these are approximate | Over the 10 s cap by 15 times or more. Owner excluded it; its models are removed from the image |
| PaddleOCR on PaddlePaddle 3.3.1 | Did not run on this machine (x86_64, AVX2): after adding libgomp1, libgl1 and libglib2.0-0, inference failed in the oneDNN executor | Owner rule: no workarounds. Replaced by RapidOCR running the same PP-OCRv5 models (D102) |
| Tesseract 5.5.0 | 0.942 critical exact | 2.4 points behind PP-OCRv5 mobile. It stays installed for page orientation and as a fallback engine (`PRAMAAN_OCR_ENGINE=tesseract`) |

## 5. Decision

Rule (fixed by the owner before the run): the best critical-field exact match on train/val; if
two engines are within 1 point, the faster one; at most 10 s per page on CPU.

**Chosen: PP-OCRv5 mobile through RapidOCR, with cleanup, max side 2000** (0.966 against 0.942
for Tesseract, a 2.4-point lead; 3.4 to 4.0 s per page, p95 at most 5.6 s). This is the default
for OCR jobs (`PRAMAAN_OCR_ENGINE=ppocrv5_mobile`).

Image sizes: worker 1.08 GB (1.41 GB before the server models were removed), API 409 MB.

## 6. Photo "usable text" bar: not met yet

Agreed bar on simulated photos after cleanup: at least 95% of critical field values exact and WER
at most 10%, with every field type at 90% or more.

| Measure | Bar | Result (train/val) | Pass |
|---|---|---|---|
| Critical fields exact | at least 0.95 | 0.946 (507 of 536) | No, by 0.4 points (3 fields) |
| WER | at most 0.10 | 0.141 | No |
| Every field type at least 0.90 | | Amounts 0.846 (22 of 26) | No |

What the 29 photo misses are (raw output): 6 values not read at all; 5 case errors ("Zz" for "ZZ",
"RS." for "Rs."); 1 letter for digit ("00o" for "000"); 17 other errors (wrong digits, inserted
spaces, dropped commas in a section list, a value merged with the next word). Several of these
(case, spacing, commas) are what Phase 7 normalisation handles, but the bar is on raw output.

WER is high even on digital pages (0.064) while their critical fields are 97% exact. Part of
it may come from word splitting and reading order rather than wrong characters. TODO: verify how
much.

The owner accepted this as a known weak spot (D104). Photo work continues in Phase 10 (real
capture set and augmentation).

## 6a. Held-out result (test_unseen, run once)

60 pages of template family B (20 per capture), run once on 2026-10-25 with the settings above.
Nothing was changed after this run. Both engines were run so the comparison is complete; the
choice was already fixed by the train/val rule.

| Run | All (n=752) | Digital | Scan (sim) | Photo (sim) | WER digital / scan / photo | Seconds per page, mean | Peak memory | AUROC |
|---|---|---|---|---|---|---|---|---|
| **PP-OCRv5 mobile, cleanup, 2000** | 0.932 | 0.992 | 0.983 | **0.828** | 0.072 / 0.147 / 0.285 | 4.0 / 3.9 / 3.5 | 798 MB | 0.565 |
| Tesseract, cleanup | 0.938 | 0.992 | 0.996 | 0.831 | 0.098 / 0.159 / 0.333 | 2.0 / 2.2 / 1.8 | 243 MB | 0.808 |

Simulated photos by field type (PP-OCRv5 mobile): dates 0.881 (n=59), times 0.882 (17), amounts
0.778 (9), IDs 0.787 (61), names 0.833 (108), sections 0.571 (7). Every type except none is below
0.90.

What this shows:

- On held-out pages the two engines are within 1 point (Tesseract 0.6 points ahead overall).
  On train/val PP-OCRv5 mobile led by 2.4 points. The choice stands because the rule was fixed
  before this run, but the lead is not confirmed on unseen data.
- Photos are much worse than on train/val (0.828 against 0.946). One photo (STM-0063, page 2)
  was again turned upside down by OSD, now above the 5.0 threshold, and almost nothing on it was
  read: 7 of the 45 photo misses. The other 38 misses on 254 fields (85% exact) are general
  weakness on these photos. With 20 photo pages the sample is small.
- PP-OCRv5 confidence is even less useful here (AUROC 0.565).

Raw output: `analysis/ocr/results/test_unseen/`; scores in its `metrics.json`.

## 7. Real photos

Not measured yet; they do not block Phase 6 (owner choice). The capture set is ready in
`real_capture_set/`: 10 printable pages, 2 phones x 2 conditions = 40 photos, named
`RPxx_P1|P2_C1|C2_01.jpg` (see its README). Phase 10 reuses the same set.

To score them once they are in `real_capture_set/photos/` (rows without a photo are skipped):

    docker run --rm --read-only --tmpfs /tmp -e PYTHONPATH=/srv -v <dataset_v3>:/data:ro \
        -v <real_capture_set>:/real:ro -v <analysis/ocr>:/bench pramaan-worker:dev \
        python /bench/run_benchmark.py --group real --engines ppocrv5_mobile --modes clean
    python analysis/ocr/evaluate.py --group real

Results are reported by condition (`real_C1`, `real_C2`) against the same bar as section 6.
The path was tested with one simulated photo standing in for a real one (removed afterwards).

## 8. Known limits of this benchmark

- Simulated scans and photos only (section 1).
- 120 pages; one field type (amounts on photos) has only 26 values, so one miss moves it 3.8 points.
- Timing: a few short test runs overlapped some benchmark runs, which may add small noise to the
  seconds per page.
- PP-OCRv5 confidence separates right from wrong words less well than Tesseract's (AUROC 0.714
  against 0.923): 93% of its words have confidence 0.95 or more, with a 1.1% error rate there.
  Later phases should not treat a high confidence as proof of a correct read.
- When the page corners are not found on a photo (4 of 40 train/val photos), the page is not
  flattened and is marked `low_quality_input`. Words are still read, but on a tilted page the
  label and value of a row can land on different lines, so the reading-order text (and WER) is
  much worse there.
- English only (D39).
