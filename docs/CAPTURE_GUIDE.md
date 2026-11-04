# Capture guide: the real photo and scan set (Phase 10)

The team prints dataset documents, photographs and scans them in real conditions, and the tools
match every capture to its source page. The set measures how verify does on real photos. It is
for **validation and testing only, never training** (D119): models train on the synthetic
`dataset_v3` train split and its augmentation.

Every document is synthetic (FIR-Tamper dataset, no real persons). Target: at least 400 captures
(BUILD_PLAN Phase 10 exit). The print pack plans 450.

## 1. Make the print pack (once)

```
python -m ml.data.capture.printpack --data dataset_v3 --out print_pack --cards
```

This writes:

- `print_pack/pack/P001_<version>.pdf` to `P150_...`: 150 documents (301 pages) from the val,
  test and test_unseen splits, balanced over the kinds of change (honest copies, format only,
  field edits, narrative, page, stamps, annotations, blur, redaction, and 6 sheets for hand pen
  edits). Each page has a QR code (30 mm) in the bottom right margin: the **capture tag**. That corner is empty on every dataset page, so the tag covers nothing.
- `print_pack/checklist.csv`: for each print, its pages, any pen edit to make, and three
  planned captures (light, angle, conditions).
- `print_pack/tag_cards.pdf`: loose tag cards, only needed if a tag on a page is damaged (place
  the right card beside the page in the photo).

Print every PDF on A4 at **100% scale** ("actual size", not "fit to page").

## 2. Pen edits

For the 6 prints whose `pen_edit` column is filled, change the named field on paper with a
pen, as the column says (overwrite one digit or letter). Their tag already records the field.
Do not pen-edit any other print.

## 3. Take the captures

For each print, make the three captures in its checklist row. For each one, photograph **every
page** of the print, in page order.

| Word | Meaning |
|---|---|
| `daylight` | Near a window or outdoors, no direct sun on the page |
| `tube` | Indoor tube light (CFL or LED tube) |
| `low` | A dim room, no flash |
| `flash` | Phone flash on |
| `scanner` | A flatbed scanner (300 dpi, colour or grey, save as JPEG, PNG or TIFF) |
| `flat` | Phone held straight above the page |
| `angled` | Phone tilted about 20 to 40 degrees |
| `folded` | Fold the page in half, then open it flat again |
| `crumpled` | Crumple the page, then flatten it by hand |
| `shadow` | Your hand or the phone casts a shadow on part of the page |
| `glare` | A shiny reflection of the light on part of the page |

Also allowed if they happen: `blur` (shaky or out of focus), `partial` (an edge of the page cut
off). Folding and crumpling cannot be undone, so do the captures of a print in the order of its
row (flat ones first).

Rules:

- Keep the QR tag in the photo. If it is covered or torn, put the right tag card beside the page.
- Frame only the page on a table. **No faces, ID cards, screens or other papers** in the photo.
- On iPhones set Camera > Formats > **Most Compatible**, so photos are JPEG (HEIC is not taken).
- Do not edit, crop or filter the photos. Send the original files (not through WhatsApp,
  which recompresses them; use a cable or a drive).

## 4. Put the files in the inbox

One folder per phone and condition, named `<device>__<light>__<angle>[__<condition>...]`:

```
data/capture_inbox/
  pixel7__daylight__flat/            IMG_0001.jpg, IMG_0002.jpg, ...
  redmi-note12__tube__angled__folded/
  epson-v39__scanner__flat/
```

`device` is a short name for the phone or scanner (lower case, digits and dashes), the same
name every time. Several prints can share a folder: each photo is matched by its tag.

## 5. Ingest and check

```
python -m ml.data.capture.ingest --inbox data/capture_inbox --out data/capture_v1
python -m ml.data.capture.check --set data/capture_v1
```

`ingest` reads each tag, refuses any document from the train split, removes metadata (GPS,
camera serial numbers, comments, XMP; only the EXIF rotation is kept, the image data is not
re-encoded), stores the file as `data/capture_v1/files/CAP-<id>.jpg`, and adds a row to
`data/capture_v1/manifest.csv`. Run it again after adding photos; files already in the set
are skipped.

A photo whose tag cannot be read goes to `data/capture_v1/unmatched.csv` with the reason. Look
at it, then add a line for it to `data/capture_inbox/labels.csv`:

```
file,version_id,page,pen_field
pixel7__low__flat/IMG_0042.jpg,FIR-0038-ce452679d8,1,
```

and run `ingest` again. `check` must report no problems. It also counts captures by light,
angle and condition, and says whether the 400 target is met.

## 6. Keep the files safe

The photos cannot be made again exactly. `data/capture_v1/files/` is not in git (it is large);
copy the whole `data/capture_v1/` folder to the team drive after every ingest. The manifest
(committed) holds the SHA-256 of every file, so a copy can always be checked with `check`.
