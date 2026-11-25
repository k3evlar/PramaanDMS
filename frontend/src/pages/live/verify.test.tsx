import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import type { Role } from '../../types';
import { useSessionStore } from '../../store/sessionStore';
import type { ChangeItem, LiveVerification, VerdictRecord } from '../../api/live';
import { boxStyle, turnBox, turnedSize } from '../../lib/orient';
import { filesProblem, LiveVerifyPage } from './LiveVerifyPage';
import { LiveVerificationPage, whyUnsure } from './LiveVerificationPage';
import { LiveDocumentPage } from './LiveDocumentPage';

// ---- a tiny fake backend (as in live.test.tsx), with image headers ---------------------

type Reply = { status?: number; body?: unknown; image?: { orientation?: number } };
type Handler = (init: RequestInit & { url: string }) => Reply;
let routes: Record<string, Handler> = {};
let calls: Array<{ method: string; url: string; body: unknown }> = [];

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
}

beforeEach(() => {
  routes = {};
  calls = [];
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET';
    calls.push({ method, url, body: init.body });
    const h = routes[`${method} ${url}`];
    if (!h) return json(404, { error: 'not_found', message: `No fake route for ${method} ${url}` });
    const r = h({ ...init, url });
    if (r.image) {
      return new Response(new Blob(['png']), {
        status: 200,
        headers: { 'Content-Type': 'image/png', 'X-Pramaan-Orientation': String(r.image.orientation ?? 1) },
      });
    }
    return json(r.status ?? 200, r.body);
  }));
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:page', revokeObjectURL: () => undefined }));
});

afterEach(() => vi.unstubAllGlobals());

function renderAt(path: string, pattern: string, element: React.ReactNode, role: Role = 'IO') {
  useSessionStore.getState().signIn(role);
  const router = createMemoryRouter(
    [
      { path: pattern, element },
      { path: '/verify/:verificationId', element: <p>Result page</p> },
      { path: '*', element: <p>Elsewhere</p> },
    ],
    { initialEntries: [path] }
  );
  render(<RouterProvider router={router} />);
  return router;
}

const VERSION = {
  id: 'v1', version_no: 1, sha256: 'a'.repeat(64), size_bytes: 120_000, media_type: 'application/pdf', page_count: 2,
  original_name: 'fir.pdf', reason: null, uploaded_by: 'USR-IO-4491', uploaded_at: '2026-10-29T10:05:00Z',
  lock_mode: 'COMPLIANCE', retain_until: '2036-10-29T10:05:00Z',
};
const DOC = { id: 'd1', case_id: 'c1', doc_type: 'FIR', title: 'FIR 142/2026', created_by: 'USR-IO-4491', created_at: '2026-10-29T10:05:00Z', versions: [VERSION] };

const where = (page: number, conf = 0.97, box: [number, number, number, number] = [100, 200, 400, 240]) => ({
  page, boxes: [[page, ...box] as [number, number, number, number, number]], conf, parsed: true, flags: [],
});

function record(over: Partial<VerdictRecord> = {}): VerdictRecord {
  return {
    schema_version: '1', verdict: 'Equivalent', severity: 'None', rule: 'fields_v1', changes: [], could_not_verify: [],
    redaction: { declared: false, boxes: [] },
    original: { version_no: 1, sha256: 'a'.repeat(64), page_count: 2, pages: [{ page: 1, width: 2480, height: 3508 }, { page: 2, width: 2480, height: 3508 }] },
    candidate: { sha256: 'b'.repeat(64), page_count: 2, pages: [{ page: 1, width: 3000, height: 4000 }, { page: 2, width: 3000, height: 4000 }], low_quality_pages: [] },
    thresholds: { min_conf: 0.8 }, versions: { app: '0.9.0', verify_rules: '1', git_commit: 'abc123' }, ms: 6200,
    ...over,
  };
}

