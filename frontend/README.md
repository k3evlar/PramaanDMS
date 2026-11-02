# Pramaan DMS

Frontend for a document sealing and tamper-verification system for police stations and courts.
An investigating officer seals an original record (FIR, seizure memo, lab report). Anyone holding a
copy can later verify it against the sealed original and see whether it is **identical**,
**equivalent** (same content, different formatting), **materially altered**, or **inconclusive**.

Every action is appended to a hash-chained audit ledger that can be re-verified in the browser.

> Verification results are an automated aid to investigation under BSA §63 (formerly IEA §65B),
> not a judicial finding.

This build has no backend. A mock API persists to `localStorage` and is shaped so a real server can replace it.

## Running it

Requires Node 20+.

```sh
npm install
npm run dev        # http://localhost:5173
npm run build      # type-check + production build into dist/
npm run preview    # serve the production build
npm test           # Vitest + React Testing Library
npm run lint       # ESLint (typescript-eslint, react-hooks, jsx-a11y), zero warnings
```

Open the app, pick a role on `/login`, and switch roles at any time from the menu at the top right.
**Settings → Demo tools** can reset the demo data or deliberately tamper with a ledger entry.

### Demo walkthrough

1. Sign in as **Investigating Officer**.
2. **Upload & Seal** → choose `public/fixtures/FIR_214_2026_original.txt` → Continue → Proceed to review → tick the certification → **Seal document**.
   The fixture is already sealed in the seed data, so the wizard shows a notice. Sealing it again still creates a separate record.
3. Switch to **Court Clerk** → **Verify a copy** from the receipt → choose `FIR_214_2026_court_copy_altered.txt` → **Run verification**.
   The verdict is *Materially altered*, with "Date shifted +2 days" on the incident date.
4. Verify again with `FIR_214_2026_reformatted.txt`. The verdict is *Equivalent*.
5. Switch to **Auditor** → **Audit log** → **Run chain integrity check**, which passes.
   Then **Settings → Demo: tamper with a ledger entry** → back to the audit log → run the check again. It fails at the edited entry.

Screenshots of each step are in [`docs/screenshots/`](docs/screenshots).

## Architecture

```
src/
  main.tsx, router.tsx     createBrowserRouter; pages are lazy-loaded; /dev/components exists only in dev builds
  styles/theme.css         Tailwind v4 @theme tokens, type scale, focus ring, reduced-motion and print rules
  types/                   domain types (cases, sealed documents, verifications, ledger entries, …)
  lib/                     pure logic, no React
    hash.ts, hashWorker.ts   SHA-256 via Web Crypto; files > 20 MB hashed in a Web Worker with progress
    ledger.ts                canonical JSON, entry hashing, chain building and verification
    parseFields.ts           "Key: Value" extraction from .txt; key/value normalisation; critical fields
    verify.ts                the verdict function (see below)
    diff.ts                  LCS line diff with inline changed segments (CompareViewer)
    mockOcr.ts               deterministic mock OCR fields for PDFs and images
    csv.ts, format.ts        CSV export (RFC 4180, formula-injection safe); IST date/number formatting
  mocks/seed.ts            the one seed dataset, built from the real fixtures through lib/
  store/                   zustand: sessionStore (user, role, permissions), dbStore (mock database, persisted)
  api/                     async mock API: the only layer that touches dbStore
  components/ui/           design-system primitives
  components/domain/       VerdictBanner, VerdictBadge, HashDisplay, CompareViewer, FieldMatrix, Stepper, …
  components/layout/       Sidebar, TopBar, RoleGuard
  layouts/AppShell.tsx     sidebar + top bar + <Outlet/>, sign-in gate, command palette, toasts
  pages/                   one folder per route
```

### Verdict logic (`lib/verify.ts`)

