# Key management

Phase 18 deliverable, extended in Phase 19 (seal signing key and the time-stamp authority). It describes:
- how Pramaan DMS creates, stores, uses, rotates and logs its cryptographic keys;
- what must be backed up;
- what changes for a real deployment.

The policy is designed in line with NIST SP 800-57 Part 1 (key management recommendations: key types, lifecycle, cryptoperiods). TODO: verify the revision cited in the report and the paper.

## 1. Summary

- **Every stored file is encrypted** with its own random 256-bit data key (AES-256-GCM) before it reaches storage. This covers originals, verify copies and cleaned page images.
- **Every database row with document content is encrypted the same way.** These rows are OCR text, extracted fields and fingerprint records.
- **Data keys are wrapped by one key-encryption key (KEK).** The KEK lives inside OpenBao and never leaves it.
- **No key is in `.env`, in docker-compose.yml or in the code.** The exception is the OpenBao bootstrap folder, which is git-ignored.
- **Rotating the KEK needs two people.** So does rotating the seal signing key.
- **Every new document version is signed** with the OpenBao key `pramaan-seal` (Ed25519, not exportable) and time-stamped (section 10).
- **Every key use is logged by OpenBao's audit log.** The app also keeps its own `key_usage` table for stored files: every wrap, unwrap, re-wrap and rotation. Key uses for encrypted database rows, and the reads of named secrets at start-up, are in OpenBao's audit log only.

## 2. Key hierarchy

```
OpenBao unseal key  (opens OpenBao's own master key at start)
  └── OpenBao master key  (protects everything OpenBao stores)
        ├── KEK "pramaan-kek"  (Transit, AES-256-GCM, not exportable)
        │     └── data keys: one per stored file and one per encrypted database row
        ├── seal key "pramaan-seal"  (Transit, Ed25519, not exportable)
        │     └── signs the intake record of every document version
        └── named secrets (KV store "pramaan-kv"): auth_secret, field_hmac, record_signing
```

## 3. Inventory

| Key or secret | Algorithm | Where it is kept | Who uses it | What it protects | Rotation |
|---|---|---|---|---|---|
| OpenBao unseal key | Shamir split, 1 share (dev) | `docker/secrets/openbao/bootstrap/unseal.key` (git-ignored) | `openbao-init` only | Opens OpenBao's master key at every start | Rekey with `bao operator rekey` (manual) |
| OpenBao root token | OpenBao token | `docker/secrets/openbao/bootstrap/root.token` (git-ignored) | `openbao-init` only | Setup: engines, policies, tokens | Production: revoke after setup (section 7) |
| KEK `pramaan-kek` | AES-256-GCM (Transit `aes256-gcm96`), not exportable | Inside OpenBao | API (wrap, unwrap, re-wrap, rotate), worker (wrap, unwrap) | Every data key | Two-person `key.rotate` request (section 5) |
| Seal key `pramaan-seal` | Ed25519 (Transit `ed25519`), not exportable | Inside OpenBao | API only (sign, read public keys, rotate). The worker has no access | Signatures on intake records (Phase 19) | Two-person `key.rotate` request with target `pramaan-seal`. A new version signs new seals; old versions stay, so old seals still verify |
| TSA key and certificate (local test TSA) | RSA 2048 leaf, RSA 3072 self-signed root, SHA-256 | `docker/secrets/tsa/server/` (git-ignored), mounted read-only into the `tsa` container only | The `tsa` container | Time-stamp tokens of the local test TSA. **Not a trusted authority** | Run `tools/setup_env.py --force` (new keys; new tokens only, old tokens keep verifying against the old certificate, so keep it) |
| TSA certificates (no key) | X.509 | `docker/secrets/tsa/public/` (git-ignored, no secret) | API, worker, and anyone who checks a token | Checking time-stamp tokens | Replaced with the TSA key |
| Data keys | AES-256-GCM, 256-bit, random per object or row | Only wrapped: `object_keys` table and the object's header, or inside the encrypted row | API and worker, in memory only | One stored file or one database row | Re-wrapped (not changed) when the KEK rotates |
| `auth_secret` | Key derived with SHA-256, AES-256-GCM | OpenBao KV | API | Users' stored TOTP secrets, sealed reset halves | Manual; changing it means every user sets up the authenticator app again |
| `field_hmac` | HMAC-SHA-256 | OpenBao KV | Worker | Field fingerprints (Phase 7); its key id (`hk1:...`) is stored with each verdict | Manual; old fingerprints stop matching, so originals would be re-read |
| `record_signing` | Ed25519 key derived from it | OpenBao KV | Worker | Signed fingerprint records v2 (Phase 15) | Manual for now. Kind F and kind LH2 fingerprint records are both signed with it (Phase 19) |
| Model registry key | Ed25519 | Private key offline in `data/keys/` (git-ignored); public key in the repo | The ML owner, offline | The signed model registry (Phase 15) | New key pair and a re-signed registry (`ml/registry/sign.py`) |
| API and worker tokens | OpenBao periodic tokens, 32-day period | `docker/secrets/openbao/api/` and `.../worker/` (git-ignored), each mounted only by its own service | The API and the worker | Access to OpenBao under a least-privilege policy | Renewed by `openbao-init` at every start; reissued if lost |

