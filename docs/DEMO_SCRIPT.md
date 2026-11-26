# Demo script: upload, then verify a phone photo (Phase 9)

This is the working-demo milestone: a document is uploaded in the browser, a printed copy with
one changed date is photographed on a phone, and the result names the change and boxes it on
both pages. It takes about 10 minutes. Every document used is synthetic (FIR-Tamper dataset,
no real persons).

The result is an aid to investigation, not a legal ruling. Show it that way.

## Before you start (once)

1. **Start the stack** and make the demo accounts (once; Phase 16):

   ```
   docker compose up -d --build --wait
   docker compose exec -T api python -m app.auth.cli seed-demo > data/demo_accounts.txt
   ```

   Add each account's TOTP secret from `data/demo_accounts.txt` to an authenticator app on the
   presenter's phone, and keep the passwords in a password manager. Sign in with user name,
   password and the 6-digit code. Two-factor sign-in stays on for demos (D136).

2. **For the phone**, find the laptop's Wi-Fi address (`ipconfig`, "IPv4 Address" of the Wi-Fi
   adapter) and start the phone overlay. Read the warning at the top of
   `docker/compose.phone.yml` first: anyone on the same Wi-Fi can use the app while it runs.

   ```
   .venv\Scripts\python tools\setup_env.py --lan-ip 192.168.1.33   # once: adds the address to the certificate
   $env:PRAMAAN_LAN_IP = "192.168.1.33"     # PowerShell; use your own address
   docker compose -f docker-compose.yml -f docker/compose.phone.yml up -d --wait
   ```

   The phone opens `https://<that address>:8443` and shows a certificate warning (the certificate is self-signed): accept it for the demo. If Windows asks, allow Docker on private
   networks only.

3. **Print the changed copy**: `dataset_v3/tampered/FIR-0038/FIR-0038-ce452679d8.pdf`, both
   pages, A4, at 100% scale (no "fit to page"). In this version the date of report on page 1
   reads 09-10-2025; the stored original reads 08-10-2025. If the dataset files are missing,
   rebuild them as in `dataset_v3/README.md` ("Rebuild").

4. **Start recording** (see the last section).

## The demo

| Step | Where | Do | You should see |
|---|---|---|---|
| 1 | Laptop, `https://127.0.0.1:8443` | Sign in as **USR-IO-4491** (Investigating Officer): password, then the code from the app | The case list |
| 2 | Laptop | **Cases**, create a case, for example "Demo: theft at Hospital Road" | The new case page |
| 3 | Laptop | **Upload**: type FIR, file `dataset_v3/base_docs/FIR-0038.pdf` | Stored write-once (COMPLIANCE lock), SHA-256 shown; then reading starts |
| 4 | Laptop | Wait for "Read" on the document page | About 30 critical fields, each boxed on the page preview |
| 5 | Laptop | **Verify a copy**, choose the same `FIR-0038.pdf` | **Identical** in under a second (same SHA-256) |
| 6 | Phone, `https://<address>:8443` | Sign in as **USR-IO-4491** (password and code), open **Verify Document**, choose the case and FIR-0038 | The copy form |
| 7 | Phone | **Take a photo of a page** for page 1, then again for page 2 | "Page 1" and "Page 2" in the file list |
| 8 | Phone | **Check the copy** | "Reading the copy" for about 20 to 30 seconds |
| 9 | Phone | Read the result | **Tampered (Major)**. What differs: Date of report, original 08-10-2025, copy 09-10-2025, with a red box on both pages. Tap the row or the box |
| 10 | Phone | **Run again** | "Same result as the first run" |
| 11 | Laptop | Open the document page again | "Copies checked" lists the Identical and the Tampered checks |

Optional: upload `dataset_v3/tampered/FIR-0038/FIR-0038-e17ec3e8db.pdf` (a victim name blacked
out) on the Verify page. The result is **Not supported** with the fixed message, and the found
redaction box is outlined on the copy.

## Taking the photos

- Lay the page flat in even light, with no shadow from the phone.
- Hold the phone straight above the page, with all four edges in view and the page filling most
  of the frame.
- Photograph both pages, in order. A missing page is reported as a page count change.

## If the result is not Tampered

Report what the screen shows; do not edit or rerun until it looks right. Known limits of this
version (`docs/VERIFY_RESULTS.md`):

- **Inconclusive**: a field could not be read clearly enough. The list says which field and
  why. On the synthetic val photos, about half of honest photo copies came out Inconclusive. A
  flatter, sharper photo usually helps; say that it was retaken.
- **A different field is listed as changed**: an OCR misread with high confidence. On val, 13% of
  honest photo copies showed one. Phases 10, 13 and 15 work on this.
- Real phone photos were not part of the Phase 8 measurement (only simulated photos); Phase 10
  adds a real capture set.

## Recording

- **Laptop**: Windows Game Bar (`Win + Alt + R` starts and stops recording of the active window)
  or Snipping Tool (`Win + Shift + R`, then choose the browser area).
- **Phone**: the phone's built-in screen recorder, or film the phone with the laptop camera.
- Save the files in `demo_recordings/` at the repository root, for example
  `demo_recordings/phase09-demo-laptop.mp4` and `phase09-demo-phone.mp4`. The folder is not
  committed (videos are large); its file names, lengths and SHA-256 values are listed in
  `PROGRESS.md`. To get a SHA-256: `certutil -hashfile demo_recordings\phase09-demo-laptop.mp4 SHA256`.

## Afterwards

Stop publishing on the Wi-Fi address:

```
docker compose up -d --wait
```

This restarts the frontend with the 127.0.0.1 port only. The demo case and its stored files
stay in the dev stack (write-once storage cannot be deleted before its lock ends).