function verification(rec: VerdictRecord | null, over: Partial<LiveVerification> = {}): LiveVerification {
  return {
    verification_id: 'ver1', document_id: 'd1', version_no: 1, status: rec ? 'done' : 'queued', candidate_sha256: 'b'.repeat(64),
    page_count: 2, files: 2, declared_redacted: false, created_by: 'USR-IO-4491', created_at: '2026-11-03T09:00:00Z', errors: [],
    message: null,
    verdict: rec ? { verdict_id: 'vd1', verdict: rec.verdict, severity: rec.severity, created_at: '2026-11-03T09:00:10Z', created_by: 'USR-IO-4491', rerun_of: null, record: rec } : null,
    reruns: [],
    ...over,
  };
}

const FIR_CHANGE: ChangeItem = { kind: 'field_changed', key: 'fir_number', major: true, detail: null, original: [where(1)], candidate: [where(1)] };

function serveResult(v: LiveVerification, values?: unknown) {
  routes['GET /api/verifications/ver1'] = () => ({ body: v });
  routes['GET /api/documents/d1'] = () => ({ body: DOC });
  routes['GET /api/verifications/ver1/values'] = () => ({ body: values ?? { verification_id: 'ver1', available: false, changes: [], could_not_verify: [] } });
  for (const p of [1, 2]) {
    routes[`GET /api/documents/d1/versions/1/pages/${p}`] = () => ({ image: {} });
    routes[`GET /api/verifications/ver1/pages/${p}`] = () => ({ image: { orientation: 6 } });
  }
}

// ---- pure helpers ------------------------------------------------------------------------

describe('EXIF box turning', () => {
  // The same marked point as the Pillow check: (7, 5) on a 40 x 30 page (pixel centres).
  const at = (o: number) => turnBox({ x0: 7, y0: 5, x1: 8, y1: 6 }, 40, 30, o);
  it('matches Pillow exif_transpose for all eight orientations', () => {
    const want: Record<number, [number, number]> = { 1: [7, 5], 2: [32, 5], 3: [32, 24], 4: [7, 24], 5: [5, 7], 6: [24, 7], 7: [24, 32], 8: [5, 32] };
    for (const [o, [x, y]] of Object.entries(want)) {
      const r = at(Number(o));
      expect([r.x0, r.y0]).toEqual([x, y]);
      expect([r.x1 - r.x0, r.y1 - r.y0]).toEqual([1, 1]);
    }
  });

  it('swaps the page size for the turning orientations only', () => {
    expect(turnedSize(40, 30, 1)).toEqual({ width: 40, height: 30 });
    expect(turnedSize(40, 30, 3)).toEqual({ width: 40, height: 30 });
    expect(turnedSize(40, 30, 6)).toEqual({ width: 30, height: 40 });
  });

  it('gives CSS shares of the turned page', () => {
    expect(boxStyle({ x0: 0, y0: 0, x1: 20, y1: 15 }, 40, 30, 1)).toEqual({ left: '0%', top: '0%', width: '50%', height: '50%' });
    // turned a quarter: the top-left quarter of the stored page lands top-right
    expect(boxStyle({ x0: 0, y0: 0, x1: 20, y1: 15 }, 40, 30, 6)).toEqual({ left: '50%', top: '0%', width: '50%', height: '50%' });
  });
});

describe('file rules before sending', () => {
  const f = (name: string, type: string) => new File(['x'], name, { type });
  it('accepts one document file or several photos, and explains anything else', () => {
    expect(filesProblem([])).toMatch(/Choose the copy/);
    expect(filesProblem([f('copy.pdf', 'application/pdf')])).toBeNull();
    expect(filesProblem([f('p1.jpg', 'image/jpeg'), f('p2.png', 'image/png')])).toBeNull();
    expect(filesProblem([f('copy.pdf', 'application/pdf'), f('p2.jpg', 'image/jpeg')])).toMatch(/one PDF or TIFF on its own/);
    expect(filesProblem(Array.from({ length: 31 }, (_, i) => f(`p${i}.jpg`, 'image/jpeg')))).toMatch(/At most 30/);
  });
});