1. If SHA-256(submitted) equals the sealed hash, the verdict is **IDENTICAL**.
2. Otherwise, fields are extracted from the submitted file. Only `.txt` `Key: Value` files can be parsed. Anything else is **INCONCLUSIVE**.
3. Both field sets are normalized: values trimmed, whitespace collapsed, keys case-folded.
   - If every field matches, the verdict is **EQUIVALENT**. The differences that normalization removed are listed (key casing, whitespace, line order, line endings).
   - If any field changed, or a field was added or removed, the verdict is **MATERIALLY_ALTERED**. Each change gets a readable delta ("Date shifted +2 days", "Removed BNS 317(2)").
   - The first differing byte offset is computed from the real bytes.
4. Changes to the critical fields (`incident_datetime`, `fir_number`, `penal_sections`, `accused`, `complainant`) are listed first.

The function is pure: callers pass in both hashes. Tests in `src/lib/lib.test.ts` cover the three fixtures, a binary file, and removed fields.

### Audit ledger (`lib/ledger.ts`)

- `entryHash = SHA-256(prevHash + canonicalJSON(entry without entryHash))`. The first entry's `prevHash` is 64 zeros.
- Canonical JSON sorts object keys recursively.
- Appends are serialised (`api/client.ts`) so concurrent writes cannot fork the chain.
- `verifyChain` recomputes every hash and link. It reports the number of entries checked and the head hash, or the first broken `seq` and the reason.
- The UI says "Ledger entry #N" and "head hash"; there are no blocks or blockchain terms.

### Seed data

`mocks/seed.ts` runs on first load. It fetches the fixtures, hashes them for real, and builds one consistent story:

- 4 cases
- 10 sealed documents, including the FIR 214 original sealed on 12/08/2026 at 22:10 IST
- 18 verifications. Each one is run through `verifyDocument`, so their verdicts are genuine. One is the MATERIALLY_ALTERED court copy.
- Access requests, 2 of them pending
- About 40 ledger entries in the last 30 days, built through `ledger.ts`

The other documents' text is generated in the seed file. Every count, percentage, hash and offset shown in the UI is computed from this store.

## Replacing the mock API with a real backend

Pages only import from `src/api/*`. Every function there is `async` and returns plain domain objects, so the swap is local to that folder:

1. Reimplement each function in `src/api/*.ts` (`listCases`, `getCase`, `sealDocument`, `runVerification`, `listAuditEntries`, `runIntegrityCheck`, …) as a `fetch` to your server, keeping the signatures.
2. Map HTTP errors to `ApiError(message, status)` from `api/client.ts`. Pages already treat 403 and 404 specially (`isForbidden` and `isNotFound` in `api/useApi.ts`).
3. Move these to the server:
   - permission checks (`api/access-control.ts`)
   - ledger appends and `verifyChain`
   - `verifyDocument`
   
   The browser should still compute the submitted file's SHA-256, so the file never has to be trusted to the client, but the server must recompute it.
4. Delete `store/dbStore.ts`, `mocks/seed.ts`, and the latency helper.
5. `useApi` re-runs on database writes via `useDbRevision()`. Replace that with your cache invalidation, for example a query library or a websocket event.
6. Replace `/login` and `store/sessionStore.ts` with real authentication. The role still drives `hasPermission`.

## Roles

| Permission | IO | SHO | Court Clerk | Forensic Analyst | Auditor |
|---|:-:|:-:|:-:|:-:|:-:|
| View cases (IO: own and granted; SHO: all) | ✓ | ✓ | | | |
| Upload & seal | ✓ | ✓ | | | |
| Run verifications | ✓ | ✓ | ✓ | ✓ | |
| View verification results | ✓ | ✓ | ✓ | ✓ | ✓ (read-only) |
| Request case access | ✓ | ✓ | | | |
| Approve / deny access | | ✓ | | | |
| Investigation tools | | | | ✓ | |
| Audit log and integrity check | | | | ✓ | ✓ |
| Export audit CSV | | | | | ✓ |
| Reports | | | | | ✓ |

