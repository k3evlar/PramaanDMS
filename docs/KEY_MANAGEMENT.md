# Key management

Phase 18 deliverable. It describes:
- how Pramaan DMS creates, stores, uses, rotates and logs its cryptographic keys;
- what must be backed up;
- what changes for a real deployment.

The policy is designed in line with NIST SP 800-57 Part 1 (key management recommendations: key types, lifecycle, cryptoperiods). TODO: verify the revision cited in the report and the paper.

## 1. Summary

- **Every stored file is encrypted** with its own random 256-bit data key (AES-256-GCM) before it reaches storage. This covers originals, verify copies and cleaned page images.
- **Every database row with document content is encrypted the same way.** These rows are OCR text, extracted fields and fingerprint records.
- **Data keys are wrapped by one key-encryption key (KEK).** The KEK lives inside OpenBao and never leaves it.
- **No key is in `.env`, in docker-compose.yml or in the code.** The exception is the OpenBao bootstrap folder, which is git-ignored.
- **Rotating the KEK needs two people.**
- **Every key use is logged by OpenBao's audit log.** The app also keeps its own `key_usage` table for stored files: every wrap, unwrap, re-wrap and rotation. Key uses for encrypted database rows, and the reads of named secrets at start-up, are in OpenBao's audit log only.

## 2. Key hierarchy

```
OpenBao unseal key  (opens OpenBao's own master key at start)
  └── OpenBao master key  (protects everything OpenBao stores)
        ├── KEK "pramaan-kek"  (Transit, AES-256-GCM, not exportable)
        │     └── data keys: one per stored file and one per encrypted database row
        └── named secrets (KV store "pramaan-kv"): auth_secret, field_hmac, record_signing
```

## 3. Inventory

| Key or secret | Algorithm | Where it is kept | Who uses it | What it protects | Rotation |
|---|---|---|---|---|---|
| OpenBao unseal key | Shamir split, 1 share (dev) | `docker/secrets/openbao/bootstrap/unseal.key` (git-ignored) | `openbao-init` only | Opens OpenBao's master key at every start | Rekey with `bao operator rekey` (manual) |
| OpenBao root token | OpenBao token | `docker/secrets/openbao/bootstrap/root.token` (git-ignored) | `openbao-init` only | Setup: engines, policies, tokens | Production: revoke after setup (section 7) |
| KEK `pramaan-kek` | AES-256-GCM (Transit `aes256-gcm96`), not exportable | Inside OpenBao | API (wrap, unwrap, re-wrap, rotate), worker (wrap, unwrap) | Every data key | Two-person `key.rotate` request (section 5) |
| Data keys | AES-256-GCM, 256-bit, random per object or row | Only wrapped: `object_keys` table and the object's header, or inside the encrypted row | API and worker, in memory only | One stored file or one database row | Re-wrapped (not changed) when the KEK rotates |
| `auth_secret` | Key derived with SHA-256, AES-256-GCM | OpenBao KV | API | Users' stored TOTP secrets, sealed reset halves | Manual; changing it means every user sets up the authenticator app again |
| `field_hmac` | HMAC-SHA-256 | OpenBao KV | Worker | Field fingerprints (Phase 7); its key id (`hk1:...`) is stored with each verdict | Manual; old fingerprints stop matching, so originals would be re-read |
| `record_signing` | Ed25519 key derived from it | OpenBao KV | Worker | Signed fingerprint records v2 (Phase 15) | Manual for now; versioned signing keys come with sealing (Phase 19) |
| Model registry key | Ed25519 | Private key offline in `data/keys/` (git-ignored); public key in the repo | The ML owner, offline | The signed model registry (Phase 15) | New key pair and a re-signed registry (`ml/registry/sign.py`) |
| API and worker tokens | OpenBao periodic tokens, 32-day period | `docker/secrets/openbao/api/` and `.../worker/` (git-ignored), each mounted only by its own service | The API and the worker | Access to OpenBao under a least-privilege policy | Renewed by `openbao-init` at every start; reissued if lost |

Sign-in secrets (Argon2id password hashes, TOTP, backup codes, session tokens) are described in Phase 16 (D136 to D139, D143, D144). TLS keys come with Phase 22.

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
3. **TLS:** on OpenBao's listener (planned with Phase 22), `mlock` on, and OpenBao on its own host.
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