describe('why an item could not be verified', () => {
  it('names the reason in plain words', () => {
    expect(whyUnsure({ ...FIR_CHANGE, candidate: [where(1, 0.42)] }, 0.8)).toBe('Read with low confidence (42%, needs 80%).');
    expect(whyUnsure({ ...FIR_CHANGE, candidate: [{ ...where(1), parsed: false }] }, 0.8)).toMatch(/not in a known format/);
    expect(whyUnsure({ ...FIR_CHANGE, kind: 'field_removed', candidate: [] }, 0.8)).toMatch(/label was found on one side only/);
    expect(whyUnsure({ ...FIR_CHANGE, key: 'narrative', detail: 'narrative not found' }, 0.8)).toMatch(/narrative was not found/);
  });
});

// ---- the verify form ------------------------------------------------------------------------

describe('verify a copy', () => {
  it('sends photos in page order with the redaction answer, then opens the result', async () => {
    routes['GET /api/documents/d1'] = () => ({ body: DOC });
    routes['POST /api/documents/d1/versions/1/verify'] = () => ({ status: 202, body: verification(null) });
    const router = renderAt('/verify?document=d1', '/verify', <LiveVerifyPage />);
    const user = userEvent.setup();
    expect(await screen.findByRole('link', { name: 'FIR 142/2026' })).toBeInTheDocument();
    const photos = [new File(['a'], 'page1.jpg', { type: 'image/jpeg' }), new File(['b'], 'page2.jpg', { type: 'image/jpeg' })];
    await user.upload(screen.getByLabelText('Take a photo of a page', { selector: 'input' }), photos[0]);
    await user.upload(screen.getByLabelText('Take a photo of a page', { selector: 'input' }), photos[1]);
    const list = screen.getByRole('list', { name: 'Files to send' });
    expect(within(list).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      expect.stringContaining('Page 1page1.jpg'), expect.stringContaining('Page 2page2.jpg'),
    ]);
    await user.click(screen.getByRole('button', { name: 'Check the copy' }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/verify/ver1'));
    const form = calls.find((c) => c.method === 'POST')!.body as FormData;
    expect((form.getAll('files') as File[]).map((x) => x.name)).toEqual(['page1.jpg', 'page2.jpg']);
    expect(form.get('redacted')).toBe('false');
  });

  it('keeps the chosen files when the browser empties the file list as the input is cleared (Chrome)', async () => {
    // Chrome empties input.files when the input's value is reset. The form resets it right after a
    // pick (so the same file can be chosen again), so it must copy the files at once: React may run
    // the state update later, when other updates are pending (two picks in a row here).
    routes['GET /api/documents/d1'] = () => ({ body: DOC });
    renderAt('/verify?document=d1', '/verify', <LiveVerifyPage />);
    await screen.findByRole('link', { name: 'FIR 142/2026' });
    const input = screen.getByLabelText('Choose files', { selector: 'input' }) as HTMLInputElement;
    let live: File[] = [new File(['a'], 'page1.jpg', { type: 'image/jpeg' })];
    Object.defineProperty(input, 'files', { configurable: true, get: () => live });
    Object.defineProperty(input, 'value', { configurable: true, get: () => '', set: () => { live.length = 0; } });
    act(() => {
      fireEvent.change(input);
      live = [new File(['b'], 'page2.jpg', { type: 'image/jpeg' })];
      fireEvent.change(input);
    });
    const list = await screen.findByRole('list', { name: 'Files to send' });
    expect(within(list).getAllByRole('listitem').map((li) => li.textContent)).toEqual([
      expect.stringContaining('page1.jpg'), expect.stringContaining('page2.jpg'),
    ]);
  });

  it('stops a mixed set before sending and shows the server refusal in plain words', async () => {
    routes['GET /api/documents/d1'] = () => ({ body: DOC });
    routes['POST /api/documents/d1/versions/1/verify'] = () => ({ status: 409, body: { error: 'original_not_read', message: 'The stored original has not been read yet.' } });
    renderAt('/verify?document=d1', '/verify', <LiveVerifyPage />);
    const user = userEvent.setup();
    await screen.findByRole('link', { name: 'FIR 142/2026' });
    const input = screen.getByLabelText('Choose files', { selector: 'input' });
    await user.upload(input, [new File(['a'], 'copy.pdf', { type: 'application/pdf' }), new File(['b'], 'p.jpg', { type: 'image/jpeg' })]);
    await user.click(screen.getByRole('button', { name: 'Check the copy' }));
    expect(screen.getByRole('alert')).toHaveTextContent('one PDF or TIFF on its own');
    expect(calls.some((c) => c.method === 'POST')).toBe(false);
    await user.click(screen.getByRole('button', { name: 'Remove p.jpg' }));
    await user.click(screen.getByRole('button', { name: 'Check the copy' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The stored original has not been read yet.');
  });

  it('lets the user pick the case and document first', async () => {
    routes['GET /api/cases'] = () => ({ body: [{ id: 'c1', case_number: 'PRM-2026-1A2B3C4D', title: 'Theft at Hill Road', created_at: '2026-10-29T10:00:00Z', your_role: 'IO' }] });
    routes['GET /api/cases/c1/documents'] = () => ({ body: [DOC] });
    routes['GET /api/documents/d1'] = () => ({ body: DOC });
    renderAt('/verify', '/verify', <LiveVerifyPage />);
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText('Case'), 'c1');
    await user.click(await screen.findByRole('button', { name: /FIR 142\/2026/ }));
    expect(await screen.findByRole('button', { name: 'Check the copy' })).toBeInTheDocument();
  });
});

// ---- the result and the change view -------------------------------------------------------

describe('verification result', () => {
  it('shows a Tampered result with the field, old and new text, and boxes on both pages', async () => {
    const rec = record({ verdict: 'Tampered', severity: 'Major', changes: [FIR_CHANGE] });
    serveResult(verification(rec), {
      verification_id: 'ver1', available: true, changes: [{ original: ['0142/2026'], candidate: ['0143/2026'] }], could_not_verify: [],
    });
    renderAt('/verify/ver1', '/verify/:verificationId', <LiveVerificationPage />);
    expect(await screen.findByRole('heading', { name: 'Tampered (Major)' })).toBeInTheDocument();
    expect(screen.getByText(/not a legal ruling/)).toBeInTheDocument();
    const list = screen.getByRole('heading', { name: 'What differs' }).parentElement!;
    expect(within(list).getByText('FIR number')).toBeInTheDocument();
    expect(within(list).getByText('Major change')).toBeInTheDocument();
    expect(await within(list).findByText('0142/2026')).toBeInTheDocument();
    expect(within(list).getByText('0143/2026')).toBeInTheDocument();
    // one box on the original's page 1 and one on the copy's page 1
    await waitFor(() => expect(screen.getAllByRole('button', { name: 'FIR number: changed' })).toHaveLength(2));
    expect(calls.map((c) => c.url)).toEqual(expect.arrayContaining(['/api/documents/d1/versions/1/pages/1', '/api/verifications/ver1/pages/1']));
  });

  it('draws a box on a turned phone photo where the turned page has it', async () => {
    serveResult(verification(record({ verdict: 'Tampered', severity: 'Major', changes: [{ ...FIR_CHANGE, candidate: [where(1, 0.97, [0, 0, 1500, 2000])] }] })));
    renderAt('/verify/ver1', '/verify/:verificationId', <LiveVerificationPage />);
    await waitFor(() => expect(screen.getAllByRole('button', { name: 'FIR number: changed' })).toHaveLength(2));
    const copyBox = screen.getAllByRole('button', { name: 'FIR number: changed' })[1];
    // stored 3000 x 4000, shown turned (EXIF 6): the stored top-left quarter is now top-right
    expect(copyBox.style.left).toBe('50%');
    expect(copyBox.style.top).toBe('0%');
  });

  it('lists what could not be verified, and why, for an Inconclusive result', async () => {
    serveResult(verification(record({ verdict: 'Inconclusive', could_not_verify: [{ ...FIR_CHANGE, key: 'date_of_report', candidate: [where(1, 0.55)] }] })));
    renderAt('/verify/ver1', '/verify/:verificationId', <LiveVerificationPage />);
    expect(await screen.findByRole('heading', { name: 'Inconclusive' })).toBeInTheDocument();
    expect(screen.getByText('Could not verify')).toBeInTheDocument();
    expect(screen.getByText('Read with low confidence (55%, needs 80%).')).toBeInTheDocument();
    expect(screen.getByText('The text read on each side is not available for this result.')).toBeInTheDocument();
  });

  it('shows an Equivalent result without a change view', async () => {
    serveResult(verification(record()));
    renderAt('/verify/ver1', '/verify/:verificationId', <LiveVerificationPage />);
    expect(await screen.findByRole('heading', { name: 'Equivalent' })).toBeInTheDocument();
    expect(screen.getByText(/stamps and signatures are not compared/)).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'What differs' })).not.toBeInTheDocument();
  });

  it('shows the fixed message and the found redaction box for a redacted copy', async () => {
    const rec = record({ verdict: 'Not supported', rule: 'redaction_detected', redaction: { declared: false, boxes: [[2, 300, 900, 1500, 960]] } });
    serveResult(verification(rec, { message: 'Redacted copies are not supported in this version.' }));
    renderAt('/verify/ver1', '/verify/:verificationId', <LiveVerificationPage />);
    expect(await screen.findByRole('heading', { name: 'Not supported' })).toBeInTheDocument();
    expect(screen.getByText('Redacted copies are not supported in this version.')).toBeInTheDocument();
    expect(await screen.findByLabelText('Redaction box found')).toBeInTheDocument();
    expect(calls.some((c) => c.url === '/api/verifications/ver1/values')).toBe(false);
  });

  it('waits while the copy is read, then shows the result', async () => {
    let n = 0;
    serveResult(verification(null));
    routes['GET /api/verifications/ver1'] = () => ({ body: n++ === 0 ? verification(null) : verification(record()) });
    renderAt('/verify/ver1', '/verify/:verificationId', <LiveVerificationPage />);
    expect(await screen.findByRole('status')).toHaveTextContent('Waiting for the reader');
    expect(await screen.findByRole('heading', { name: 'Equivalent' }, { timeout: 4000 })).toBeInTheDocument();
  });

  it('runs a result again and says whether it matched', async () => {
    const rec = record();
    serveResult(verification(rec));
    routes['POST /api/verifications/ver1/rerun'] = () => {
      routes['GET /api/verifications/ver1'] = () => ({
        body: verification(rec, { reruns: [{ verdict_id: 'vd2', verdict: 'Equivalent', severity: 'None', created_at: '2026-11-03T09:05:00Z', created_by: 'USR-IO-4491', rerun_of: 'vd1', record: rec, matches_first: true, differs_in: [] }] }),
      });
      return { status: 202, body: verification(rec, { status: 'queued' }) };
    };
    renderAt('/verify/ver1', '/verify/:verificationId', <LiveVerificationPage />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Run again' }));
    expect(await screen.findByText('Same result as the first run')).toBeInTheDocument();
  });

  it('says so when the check failed', async () => {
    serveResult(verification(null, { status: 'failed', errors: ['the original has no field map made with the current field key'] }));
    renderAt('/verify/ver1', '/verify/:verificationId', <LiveVerificationPage />);
    expect(await screen.findByText('The check failed')).toBeInTheDocument();
    expect(screen.getByText(/no field map made with the current field key/)).toBeInTheDocument();
  });
});

// ---- the document page lists its checks ------------------------------------------------------

describe('copies checked on the document page', () => {
  const JOB = { job_id: 'j1', document_version_id: 'v1', engine: 'ppocr', status: 'done', attempts: 1, error: null, created_at: '2026-10-29T10:06:00Z', started_at: null, finished_at: null, version_no: 1, result: null };
  const serveDoc = () => {
    routes['GET /api/documents/d1'] = () => ({ body: DOC });
    routes['GET /api/documents/d1/ocr-jobs'] = () => ({ body: [JOB] });
    routes['GET /api/ocr-jobs/j1/result'] = () => ({ body: { status: 'done', low_quality_pages: [], engine: { name: 'ppocr', version: '3' }, pages: [] } });
    routes['GET /api/documents/d1/versions/1/pages/1'] = () => ({ image: {} });
    routes['GET /api/documents/d1/verifications'] = () => ({
      body: [{ verification_id: 'ver1', version_no: 1, created_at: '2026-11-03T09:00:00Z', created_by: 'USR-IO-4491', verdict: 'Tampered', severity: 'Major' }],
    });
  };

  it('lists each check with its result and offers to verify another copy', async () => {
    serveDoc();
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    expect(await screen.findByRole('link', { name: /Tampered \(Major\)/ })).toHaveAttribute('href', '/verify/ver1');
    expect(screen.getByRole('link', { name: 'Verify a copy' })).toHaveAttribute('href', '/verify?document=d1');
  });

  it('is hidden from roles that may not read documents', async () => {
    serveDoc();
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />, 'AUDITOR');
    await screen.findByRole('heading', { name: 'FIR 142/2026' });
    expect(screen.queryByRole('heading', { name: 'Copies checked' })).not.toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith('/verifications'))).toBe(false);
  });
});