The matrix lives in `store/sessionStore.ts` (`ROLE_PERMISSIONS`). Navigation items and actions a role cannot use are hidden. Opening a forbidden route directly shows a 403 page, and the API rejects the call as well.

## Accessibility

Target: WCAG 2.2 AA.

- **Landmarks:** `header`, `nav` and `main`, a skip link, and one `h1` per page.
- **Navigation:** `aria-current="page"` on the active nav item; the sidebar collapses to an icon rail with tooltips at 768–1279px.
- **Keyboard:**
  - All controls are real buttons or links.
  - Modals, drawers and the mobile nav trap focus, close on Esc, and return focus to the trigger.
  - Tabs, the role menu and the command palette follow the WAI-ARIA keyboard patterns.
- **Verdicts:** always shown with an icon plus text, never colour alone, and announced through `aria-live`.
- **Tables:** `caption`, `th scope` and `aria-sort`. Below 768px they become stacked cards, and the audit log becomes a timeline.
- **Motion and text:** `prefers-reduced-motion` disables animation. No text is smaller than 11px, and scrollbars are never hidden.
- **Checked automatically** across every route, at 1440, 1024 and 390px:
  - one `h1` per page
  - no unnamed controls
  - no unlabeled inputs
  - no images without alt
  - no `href="#"`
  - no text under 11px
  - no horizontal page scroll

### Contrast adjustments to the spec colours

Measured against WCAG AA (4.5:1 for normal text):

| Pair | Spec | Ratio | Change |
|---|---|---|---|
| Identical text on `#EAF5ED` | `#1E8E4E` | 3.73 ✗ | Text uses `identical-text` **`#146838`** (6.12). `#1E8E4E` kept for borders, dots and icons. |
| Inconclusive text on `#FEF6E9` | `#B7791F` | 3.39 ✗ | Text uses `inconclusive-text` **`#8C5300`** (5.84). `#B7791F` kept for borders, dots and icons. |
| Equivalent text on `#EBF3FA` | `#2B6CB0` | 4.83 ✓ | none |
| Altered text on `#FDECEB` | `#C62828` | 4.92 ✓ | none |
| Muted text on white | `#7B8794` | 3.66 ✗ | Used only for disabled controls and decorative separators. Informational text uses `text-secondary` `#5B6776` (5.76 on white, 5.41 on canvas). |
| Teal on white | `#13828A` | 4.58 ✓ | none |

## Decisions

- **Re-sealing an identical file** is allowed, with a notice naming the existing sealed document. The walkthrough re-seals the seeded FIR 214 original.
- **Fields parsed from `.txt` are read-only** in the wizard: they are the sealed text, so editing them would contradict the hash. Only mock-OCR fields (PDFs and images) can be edited. Fields below the OCR threshold (Settings, default 90%) are amber and must be edited or explicitly confirmed.
- **Hashing progress** for files over 20 MB tracks the worker's chunked read. Web Crypto has no incremental digest, so the final digest step is reported as a single jump to 100%.
- **The Auditor can open verification results** (read-only) so audit entries and reports link to them. The spec gives the Auditor read-only access to audit and reports.
- **An approved access request** lets that IO open the case.
- **The SHO sees every case.** The IO sees assigned cases plus approved requests.
- **Integrity checks are logged.** Each check appends an `INTEGRITY_CHECK` entry. A check after tampering still appends correctly, because it links to the stored head.
- **The tamper demo** rewrites the details of the seeded MATERIALLY_ALTERED verification entry to say IDENTICAL, without re-hashing. It models someone trying to change a recorded verdict.
- **"Download report" and "Download receipt"** use the browser's print dialog with a print stylesheet (save as PDF). The audit CSV export is a real file download.
- **Verify page shortcuts:** it offers buttons that load the three demo fixtures, so the walkthrough works without the file picker.
- **Dates** are stored as ISO-8601 with an explicit `+05:30` offset and always displayed in IST.
