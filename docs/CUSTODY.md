# Chain of custody, legal hold and archive (Phase 21)

Goal: a readable history of every document, and no way to destroy evidence. Decisions D162 to D167 in `DECISIONS.md`.

## 1. Custody timeline

`GET /documents/{document_id}/custody` (nginx: `/api/documents/{id}/custody`).

- Who may read it: IO, Supervisor and Court Clerk members of the document's case, and Auditors (an Auditor need not be a member). Admins and non-members get 403.
- Each item: event type, plain-English label, actor and role, time, client address, reason, details (IDs, hashes, sizes, never document content), `log_index` (the leaf in the transparency log) and `log_status` ("in the log" or "not yet in the log").
- Query: `limit` (1 to 1000, default 500), `offset`. Oldest first. `more` says whether older or later items exist.
- Reading it is a custody event (`document.custody_viewed`).
- Steps of a release or archive request (asked, approved, rejected, withdrawn, carried out) carry the document id, so they appear in the timeline.
- Search by user, document, case, event type and date range stays at `GET /custody/events` (Auditors only, Phase 17). It uses SQL equality and prefix matching with bound parameters. No user text reaches a regular expression.

## 2. Labels

`app/custody/labels.py` has one label for every type in `EVENT_TYPES`. `tests/app/test_custody_phase21.py` fails if a type has no label. That test is the check for "custody view complete for every action type".

## 3. Legal hold

- Place: `POST /documents/{document_id}/legal-hold` `{reason}`. One person: an IO or Supervisor member of the case. Reason of at least 10 characters.
- One active hold per document. Several holds can exist over time.
- Release: only through the two-person approval `legal_hold.release` (target is the hold id, case is the document's case). A member IO or Supervisor asks. A different Supervisor of the same case approves. The person who asked carries it out, once, before it expires. The approval rules are in `docs/ACCESS_MATRIX.md` and `app/access/approvals.py`.
- A hold on a document does not stop reading, checking or new versions. It blocks archive.

## 4. Archive

- Archive: only through the approval `document.archive` (target is the document id). Same asking and approving rules as a release.
- Refused while a hold is active, at request time and again when carried out (a hold may arrive in between).
- A hold cannot be placed while an archive request for the document is open (REQUIREMENTS.md 4.2, ASVS V2.2.3). Withdraw or reject the request first.
- An archived document stays readable and verifiable: pages, OCR results, checks of copies, the seal and the timeline all work. It takes no new versions (409 `document_archived`). It is marked "Archived" in lists and on its page.
- There is no un-archive in this version. A hold can still be placed on an archived document.

## 5. Nothing is deleted

- The API has no DELETE, PUT or PATCH route (`tests/app/test_access_matrix.py::test_no_route_deletes_anything` and the Phase 21 route test, which also looks for delete-like words in paths).
- `legal_holds`, `legal_hold_releases` and `archive_records` are append-only: migration 0014 removes UPDATE, DELETE and TRUNCATE from the app role on PostgreSQL. Originals stay under Object Lock (Phase 5, D105).
- Someone with database owner or shell access can still go around these rules. The transparency log (Phase 20) is what detects a changed custody row.

## 6. Status in responses

`GET /documents/{id}` and `GET /cases/{id}/documents` add `legal_hold_active`, `legal_hold_id`, `legal_hold_since`, `archived`, `archived_at`.
