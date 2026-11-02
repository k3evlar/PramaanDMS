# Verify API and verdict record (Phases 8 and 9)

Verify compares a copy of a document (the **candidate**) with one stored version and returns one
result: Identical, Equivalent, Tampered (Major or Minor), Inconclusive, or Not supported for a
redacted copy. The rules follow `LEGAL_HASH_SPEC.md` section 9 and decisions D41, D47, D112 to
D114. The result is an aid to investigation, not a legal ruling.

All paths are under `/api/` behind nginx. Callers sign in like every other endpoint (development
identity headers until Phase 16).

## Who can verify

A member of the case with the role IO, Supervisor or Clerk (the roles that may read documents).
Auditors and admins cannot: the change list points at document content. Every request, refusal,
re-run and result view writes a custody event: `verify.requested`, `verify.rejected`,
`verify.rerun_requested`, `verdict.viewed`. The change view (Phase 9) adds `verdict.values_viewed`
and `candidate.page_viewed`.

## Endpoints

| Method and path | What it does | Status |
|---|---|---|
| `POST /documents/{document_id}/versions/{version_no}/verify` | Send a copy. Form fields: `files` (one PDF or TIFF, or one image per page in page order) and `redacted` (true if the copy has blacked-out parts) | 201 when settled at once (Identical or declared redacted), 202 when queued |
| `GET /verifications/{verification_id}` | Status, first verdict and every re-run | 200 |
| `GET /documents/{document_id}/verifications` | The document's verifications, newest first, without records | 200 |
| `POST /verifications/{verification_id}/rerun` | Run a finished verification again | 201 (checked at once) or 202 (queued) |
| `GET /verifications/{verification_id}/values` | Phase 9. The text read on each side of every item in the first verdict's `changes` and `could_not_verify`, in the same order: `{available, changes: [{original: [text], candidate: [text]}], could_not_verify: [...]}`. A text is `null` when no entry matches. `available` is false for a copy that was not compared (Identical, Not supported, not finished) | 200 |
| `GET /verifications/{verification_id}/pages/{page_no}` | Phase 9. One page of the stored copy as a PNG, checked against its SHA-256 first (409 `candidate_changed` if not). Pages run through the files in the order sent. 404 for an Identical copy (nothing stored) | 200 |

File rules are the upload rules (type by content, 25 MB in total, at most 30 pages). Several files
must all be single-page images. Errors use the usual body `{"error": code, "message": text}`:

| Code | Status | Meaning |
|---|---|---|
| `no_file`, `too_many_files`, `mixed_files`, `too_many_pages` | 422 | The files do not form one copy |
| `too_large` | 413 | Over the size limit |
| `unsupported_type` and other file codes | 415 or 422 | As for uploads |
| `original_not_read` | 409 | The stored original has no field map yet; wait for its reading to finish |
| `not_finished` | 409 | Re-run asked before any result |
| `not_a_member`, `role_not_allowed` | 403 | Access refused |

## How a result is reached

1. One file whose SHA-256 equals the stored version's: **Identical**. Nothing is stored (the
   bytes are the original's) and no job runs.
2. `redacted=true`: **Not supported**, with the message "Redacted copies are not supported in
   this version." The copy is stored, but not read.
3. Otherwise the files are stored write-once (COMPLIANCE lock, D113) and a worker job:
   - checks each stored file against its recorded SHA-256;
   - reads every page with the same OCR engine and settings as the original;
   - looks for redaction boxes on each cleaned page (`app/verify/redaction.py`); one box gives
     **Not supported**;
   - extracts the candidate's fields and narrative entities with the field key (worker only,
     D106) and compares them with the original's field map (`app/verify/rules.py`).
4. A difference is a **clear change** only when every field or entity it involves was read with
   OCR confidence at or above `min_conf` and its value parsed. Differences that are not clear go
   to "could not verify". A field whose fingerprint matches is verified even at low confidence.
