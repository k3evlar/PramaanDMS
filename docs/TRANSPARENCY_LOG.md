# Transparency log (Phase 20)

The custody log records every action on evidence. This phase makes that log hard to rewrite without being caught. The log is tamper-evident, not tamper-proof: it cannot stop a change, it makes a change show up.

Short version: every custody event becomes a signed leaf in a Merkle tree. After each batch the system signs a tree head. A checker compares the tree with the database. A standalone script lets anyone check proofs without our code. A signed tree head goes to a file every day, and the Auditor keeps copies off the machine.

Design in line with RFC 6962 section 2.1 (Certificate Transparency, hashes and proofs) and RFC 9162 section 2.1 (the proof checking steps). It is a design in line with those documents, not a Certificate Transparency log: there is no public submission, gossip or monitor protocol.

## 1. What goes into the log

- Source of truth: the existing append-only `custody_events` table. Every custody event becomes exactly one log entry, in id order. Nothing is added to the request path.
- A background **sequencer** (a Celery task in the worker, every 10 seconds) takes new events and builds the entries. The API never signs for the log.
- Backfill: the first run turns all events from earlier phases into entries.
- Entries hold what custody events hold: event type, actor, document and case IDs, hashes, time, address, reason. **Never document content** (threat T21). A test checks that the leaf fields are exactly the custody columns.
- The actor comes from the signed-in session, never from a request body (threat T20; a test sends an `actor` in the body and checks the entry shows the session user).

### Leaf data

Canonical JSON (sorted keys, no spaces, ASCII only):

```
{"event": {<every column of the custody event>}, "index": I, "late": false,
 "prev_tree_size": I, "v": 1}
```

- `index` is the leaf's position, from 0 with no gaps.
- `prev_tree_size` is the tree size before this leaf (SECURITY_FORENSICS.md Part E). One leaf is added at a time, so it equals the index.
- `late` is true for an event that was sequenced late (section 6).
- Times are ISO 8601 in UTC with microseconds and a trailing `Z`.

## 2. Hashing (RFC 6962 section 2.1)

```
leaf hash = SHA-256(0x00 || leaf data bytes)
node hash = SHA-256(0x01 || left || right)
MTH of no leaves = SHA-256("")
MTH(D[n]) = node hash of MTH(D[0:k]) and MTH(D[k:n]), k = the largest power of two below n
```

The tree works for every size, not only powers of two. The code is in `app/ledger/merkle.py`. It is a data structure over SHA-256 from Python's `hashlib`; it implements no cipher.

How it was checked, with no invented test vectors:

- Brute force: tests recompute the root from the definition for every size from 0 to 70, check an inclusion proof for every index of every size up to 40, and a consistency proof for every pair of sizes up to 36 (`tests/app/test_ledger_merkle.py`).
- A second implementation: `tools/verify_ledger.py` was written separately, in a different style (it rebuilds roots by walking the tree shape, where the server uses the iterative steps of RFC 9162). It imports nothing from `app/`. The tests run both on the same inputs.
- The only hard-coded value is `SHA-256(0x00)` for an empty leaf, which `hashlib` recomputes in the test. No published Certificate Transparency vectors are used here. TODO: verify: add authoritative vectors if they are fetched from the source.

## 3. Signatures and tree heads

- Key: OpenBao Transit key `pramaan-ledger` (Ed25519, not exportable), made by `openbao-init`. Only the **worker** may sign with it. The API may read its public keys and rotate it (through an approved two-person request). The API has no right to sign with it (checked on the real stack: 403).
- Each entry is signed. A batch is signed in one Transit call (batch signing).

  ```
  entry message: "pramaan-ledger-entry-v1\nleaf_index=I\nleaf_hash=<hex>\n"
  ```

- After each batch the sequencer makes a **signed tree head** (tree size, root hash, time, key version, signature) and stores it in the append-only `tree_heads` table.

  ```
  head message: "pramaan-ledger-sth-v1\ntree_size=N\nroot_hash=<hex>\ntimestamp=<ISO>\n"
  ```

- The key version is not inside the signed message. The key service signs with its latest version, and the row records which version. A verifier uses the public key of that version.
- Everything is checked locally with the public keys (`cryptography`, Ed25519). Anyone with the public key can check; no call to OpenBao is needed. The old versions of the key stay in OpenBao, so old entries and heads still verify after a rotation.
- Rotation: the two-person `key.rotate` action accepts the target `pramaan-ledger`. See `KEY_MANAGEMENT.md`.

## 4. Proofs and API