describe('full Legal Hash result (Phase 15)', () => {
  it('shows narrative and stamp changes with their boxes', async () => {
    const neg: ChangeItem = { kind: 'negation_flipped', key: 'narrative', major: true, detail: 'a negation was added or removed', original: [where(2, 0.95, [100, 500, 2000, 560])], candidate: [where(2, 0.95, [120, 640, 2600, 700])] };
    const stamp: ChangeItem = { kind: 'visual_changed', key: 'stamp', major: true, detail: 'stamp differs on the copy', original: [where(2, 0.9, [1000, 1800, 1500, 2300])], candidate: [where(2, 0.9, [1200, 2100, 1800, 2700])] };
    serveResult(verification(record({ rule: 'legal_hash_v1', verdict: 'Tampered', severity: 'Major', changes: [neg, stamp] })));
    renderAt('/verify/ver1', '/verify/:verificationId', <LiveVerificationPage />);
    expect(await screen.findByRole('heading', { name: 'Tampered (Major)' })).toBeInTheDocument();
    const list = screen.getByRole('heading', { name: 'What differs' }).parentElement!;
    expect(within(list).getByText('Narrative')).toBeInTheDocument();
    expect(within(list).getByText(/A negation was added or removed/)).toBeInTheDocument();
    expect(within(list).getByText('Stamp')).toBeInTheDocument();
    expect(within(list).getByText('Differs on the copy')).toBeInTheDocument();
    // no text rows for these items: the record holds no document text, the boxes show where
    expect(within(list).getAllByText('See the boxes on the pages.')).toHaveLength(2);
    expect(within(list).queryByText('(not available)', { exact: false })).toBeNull();
  });

  it('says what was compared for an Equivalent result, and lists photo warnings apart', async () => {
    const warn: ChangeItem = { kind: 'visual_changed', key: 'signature', major: true, detail: null, original: [where(2)], candidate: [where(2)] };
    serveResult(verification(record({ rule: 'legal_hash_v1', warnings: [warn] })));
    renderAt('/verify/ver1', '/verify/:verificationId', <LiveVerificationPage />);
    expect(await screen.findByRole('heading', { name: 'Equivalent' })).toBeInTheDocument();
    expect(screen.getByText(/the narrative wording, the stamps and signatures/)).toBeInTheDocument();
    const w = screen.getByRole('heading', { name: 'Warnings' }).parentElement!;
    expect(within(w).getByText('Signature: Differs on the copy (page 2)')).toBeInTheDocument();
  });

  it('explains a part that could not be checked', () => {
    const item: ChangeItem = { kind: 'narrative_unreadable', key: 'narrative', major: false, detail: 'narrative wording not checked: the narrative model is not available', original: [], candidate: [] };
    expect(whyUnsure(item, 0.7)).toBe('narrative wording not checked: the narrative model is not available.');
  });
});