5. Any clear change: **Tampered**, Major if any clear change is Major (critical field, narrative
   entity, page count), else Minor (non-critical field, list order). Otherwise anything in "could
   not verify": **Inconclusive**. Otherwise **Equivalent**.

Phase 8 compares fields, narrative entities and the page count. Narrative wording (Phase 12) and
stamps, seals and signatures (Phase 14) are not compared yet, so a copy changed only there can
come out Equivalent. Phase 15 brings the final verdict logic.

## Response of `GET /verifications/{id}`

```json
{
  "verification_id": "uuid", "document_id": "uuid", "version_no": 1,
  "status": "queued | running | done | failed",
  "candidate_sha256": "hex", "page_count": 2, "files": 1, "declared_redacted": false,
  "created_by": "user id", "created_at": "time",
  "errors": ["short fixed message of a failed job"],
  "message": "Redacted copies are not supported in this version. (only for Not supported)",
  "verdict": {"verdict_id": "uuid", "verdict": "Tampered", "severity": "Major", "created_at": "time",
              "created_by": "user id", "rerun_of": null, "record": {}},
  "reruns": [{"verdict_id": "uuid", "rerun_of": "first verdict id", "matches_first": true,
              "differs_in": [], "record": {}}]
}
```

## Verdict record (`record`, schema version 1)

The record holds IDs, hashes, field names, pages, boxes and confidences. It never holds a field
value or any other document text.

| Key | Content |
|---|---|
| `schema_version` | `"1"` |
| `verdict`, `severity` | The result |
| `rule` | `sha256_match`, `declared_redacted`, `redaction_detected` or `fields_v1` |
| `changes` | Clear changes. Each: `kind` (`field_changed`, `field_added`, `field_removed`, `order_changed`, `entity_changed`, `entity_added`, `entity_removed`, `page_count`), `key` (field name or `narrative` or `pages`), `major`, `detail`, and `original` and `candidate`: lists of `{page, boxes, conf, parsed, flags}` |
| `could_not_verify` | Differences that were not clear, in the same shape |
| `redaction` | `declared`; `boxes` (`[page, x0, y0, x1, y1]`); `detector` settings when a box was found |
| `original` | `document_version_id`, `version_no`, `sha256`, `page_count`, `field_map_id`, `ocr_job_id`, `pages` (`{page, width, height}`) |
| `candidate` | `candidate_id`, `sha256`, `files`, `page_count`, `pages`, `low_quality_pages`, `doc_type`, `flags`, `fields`, `entities` (counts) |
| `thresholds` | `min_conf` |
| `versions` | `app`, `git_commit`, `verify_rules`, `extractor`, `normalize_rules`, `fingerprint`, `key_id`, `ocr_engine`, `ocr_engine_version`, `preprocess`, and the original's extractor, rules and OCR engine version |
| `ms` | Run time in milliseconds |

Boxes are `[page, x0, y0, x1, y1]` in the pixels of that page as it was read (a PDF page rendered
at 300 dpi, or the image as stored, before EXIF rotation), so they can be drawn as shares of
`pages[].width` and `height`.

Page previews (the copy's pages here and the original's at
`/documents/{id}/versions/{n}/pages/{p}`) are turned upright for a photo with an EXIF orientation.
The header `X-Pramaan-Orientation` gives the EXIF value applied (1: none), and the boxes must be
turned the same way before they are drawn.

## Values (Phase 9)

The record never holds values. Each verify job that compares fields also stores the copy's field
map (`candidate_field_maps`, append-only, migration 0006), and `/values` joins the record back to
both field maps by key, page and boxes. Who may read values is the same as for the original's
field map (IO, Supervisor, Clerk members). Values are stored as read, like the OCR text; Phase 18
encrypts both (threat T15).

## Repeatability (FR-23)

A re-run stores a new verdict with `rerun_of` pointing at the first one. `matches_first` is true
when the two records are equal apart from `ms`; `differs_in` lists the keys that differ. Identical
and declared-redacted results are re-checked at once from the stored hashes; the others run the
whole job again on the stored candidate files.
