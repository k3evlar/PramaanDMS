# Real phone-photo set

Real photos of printed FIR-Tamper v3 pages. Phase 6 uses them to check OCR on real phone photos. Phase 10 reuses the same set and adds more phones and conditions. All documents are synthetic ("Synthetic document. Not a real record." is printed on each page).

The documents come from the val and test splits only. Real captures must never be used for training (`BUILD_PLAN.md` Phase 10).

## What to print

Print the 10 files in `print/` (`RP01.pdf` to `RP10.pdf`). Each is page 1 of one dataset version. Use plain A4 paper, 100% scale ("actual size"), black and white is fine.

| Set doc | Type | What it is |
|---|---|---|
| RP01, RP02 | FIR | Untouched copies |
| RP03, RP04 | FIR | One field edited on page 1 (E8 place, E2 date) |
| RP05 | Charge sheet | Untouched copy |
| RP06, RP07 | Charge sheet | One field edited on page 1 (E5 law section added, E9 evidence item) |
| RP08 | Witness statement | Untouched copy |
| RP09, RP10 | Witness statement | One field edited on page 1 (E3 time, E4 vehicle number) |

`manifest.csv` links each set doc to its exact dataset version (`version_id`) and original (`original_id`).

## What to shoot (Phase 6: 40 photos)

Each page with **2 phones** in **2 conditions**:

| Code | Condition |
|---|---|
| C1 | Good light. Page flat on a table, phone held roughly above it, whole page in the frame with some table around it |
| C2 | Harder. Dim room light or a lamp from one side, phone tilted about 20 to 30 degrees, whole page still in the frame |

Use the phone's normal camera app, no scanner app, no filters, no zoom. Keep the original JPEG (do not crop, rotate or resize).

## How to name the files

`<set doc>_<phone>_<condition>_<shot>.jpg`, for example `RP03_P2_C1_01.jpg`.

| Part | Values |
|---|---|
| set doc | RP01 to RP10 |
| phone | P1, P2 (Phase 10 adds P3, P4) |
| condition | C1, C2 (Phase 10 adds new codes, for example C3 folded, C4 shadow, C5 glare) |
| shot | 01; use 02, 03 for extra attempts of the same photo |

Put the photos in `photos/` and fill in `phone_model` and `taken_on` (date) for each row in `manifest.csv`. New phones, conditions or extra shots are new rows; existing rows never change.

## Privacy

Photograph only these printed pages. Make sure no people, screens, papers or other personal items are in the frame. Photos keep their EXIF data; turn off location (GPS) in the camera app before shooting.