Sign-in secrets (Argon2id password hashes, TOTP, backup codes, session tokens) are described in Phase 16 (D136 to D139, D143, D144). The HTTPS certificate and key of the web server are in `docker/secrets/tls/` (git-ignored, mounted read-only into the frontend container only, D168); they are not in OpenBao.

Algorithms used: AES-256-GCM, SHA-256, HMAC-SHA-256, Ed25519 and Argon2id. All come from well-known libraries (`cryptography`, `argon2-cffi`) or from OpenBao Transit. No cipher is implemented in this project. Each encrypted object and row records its algorithm, KEK name and KEK version, so the algorithm can be changed later (crypto agility).

## 4. How a file is stored and read

1. **Store:**
   - A new 256-bit data key is drawn from the operating system's random source.
   - OpenBao wraps it with the KEK.
   - The file is encrypted with AES-256-GCM. The associated data names the file's storage location, so a file moved or swapped to another location does not open.
   - The stored object is `PRMENC1` + a one-line header (algorithm, nonce, KEK name and version, wrapped key) + the ciphertext. It is still write-once (Object Lock, compliance mode).
   - The wrapped key and the ciphertext's SHA-256 go into `object_keys`.
   - The database still records the SHA-256 of the file as received: that is the evidence hash.
2. **Read:**
   - The latest `object_keys` row gives the wrapped key, and OpenBao unwraps it.
   - The file is decrypted and its tag checked. A changed, swapped or truncated object is refused, never returned.
   - If OpenBao does not answer, nothing is read or stored (fail closed).
3. **Log:** every wrap and unwrap of a file's data key is a `key_usage` row (append-only) and an OpenBao audit log entry.

Database rows with document content use the same envelope, stored inside the JSON column as `{"_enc": "PRMENC1", "v": ...}`, with associated data naming the table (`app/crypto/dbfield.py`). Binding is per table, not per row: an encrypted value copied into another row of the same table still opens. Someone with direct write access to the database could do that, and the transparency log (Phase 20) is there to detect it. With encryption on, a plain value in one of these columns is refused, unless `PRAMAAN_ALLOW_PLAIN_CONTENT_ROWS` is set for rows written before Phase 18. The rows are:
- `ocr_results.record`;
- `field_maps.record`;
- `candidate_field_maps.record`;
- `fingerprints.record`.

## 5. Rotation

**The KEK:**
1. An Admin asks with a reason: `POST /approvals`, action `key.rotate`, target `pramaan-kek`.
2. A different Supervisor or Admin approves.
3. The Admin carries it out. Then:
   - OpenBao makes a new KEK version, and new files use it.
   - Every file's data key is re-wrapped under the new version by OpenBao. The data key never leaves OpenBao.
   - A new `object_keys` row is added, and the old row stays.
   - The custody event `key.rotated` and the `key_usage` rows record it.
4. Old KEK versions are kept for decryption only. Files are not rewritten, because they are write-once.

