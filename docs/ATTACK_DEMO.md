# Attack demo

Phase 27. Five attacks on the running system. Each one is made for real, and each one is caught and shown. The script is `tools/attack_demo.py`. Its output from the run on 2026-12-04 is saved in `analysis/attack_demo/run_output.txt`.

These attacks show that the controls built in earlier phases work on the real stack. They are not a full penetration test (see section 7 for what was not tried).

## 1. Before you start

- The stack is up: `docker compose up -d --wait`. If port 8080 is busy, set `$env:PRAMAAN_HTTP_PORT="8081"` first. If the API or worker restarts in a loop after Docker was restarted, run the same command again; it unseals OpenBao.
- The demo accounts exist (`data/demo_accounts.txt`). The script signs in as the IO, the Supervisor, the Auditor and the Admin by itself and never prints a password or a code.
- `dataset_v3/base_docs` is on this machine, and `.venv` is made (`python tools/setup_env.py`, then the Python requirements).
- Run from the repository root: `.venv\Scripts\python tools\attack_demo.py`. One attack only: `--only a`. A to E are the attacks, S is a smoke check.

The script makes a NEW demo case ("Attack demo case") and attacks only the rows and objects that case made. It deletes nothing that exists. It edits two kinds of rows by hand as the database owner (a custody row and a storage pointer, both of the new case) and puts both back. It never runs `docker compose down -v` and never touches `docker/secrets` or `data/models`. It takes about 5 minutes after the first check has loaded the models. Exit code 0 means every attack was caught.

## 2. What each attack shows

### A. Direct database edit of a custody row

**Attack.** Someone with database access changes who did something. The script changes the actor of the "document uploaded" event of the demo case from `USR-IO-4491` to `USR-FORGED-0000`, using the database owner role (the app's own role cannot edit this table).

**What to show.** The Auditor runs the transparency log checker (`POST /api/ledger/check`, or the Audit screen). Before the edit it reports no problem about that event. After the edit it reports `row_edited` with the leaf number and two hashes: the one that was logged and the one of the row as it is now.

**Expected result.** `ok=False`, one new alert of kind `row_edited` for that event. Real run: leaf 926, event 928, logged hash `c4a804fc...`, current hash `da7e4404...`. The script then puts the row back. The alert stays in the append-only alerts table (the alerts total went from 2 to 3). That is intended: a restored row does not erase the record that it was changed.

**Limit.** Detection, not prevention. The checker finds the change when it runs (the worker runs it on a schedule; an Auditor can run it now).

### B. Stored file: lock, overwrite and a changed pointer

**Attack.** Someone with the storage credentials of the app tries to delete or shorten the lock of a stored original, and to write other bytes under the same key. Then someone with database access points the record at the new bytes.

**What to show and what happens (real run).**
1. Before: the live check passes (the Supervisor can issue a QR-sealed copy).
2. Delete of the locked version: `AccessDenied`. Shorten the retention: `InvalidRequest`. SeaweedFS Object Lock in COMPLIANCE mode refuses both.
3. Writing new bytes under the same key is **allowed**. It does not change the locked version: it adds a newer version. The newest version of the key now holds the attacker's bytes, and the recorded version still reads as the original. Say this plainly: Object Lock stops deletes and changes of the locked version, it does not stop a new version being added.
4. The script then changes the pointer of the demo record (`storage_objects.version_id`) to the attacker's version, as the database owner.
5. The Supervisor asks for a QR-sealed copy. The live check reads the stored bytes, and the request is refused: `409 original_check_failed`, "The stored original did not pass its hash and seal check, so no copy was made. This is recorded."
6. The script puts the pointer back. The check passes again.

**Expected result.** `AccessDenied` on the delete, 409 after the pointer change, pass after the restore.

**Limits.** The attacker's version stays in storage under that demo key (the app's credentials cannot delete it; it holds only junk bytes and is not locked). A re-check that runs only on a schedule would find the pointer change at its next run; the live check finds it when a copy is issued, a download is made or a report is made. The hourly re-check was not run in this demo.

### C. Admin opens evidence

**Attack.** The System Admin tries to read a document, its custody timeline and its seal.

**What to show.** The three requests answer `403` (`not_a_member`). Then the Auditor reads the custody log (`GET /api/custody/events?event_type=access.denied`, or the Audit screen): one `access.denied` event for each request, with the Admin's ID, the route and the document ID.

**Expected result.** 403, 403, 403 and three `access.denied` events.

### D. Model swap and a changed threshold

**Attack.** Someone replaces a model file with another file of the same name, or raises a threshold (so that edits are missed).

**What to show.** The script uses a temporary copy only. `data/models` is never changed, so nothing needs to be restored.
1. The real model folder passes the registry check (1.9 s).
2. A different file named `narrative_hash.onnx` in the temporary copy is refused: "narrative_hash.onnx does not match the signed registry".
3. The same swap through `load_runtime`, the loader the worker uses, is refused with the same message.
4. A temporary copy of the registry with the narrative threshold raised to 0.9 is refused: "the model registry or its config was changed: signature does not check".

**Expected result.** Three refusals and one pass.

### E. Forged QR code

**Attack.** A QR code of the right shape, signed with another key, is printed on a page, photographed and sent to the public page.

**What to show.** The public page (no sign-in) answers with the fixed text "This QR code is not valid."

**Expected result.** Outcome `qr_invalid`, message "This QR code is not valid." A replayed real QR on another document's page is tested in `docs/RESULTS.md` section 8.

### S. Smoke check (not an attack)

One call each for two features that had only run in tests: the Phase 25 date checks route (`GET /api/documents/<doc>/backdating`: 200, and one low flag, rule S1, because the dataset FIR is dated 2024 and was sealed in 2026) and a Phase 26 report (a Section 63 draft made by the IO and checked on the server: `ok`, PDF hash and signature both good). The web app files contain the text of the Date checks panel. The panel itself was not opened in a browser in this run.

## 3. Run it

```
docker compose up -d --wait
.venv\Scripts\python tools\attack_demo.py
```

The run on 2026-12-04 ended with A, B, C, D, E and S all "caught", exit code 0.

## 4. What this does not show

- It does not try to break the system from outside. The ZAP scans are in `docs/RESULTS.md` section 9.
- The database owner edits in A and B are what an insider with database access could do. The checker finds them. It cannot stop them.
- The hourly integrity re-check, the exported tree head copy and the offline `tools/verify_ledger.py` check were not part of this run.
- The local test TSA is not a trusted time authority.