All routes need the **Auditor** role (like `GET /custody/events`); a refused request is logged as `access.denied`. The role check runs before the query parameters are checked, so a wrong role always gets 403. Every read is itself a custody event (`ledger.viewed`, `ledger.checked`).

| Route | What it gives |
|---|---|
| `GET /ledger/tree-head` | The latest signed tree head, the number of leaves and of alerts |
| `GET /ledger/tree-heads?limit=&offset=` | Signed tree heads, oldest first |
| `GET /ledger/entries?start=&end=` | Leaf data, hash and signature of entries `start` to `end` (at most 500) |
| `GET /ledger/proof/inclusion?index=&size=` | An inclusion proof (audit path), the root and the signed tree head of that size. `size` defaults to the latest tree head |
| `GET /ledger/proof/consistency?first=&second=` | A consistency proof between two tree heads, with both heads |
| `GET /ledger/alerts` | Problems found by the checker |
| `POST /ledger/check` | Run the checker now |
| `GET /ledger/public-keys` | Public keys of the log key. No sign-in |

Proofs are given only for the sizes of signed tree heads, so every proof ties to a signature. Each proof request reads the leaf hashes up to that size, so a proof costs time in proportion to the log size (fine for this project's scale).

## 5. The standalone verifier

`tools/verify_ledger.py` checks API output without the server code. It needs Python 3.11 and the `cryptography` package (Ed25519 only). It prints `OK ...` or `FAIL: reason` and exits 0 or 1 (2 for a file problem).

```
python tools/verify_ledger.py head --head head.json --keys keys.json
python tools/verify_ledger.py inclusion --proof proof.json --keys keys.json
python tools/verify_ledger.py consistency --proof consistency.json --keys keys.json
python tools/verify_ledger.py leaves --entries e0.json e500.json --head head.json --keys keys.json
python tools/verify_ledger.py export --file sth_2026-11-27.json
```

Save the API answers to files first (`head.json` from `/ledger/tree-head`, `keys.json` from `/ledger/public-keys`, and so on). `leaves` rebuilds the root from all entries from index 0 to the head's size and checks every entry signature. A changed proof, leaf, root, timestamp or signature fails (tests and real stack, `PROGRESS.md`).

## 6. Ordering: the settle window and late entries

Database ids can be committed out of order and can have gaps (a rolled-back insert uses up an id). So:

- The sequencer takes events with an id above the last sequenced one, in id order, that are older than the **settle window** (`PRAMAAN_LEDGER_SETTLE_SECONDS`, 5 seconds). It stops at the first event that is too new, so order is kept.
- If the checker later finds a committed event with an id **below** the last sequenced one and no leaf, it gives it the next index and marks the leaf `late`. A late entry is shown in the open (`late_entries` in the check result, a warning in the log). It is not treated as tampering. A row inserted by hand with a low id would also appear as a late entry; the leaf shows when it was added.

**Limit:** an event can still be edited in the seconds before it is sequenced (the settle window plus up to 10 seconds). After that its leaf pins it. A row deleted before it is sequenced leaves no trace in the log.

## 7. The checker

`app/ledger/checker.py`. It runs every 5 minutes in the worker (task `pramaan.ledger_check`, which first sequences late events) and on demand with `POST /ledger/check`. It rebuilds everything from the current rows and the public keys:

| Alert kind | What it means |
|---|---|
| `row_edited` | The leaf rebuilt from the current custody row differs from the logged leaf |
| `row_deleted` | A leaf's custody row is gone |
| `leaf_edited` | The stored leaf data does not hash to the stored leaf hash |
| `index_gap` | Leaf indices are not contiguous from 0 |
| `entry_signature_invalid` | An entry signature does not verify |
| `head_signature_invalid` | A tree head signature does not verify |
| `head_root_mismatch` | A tree head's root differs from the root rebuilt from the leaves |
| `head_inconsistent` | A tree head is not consistent with the one before it (consistency proof from the current leaves) |
| `leaves_missing` | A tree head claims more leaves than exist |
| `leaves_beyond_head` | There are more leaves than the latest tree head covers |

Each problem is written once to the append-only `ledger_alerts` table (kind, details, first seen), logged as an error (`ledger.alert`), returned by `POST /ledger/check` and shown by `GET /ledger/alerts` to Auditors. A repeat of the same problem is not written again (the fingerprint is unique). Details hold indices, event IDs and hashes, never document content. **Alerts stay after the cause is fixed**: the table is append-only, so a restored row does not erase the record that it was changed.

If the key service cannot be reached, signatures cannot be checked. The result says `complete: false` and no false alert is written.

The table `ledger_leaves` has no foreign key to `custody_events` on purpose. The log does not depend on the table it watches, and a deleted custody row is caught by the checker instead of being blocked by the database (the app role cannot delete it anyway).

## 8. Tables

All three are append-only for the app role (migration 0013 revokes UPDATE, DELETE and TRUNCATE, like migrations 0009 to 0012).

| Table | Holds |
|---|---|
| `ledger_leaves` | leaf index (contiguous), custody event id (unique), leaf data, leaf hash, entry signature, key name and version, `late`, time sequenced |
| `tree_heads` | tree size (unique), root hash, time, key name and version, signature |
| `ledger_alerts` | kind, fingerprint (unique), details, first seen |

## 9. Daily export

The task `pramaan.ledger_export` writes the latest signed tree head, with the public key version it needs, to `sth_YYYY-MM-DD.json` (UTC date) in `/exports/sth` in the worker. That folder is `./data/sth_exports` on the host (git-ignored). The file for a day is written once and never overwritten. The task runs every hour and writes only when today's file is missing, so a day with no tree head at midnight, or a worker that was down, still gets a file. The worker also tries once about 30 seconds after it starts.

**The Auditor copies these files off the machine** (a USB stick, another computer, a mail to themselves, or later a public git repository; none is set up here). On a Linux host, the folder must be writable by the container user (uid 10001).

Why it matters: a person with full database access and full OpenBao access could rewrite the whole log and sign a new tree head. The files kept outside are what catch that. Compare the newest tree head the system serves with a file the Auditor kept: if the system's log is the same history, `consistency` between the two sizes verifies. If it does not, the history was rewritten. Two signed heads of the same size with different roots cannot both come from one log (threat T19).

## 10. Scheduling

Celery beat runs **inside the worker** (`-B`), not as a separate process (D158). One container, no second scheduler to keep running, and the schedule is only set when `PRAMAAN_LEDGER_ENABLED` is true. Sequencer every 10 seconds, checker every 5 minutes, export every hour (once a day in effect). Stale scheduled runs expire so they do not pile up. A database advisory lock lets only one sequencer run at a time.

## 11. Limits, stated plainly

- **Insider with full access.** Someone with the database admin account and OpenBao access to the log key could rewrite the log and re-sign it. The log alone cannot stop that. The files the Auditor keeps outside the system can show it.
- **Settle window.** An event can be edited before it is sequenced (section 6).
- **Nothing proves the first entry.** The log shows that what was recorded did not change afterwards. It does not show that every real action was recorded.
- **Key compromise.** If the log key leaks, an attacker can sign. Rotation limits future damage; it does not undo earlier signatures.
- **Scale.** Each sequencer run and each proof request reads all leaf hashes. That is fine for a demo and a pilot, not for millions of entries (a compact range or a stored tree would fix it).
- **Time.** Tree head times come from the worker's clock. They are not an independent time proof (the intake seals have RFC 3161 time-stamps from a test TSA, Phase 19).
- **Not a public log.** There is no gossip between logs and no outside monitor.

## 12. Log inventory (ASVS V16.1.1)

| Layer | What is logged | Format and place | Who reads it | Kept |
|---|---|---|---|---|
| API and worker | Requests, errors, security control failures | JSON lines to the container output (`app/logs.py`) | The operator (`docker compose logs`) | As long as Docker keeps them; no log shipping (accepted gap, V16.4.3) |
| Application, in the database | Custody events: sign-in steps, refused access, uploads, views, verification, approvals, key rotations, seals, log reads | `custody_events`, append-only for the app role | Auditors (`GET /custody/events`) | Kept (no deletion by the app) |
| Transparency log | One entry per custody event, signed tree heads, alerts | `ledger_leaves`, `tree_heads`, `ledger_alerts` | Auditors (`/ledger/...`) and anyone with the exported heads and public keys | Kept |
| OpenBao | Every request to the key service | File audit device (`docker/openbao/pramaan.hcl`) | The operator | In the OpenBao data volume |
| Exports | Signed tree heads, daily | `./data/sth_exports/` | The Auditor | Kept by the Auditor off the machine |

Each custody event carries when (`occurred_at`), who (`actor_id`, role), where (`client_ip`, `request_id`) and what (event type, IDs, details). Logs go only to the places above.

## 13. How to try it

```
docker compose up -d --wait
# sign in as an Auditor, then:
GET  /api/ledger/tree-head
POST /api/ledger/check
python tools/verify_ledger.py export --file data/sth_exports/sth_<date>.json
```

The steps of the real-stack check, with the results, are in `PROGRESS.md` (Phase 20) and `TESTING_GUIDE.md`.