**Retiring an old KEK version** (OpenBao's `min_decryption_version`): only after every file's data key has been re-wrapped, which the rotation does. Database rows with content keep the KEK version they were written with, because a rotation does not re-wrap them. Retiring a version still used by such rows would make them unreadable, so in this version **old KEK versions are not retired**. Re-encrypting those rows is listed as future work.

**The seal key (Phase 19):** the same two-person request with target `pramaan-seal`. OpenBao makes a new key version; new seals use it. Nothing is re-signed. Each seal names the key version that signed it, and `GET /seal/public-keys` lists every version, so old seals still verify. Old versions of the seal key are never retired.

**Named secrets:** rotation is manual and has side effects (see the inventory).

## 6. Start-up, backup and recovery

**At every start,** the one-shot job `openbao-init` (`app/crypto/bootstrap.py`) runs first:
- It unseals OpenBao.
- It checks the KEK, the secrets and the audit log.
- It renews or issues the API's and the worker's tokens.

The API and the worker start only after it has finished successfully. Without OpenBao they do not start.

If OpenBao restarts on its own (a crash, or a laptop restart with Docker's restart policy), it comes back **sealed**, and the API and the worker cannot read or store files (fail closed). Run `docker compose up -d --wait` again: that re-runs `openbao-init`, which unseals it.

Encryption is switched on by `PRAMAAN_ENCRYPT_AT_REST=true`, which docker-compose.yml sets for the API and the worker. The setting is off by default only so that tests can look at stored bytes; a process started without it would write plaintext.

**What must be backed up.** If either of these is lost, every encrypted file and row becomes unreadable for good:
1. The OpenBao data, in the Docker volume `pramaan_baodata`. Use `bao operator raft snapshot save` for a consistent copy.
2. The unseal key, `docker/secrets/openbao/bootstrap/unseal.key`. Keep it apart from the data backup and off the laptop.

**Recovery:**

| Lost | Effect | Recovery |
|---|---|---|
| API or worker token | That service cannot reach OpenBao | Restart: `openbao-init` issues a new one |
| Root token | No new setup changes | `bao operator generate-root` with the unseal key |
| Unseal key, or the OpenBao volume | All encrypted evidence unreadable | None. This is why both are backed up (above) |
| Model registry private key (`data/keys/`) | Cannot sign a new registry | Make a new key pair and re-sign the registry; commit the new public key |
| Demo account passwords (`data/demo_accounts.txt`) | Cannot sign in as demo users | Two-person reset (Phase 17), or re-seed on a fresh database |

## 7. Production path (not built here)

This build is a demo on one laptop. A real deployment would change the following:

1. **Unseal:** several unseal key holders (for example 3 of 5 Shamir shares, held by different officers), or auto-unseal through a hardware security module or another key service. No single unseal key file.
2. **Root token:** revoke it after setup, and generate a new one only when needed, with the unseal key holders present.
3. **TLS:** on OpenBao's listener, `mlock` on, and OpenBao on its own host. In Phase 22 the browser side got HTTPS, but the hop from the API and the worker to OpenBao stays plain HTTP on the internal Docker network (accepted limit, D169). Add an internal certificate authority and a TLS listener before any shared deployment.
4. **Audit log:** sent to a separate log store that the OpenBao administrators cannot change.
5. **Backups:** scheduled raft snapshots, kept encrypted and off site, with a tested restore (Phase 28).
6. **Tokens:** shorter token periods, with a renewal job inside the services.

## 8. Files stored before Phase 18

`python -m app.crypto.migrate` (inside the api container):
1. It checks each old plaintext original against its database SHA-256. A mismatch is refused and reported.
2. It writes an encrypted, write-once copy under `<key>.enc`, and points the old reference at it.
3. It re-writes cleaned page images encrypted.

The old plaintext originals stay in storage until their 10-year lock ends, because they cannot be deleted. Database rows written before Phase 18 also stay plain where their table is append-only.

In this project the dev data was reset instead (owner decision, D148), so the stack holds no plaintext. The migration is tested in `tests/app/test_crypto_rotate_migrate.py`.

## 9. Checks

| Check | Where |
|---|---|
| Raw stored objects are unreadable; reads return the original; changed or swapped objects refused; key service down means fail closed | `tests/app/test_crypto.py`; real stack (`PROGRESS.md`, Phase 18) |
| Database dump has no document content | `tests/app/test_crypto_dbfield.py`; real stack dump |
| Rotation with no data loss (old version then retired for files) | `tests/app/test_crypto_rotate_migrate.py`; real stack |
| Token limits (worker cannot rotate or read the sign-in secret; API cannot read the field key) | Real OpenBao 2.7.1 (`PROGRESS.md`, Phase 18) |
| No keys in `.env` or compose | `tests/infra/test_compose.py`, `tests/infra/test_setup_env.py`; gitleaks in CI |
| Seals: valid seal verifies, one changed byte fails, token verifies against the TSA certificate, key rotation keeps old seals valid | `tests/app/test_seal.py`; real stack (`PROGRESS.md`, Phase 19) |
| Seal key is not exportable; the worker cannot sign, read or rotate it | Real OpenBao 2.7.1 (`PROGRESS.md`, Phase 19) |

## 10. Seals and the time-stamp authority

**What is signed.** At upload, the API builds one record per document version: document, version and case IDs, version number, the SHA-256 of the file, size, media type, uploader, upload time and the storage bucket, key and version. It holds no document content. The record is written as canonical JSON (sorted keys, no spaces, UTF-8) and signed through OpenBao Transit (`transit/sign/pramaan-seal`). The record, its SHA-256, the signature and the key version go into the append-only `seals` table in the same database transaction as the upload. If signing fails, the upload fails.

**Checking offline.** Anyone with the public key can check a seal. `GET /seal/public-keys` (no sign-in) lists the public key of every key version and the TSA certificate. `python tools/verify_seal.py` needs no server and no database: it checks the signature over the canonical record and, when given a token and a certificate, the time-stamp.

**Time-stamp.** The worker asks the TSA for an RFC 3161 token over the SHA-256 of the canonical record, checks the reply against the TSA certificate, and only then stores it (`seal_timestamps`). While the TSA is down the seal shows "timestamp pending" and the task retries (5 seconds, doubling, at most 5 minutes apart, about 5 hours in all). `python -m app.seal.requeue` queues any seal that is still pending.

**The default TSA is a local test TSA and not a trusted authority.** The back-end network has no internet (D73), so the stack runs its own small TSA (container `tsa`, OpenSSL does the cryptography). Its time-stamps show that a record existed at the time that container's clock gave. They do not come from an independent authority. Every place that shows one says "local test TSA, not a trusted authority". For a public TSA, use `docker/compose.freetsa.yml` (only the worker gets the internet). TODO: verify the FreeTSA address and certificates before relying on it.

**Key use is logged.** Each signing writes a `seal.created` custody event and a `key_usage` row (operation `sign`); OpenBao's audit log records the call. The two-person rotation writes `key.rotated`.

**Backup.** The OpenBao volume (`baodata`) holds `pramaan-seal`. Losing it makes new signing impossible, and old seals could no longer be checked unless the public keys were saved. Save the output of `GET /seal/public-keys` with each backup. The TSA key folder (`docker/secrets/tsa/`) is not needed to check old tokens, only the certificates are. Keep the certificates.

**Not covered.** The record proves what the system recorded at intake. It does not prove the file was original before upload. A local test TSA does not give independent proof of time.

## 11. The transparency log key (Phase 20)

`pramaan-ledger` is an Ed25519 Transit key (not exportable), made by `openbao-init`. It signs transparency log entries and tree heads (`docs/TRANSPARENCY_LOG.md`). Only the worker's token may sign with it (the sequencer runs there). The API's token may read the public keys and rotate it, and may not sign. Rotation is the two-person `key.rotate` action with target `pramaan-ledger`; old versions stay, so old entries and tree heads still verify. `GET /ledger/public-keys` (no sign-in) lists every version. The worker's token may also create, update and read the KV path `pramaan-kv/data/ledger_checkpoint`, where it keeps the log checkpoint (size, root, last event id, signature) so a log cut short in the database is caught; the API's token has no access to it (D179, `docs/TRANSPARENCY_LOG.md` section 7a). **Backup:** save the OpenBao volume, and keep the exported tree head files (`data/sth_exports`, including `heads.jsonl`) and the public keys off the machine.
