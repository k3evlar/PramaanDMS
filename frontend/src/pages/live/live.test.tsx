import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import type { Role } from '../../types';
import { useSessionStore } from '../../store/sessionStore';
import { ApiError } from '../../api/client';
import { http } from '../../api/http';
import { LiveCasesPage } from './LiveCasesPage';
import { LiveCaseDetailPage } from './LiveCaseDetailPage';
import { LiveDocumentPage } from './LiveDocumentPage';
import { LiveUploadPage } from './LiveUploadPage';

// ---- a tiny fake backend ---------------------------------------------------------------

type Handler = (init: RequestInit & { url: string }) => {
  status?: number;
  body?: unknown;
  blob?: Blob;
};
let routes: Record<string, Handler> = {};
let calls: Array<{ method: string; url: string; headers: Record<string, string>; body: unknown }> =
  [];

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

beforeEach(() => {
  routes = {};
  calls = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const method = init.method ?? 'GET';
      calls.push({ method, url, headers: init.headers as Record<string, string>, body: init.body });
      const h = routes[`${method} ${url}`];
      if (!h)
        return json(404, { error: 'not_found', message: `No fake route for ${method} ${url}` });
      const r = h({ ...init, url });
      if (r.blob)
        return new Response(r.blob, { status: 200, headers: { 'Content-Type': 'image/png' } });
      return json(r.status ?? 200, r.body);
    })
  );
  vi.stubGlobal(
    'URL',
    Object.assign(URL, { createObjectURL: () => 'blob:page', revokeObjectURL: () => undefined })
  );
});

afterEach(() => vi.unstubAllGlobals());

function renderAt(path: string, pattern: string, element: React.ReactNode, role: Role = 'IO') {
  useSessionStore.getState().signIn(role);
  const router = createMemoryRouter(
    [
      { path: pattern, element },
      { path: '*', element: <p>Elsewhere</p> },
    ],
    { initialEntries: [path] }
  );
  render(<RouterProvider router={router} />);
  return router;
}

const CASE = {
  id: 'c1',
  case_number: 'PRM-2026-1A2B3C4D',
  title: 'Theft at Hill Road',
  created_at: '2026-10-29T10:00:00Z',
  your_role: 'IO',
};
const VERSION = {
  id: 'v1',
  version_no: 1,
  sha256: 'a'.repeat(64),
  size_bytes: 120_000,
  media_type: 'application/pdf',
  page_count: 2,
  original_name: 'fir.pdf',
  reason: null,
  uploaded_by: 'USR-IO-4491',
  uploaded_at: '2026-10-29T10:05:00Z',
  lock_mode: 'COMPLIANCE',
  retain_until: '2036-10-29T10:05:00Z',
};
const DOC = {
  id: 'd1',
  case_id: 'c1',
  doc_type: 'FIR',
  title: 'FIR 142/2026',
  created_by: 'USR-IO-4491',
  created_at: '2026-10-29T10:05:00Z',
  versions: [VERSION],
};

// ---- http ------------------------------------------------------------------------------

describe('http client', () => {
  it('sends the CSRF header and the cookie, never an identity header (Phase 16)', async () => {
    routes['GET /api/cases'] = () => ({ body: [] });
    useSessionStore.getState().signIn('SHO');
    await http('/cases');
    expect(calls[0].headers).toMatchObject({ 'X-Pramaan-CSRF': '1' });
    expect(calls[0].headers).not.toHaveProperty('X-Pramaan-User');
    expect(calls[0].headers).not.toHaveProperty('X-Pramaan-Role');
  });

  it('turns the backend error body into an ApiError', async () => {
    routes['GET /api/cases'] = () => ({
      status: 403,
      body: { error: 'not_a_member', message: 'You are not a member of this case.' },
    });
    const err = await http('/cases').catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({
      status: 403,
      code: 'not_a_member',
      message: 'You are not a member of this case.',
    });
  });

  it('goes back to the sign-in screen when the server session has ended', async () => {
    routes['GET /api/cases'] = () => ({
      status: 401,
      body: { error: 'session_expired', message: 'Your session has ended. Sign in again.' },
    });
    useSessionStore.getState().signIn('IO');
    await expect(http('/cases')).rejects.toThrow(/Sign in again/);
    expect(useSessionStore.getState().signedIn).toBe(false);
  });

  it('stays signed in when a sign-in step itself is refused', async () => {
    routes['POST /api/auth/mfa'] = () => ({
      status: 401,
      body: { error: 'session_expired', message: 'Your session has ended. Sign in again.' },
    });
    useSessionStore.getState().signIn('IO');
    await expect(http('/auth/mfa', { method: 'POST', json: { code: '123456' } })).rejects.toThrow();
    expect(useSessionStore.getState().signedIn).toBe(true);
  });
});

// ---- cases -----------------------------------------------------------------------------

describe('Live cases', () => {
  it('lists the cases from the server and lets an IO create one', async () => {
    routes['GET /api/cases'] = () => ({ body: [CASE] });
    routes['POST /api/cases'] = (r) => ({
      status: 201,
      body: {
        ...CASE,
        id: 'c2',
        case_number: 'PRM-2026-NEW00001',
        title: JSON.parse(String(r.body)).title,
      },
    });
    const user = userEvent.setup();
    const router = renderAt('/cases', '/cases', <LiveCasesPage />);
    expect((await screen.findAllByText('PRM-2026-1A2B3C4D')).length).toBeGreaterThan(0);
    await user.type(screen.getByLabelText(/new case title/i), 'Cheating case, Kotwali');
    await user.click(screen.getByRole('button', { name: /create case/i }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/cases/c2'));
    expect(calls.find((c) => c.method === 'POST')?.body).toBe(
      JSON.stringify({ title: 'Cheating case, Kotwali' })
    );
  });

  it('does not offer case creation to a court clerk', async () => {
    routes['GET /api/cases'] = () => ({ body: [] });
    renderAt('/cases', '/cases', <LiveCasesPage />, 'COURT_CLERK');
    expect(
      (await screen.findAllByText(/an investigating officer can add you/i)).length
    ).toBeGreaterThan(0);
    expect(screen.queryByRole('button', { name: /create case/i })).not.toBeInTheDocument();
  });
});

describe('Live case detail', () => {
  beforeEach(() => {
    routes['GET /api/cases'] = () => ({ body: [CASE] });
    routes['GET /api/cases/c1/members'] = () => ({
      body: [{ case_id: 'c1', user_id: 'USR-IO-4491', role: 'IO' }],
    });
    routes['GET /api/cases/c1/documents'] = () => ({ body: [DOC] });
  });

  it('shows the documents with their write-once lock and lets the IO add a member', async () => {
    routes['POST /api/cases/c1/members'] = (r) => ({
      status: 201,
      body: { case_id: 'c1', ...JSON.parse(String(r.body)) },
    });
    const user = userEvent.setup();
    renderAt('/cases/c1', '/cases/:caseId', <LiveCaseDetailPage />);
    expect((await screen.findAllByText('FIR 142/2026')).length).toBeGreaterThan(0);
    expect(screen.getAllByText('Write-once').length).toBeGreaterThan(0);
    await user.selectOptions(screen.getByLabelText(/add a member/i), 'USR-CLK-8821');
    await user.click(screen.getByRole('button', { name: /add to case/i }));
    await waitFor(() =>
      expect(calls.some((c) => c.method === 'POST' && c.url === '/api/cases/c1/members')).toBe(true)
    );
    expect(JSON.parse(String(calls.find((c) => c.method === 'POST')!.body))).toEqual({
      user_id: 'USR-CLK-8821',
      role: 'CLERK',
    });
  });

  it('does not ask for documents as an auditor', async () => {
    routes['GET /api/cases'] = () => ({ body: [{ ...CASE, your_role: 'AUDITOR' }] });
    renderAt('/cases/c1', '/cases/:caseId', <LiveCaseDetailPage />, 'AUDITOR');
    expect(await screen.findByText(/auditors see who is in a case/i)).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith('/documents'))).toBe(false);
  });

  it('explains when the user is not a member', async () => {
    routes['GET /api/cases/c1/members'] = () => ({
      status: 403,
      body: { error: 'not_a_member', message: 'You are not a member of this case.' },
    });
    renderAt('/cases/c1', '/cases/:caseId', <LiveCaseDetailPage />);
    expect(
      await screen.findByRole('heading', { name: /you are not a member of this case/i })
    ).toBeInTheDocument();
  });
});

// ---- upload ------------------------------------------------------------------------------

describe('Live upload', () => {
  it('uploads the original, starts reading it and opens the document', async () => {
    routes['GET /api/cases'] = () => ({ body: [CASE] });
    routes['POST /api/cases/c1/documents'] = () => ({
      status: 201,
      body: {
        document_id: 'd1',
        version_id: 'v1',
        version_no: 1,
        sha256: 'a'.repeat(64),
        size_bytes: 3,
        media_type: 'application/pdf',
        page_count: 1,
      },
    });
    routes['POST /api/documents/d1/versions/1/ocr'] = () => ({
      status: 202,
      body: { job_id: 'j1', status: 'queued' },
    });
    const user = userEvent.setup();
    const router = renderAt('/upload?case=c1', '/upload', <LiveUploadPage />);
    await screen.findByRole('option', { name: /PRM-2026-1A2B3C4D/ });
    const input = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(input, new File(['%PDF'], 'FIR_142_2026.pdf', { type: 'application/pdf' }));
    await user.click(screen.getByRole('button', { name: /upload and read/i }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/documents/d1'));
    const up = calls.find((c) => c.url === '/api/cases/c1/documents')!;
    const form = up.body as FormData;
    expect([form.get('doc_type'), form.get('title'), (form.get('file') as File).name]).toEqual([
      'FIR',
      'FIR_142_2026',
      'FIR_142_2026.pdf',
    ]);
    expect(calls.some((c) => c.url === '/api/documents/d1/versions/1/ocr')).toBe(true);
  });
});

// ---- document ------------------------------------------------------------------------------

describe('Live document', () => {
  const FIELD = (over: object) => ({
    field: 'fir_number',
    index: 0,
    type: 'id',
    page: 1,
    boxes: [[1, 750, 300, 990, 340]],
    conf: 0.98,
    raw: '0142/2026',
    value: '142/2026',
    parsed: true,
    flags: [],
    fp: 'f'.repeat(64),
    ...over,
  });

  beforeEach(() => {
    routes['GET /api/documents/d1'] = () => ({ body: DOC });
    // As the real API: the list has no result summary, the single job has it (found in Phase 9).
    const job = {
      job_id: 'j1',
      document_version_id: 'v1',
      engine: 'ppocrv5_mobile',
      status: 'done',
      attempts: 1,
      error: null,
      created_at: '',
      started_at: null,
      finished_at: null,
    };
    routes['GET /api/documents/d1/ocr-jobs'] = () => ({
      body: [{ ...job, version_no: 1, result: null }],
    });
    routes['GET /api/ocr-jobs/j1'] = () => ({
      body: {
        ...job,
        result: {
          page_count: 2,
          word_count: 300,
          low_quality_pages: [],
          field_map: { doc_type: 'FIR', field_count: 3, entity_count: 1, flags: ['homoglyph'] },
        },
      },
    });
    routes['GET /api/ocr-jobs/j1/result'] = () => ({
      body: {
        status: 'ok',
        low_quality_pages: [],
        engine: { name: 'ppocrv5_mobile', version: 'x' },
        pages: [
          { page: 1, width: 2481, height: 3508, quality: 'ok', quality_reasons: [] },
          { page: 2, width: 2481, height: 3508, quality: 'ok', quality_reasons: [] },
        ],
      },
    });
    routes['GET /api/ocr-jobs/j1/fields'] = () => ({
      body: {
        doc_type: 'FIR',
        doc_type_source: 'title',
        key_id: 'hk1:abc',
        extractor_version: '1',
        rules_version: '1',
        warnings: [],
        flags: ['homoglyph'],
        fields: [
          FIELD({}),
          FIELD({
            field: 'district',
            raw: 'Chand0li',
            value: 'chand0li',
            conf: 0.62,
            boxes: [[1, 750, 200, 950, 240]],
          }),
          FIELD({
            field: 'complainant_name',
            raw: 'Bhаrat Rawat',
            value: 'bhаrat rawat',
            flags: ['homoglyph'],
            boxes: [[2, 750, 900, 1100, 940]],
            page: 2,
          }),
        ],
        entities: [
          {
            type: 'date',
            sentence: 1,
            page: 2,
            boxes: [],
            conf: 0.99,
            raw: '30th Apr 2025',
            value: '2025-04-30',
            parsed: true,
            flags: [],
            fp: 'e'.repeat(64),
          },
        ],
      },
    });
    routes['GET /api/documents/d1/versions/1/pages/1'] = () => ({
      blob: new Blob(['png'], { type: 'image/png' }),
    });
    routes['GET /api/documents/d1/versions/1/pages/2'] = () => ({
      blob: new Blob(['png'], { type: 'image/png' }),
    });
  });

  it('shows the stored original, the fields and their boxes on the page', async () => {
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    expect(
      await screen.findByRole('heading', { level: 1, name: 'FIR 142/2026' })
    ).toBeInTheDocument();
    expect(screen.getByText(/COMPLIANCE lock until/)).toBeInTheDocument();
    expect(await screen.findByText('0142/2026')).toBeInTheDocument();
    expect(screen.getByText('Compared as 142/2026')).toBeInTheDocument();
    expect(screen.getByText(/check: 62%/i)).toBeInTheDocument(); // low confidence
    expect(screen.getByText('Look-alike character')).toBeInTheDocument();
    const preview = await screen.findByRole('img', { name: /page 1 of the stored original/i });
    const box = within(preview.parentElement!).getByRole('button', {
      name: 'FIR number: 0142/2026',
    });
    expect(box.style.left).toBe(`${(750 / 2481) * 100}%`);
    // Only page 1 fields are drawn on page 1.
    expect(
      within(preview.parentElement!).queryByRole('button', { name: /complainant/i })
    ).not.toBeInTheDocument();
  });

  it('jumps to the page of a field picked from the list', async () => {
    const user = userEvent.setup();
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    await user.click(await screen.findByRole('button', { name: /complainant/i }));
    expect(await screen.findByRole('heading', { name: 'Page 2 of 2' })).toBeInTheDocument();
  });

  it('offers reading when the document has not been read', async () => {
    routes['GET /api/documents/d1/ocr-jobs'] = () => ({ body: [] });
    routes['POST /api/documents/d1/versions/1/ocr'] = () => ({
      status: 202,
      body: { job_id: 'j2', status: 'queued' },
    });
    const user = userEvent.setup();
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    await user.click(await screen.findByRole('button', { name: /read the document/i }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === 'POST' && c.url === '/api/documents/d1/versions/1/ocr')
      ).toBe(true)
    );
  });
  it('shows a sealed version with its checked signature and the time-stamp with the local TSA label (Phase 19)', async () => {
    routes['GET /api/documents/d1/versions/1/seal'] = () => ({
      body: {
        sealed: true,
        algorithm: 'Ed25519',
        key: { name: 'pramaan-seal', version: 2 },
        signature_check: { ok: true, reasons: [] },
        timestamp: {
          status: 'stamped',
          gen_time: '2026-10-29T10:05:03Z',
          tsa: 'local test TSA, not a trusted authority',
          check: { ok: true, reasons: [] },
        },
      },
    });
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    expect(await screen.findByText('Sealed')).toBeInTheDocument();
    expect(screen.getByText(/Signature checked: OK \(Ed25519, key version 2\)/)).toBeInTheDocument();
    expect(screen.getByText(/local test TSA, not a trusted authority/)).toBeInTheDocument();
    expect(screen.queryByText(/Timestamp pending/)).not.toBeInTheDocument();
  });

  it('says "Timestamp pending" while the time-stamp has not arrived', async () => {
    routes['GET /api/documents/d1/versions/1/seal'] = () => ({
      body: {
        sealed: true,
        algorithm: 'Ed25519',
        key: { name: 'pramaan-seal', version: 1 },
        signature_check: { ok: true, reasons: [] },
        timestamp: { status: 'pending', tsa: 'local test TSA, not a trusted authority', attempts: 2, last_error: null },
      },
    });
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    expect(await screen.findByText(/Timestamp pending/)).toBeInTheDocument();
    expect(screen.getByText('Sealed')).toBeInTheDocument();
  });

  it('shows a failed seal check and a document stored before sealing', async () => {
    routes['GET /api/documents/d1/versions/1/seal'] = () => ({
      body: {
        sealed: true,
        algorithm: 'Ed25519',
        key: { name: 'pramaan-seal', version: 1 },
        signature_check: { ok: false, reasons: ['the signature does not match the record'] },
        timestamp: { status: 'pending', tsa: 'local test TSA, not a trusted authority', attempts: 0, last_error: null },
      },
    });
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    expect(await screen.findByText('Seal check failed')).toBeInTheDocument();
    expect(screen.getByText(/the signature does not match the record/)).toBeInTheDocument();
  });

  it('says a document stored before sealing existed is not sealed', async () => {
    routes['GET /api/documents/d1/versions/1/seal'] = () => ({
      body: { sealed: false, status: 'not_sealed', message: 'Not sealed (stored before sealing existed)' },
    });
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    expect(await screen.findByText('Not sealed (stored before sealing existed)')).toBeInTheDocument();
  });

  // ---- Phase 21: custody, legal hold, archive -------------------------------------------------
  const CUSTODY = {
    document_id: 'd1',
    more: false,
    events: [
      { id: 1, event_type: 'document.uploaded', label: 'Document uploaded', actor_id: 'USR-IO-4491', actor_role: 'IO', occurred_at: '2026-11-20T10:00:00Z', client_ip: '10.0.0.5', reason: null, details: {}, log_index: 7, log_status: 'in the log' },
      { id: 2, event_type: 'legal_hold.placed', label: 'Legal hold placed', actor_id: 'USR-IO-4491', actor_role: 'IO', occurred_at: '2026-11-20T11:00:00Z', client_ip: null, reason: 'Court order received', details: {}, log_index: null, log_status: 'not yet in the log' },
    ],
  };

  it('shows the custody timeline with labels, reasons and log indexes', async () => {
    routes['GET /api/documents/d1/custody'] = () => ({ body: CUSTODY });
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    const list = await screen.findByRole('list', { name: 'Custody timeline' });
    expect(within(list).getByText('Document uploaded')).toBeInTheDocument();
    expect(within(list).getByText('log #7')).toBeInTheDocument();
    expect(within(list).getByText('not yet in the log')).toBeInTheDocument();
    expect(within(list).getByText(/Reason: Court order received/)).toBeInTheDocument();
  });

  it('places a legal hold with a reason, for an IO', async () => {
    routes['GET /api/documents/d1/custody'] = () => ({ body: CUSTODY });
    routes['POST /api/documents/d1/legal-hold'] = () => ({ status: 201, body: { id: 'h1' } });
    const user = userEvent.setup();
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    const button = await screen.findByRole('button', { name: 'Place legal hold' });
    expect(button).toBeDisabled();
    await user.type(screen.getByLabelText(/reason/i), 'Court order received for the case');
    await user.click(button);
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url === '/api/documents/d1/legal-hold')).toBe(true));
    expect(JSON.parse(calls.find((c) => c.url === '/api/documents/d1/legal-hold')!.body as string)).toEqual({ reason: 'Court order received for the case' });
  });

  it('shows the hold and archived badges and asks for release through approvals', async () => {
    routes['GET /api/documents/d1'] = () => ({ body: { ...DOC, legal_hold_active: true, legal_hold_id: 'h1', legal_hold_since: '2026-11-20T11:00:00Z', archived: true, archived_at: '2026-11-21T09:00:00Z' } });
    routes['GET /api/documents/d1/custody'] = () => ({ body: CUSTODY });
    routes['POST /api/approvals'] = () => ({ status: 201, body: { id: 'a1', status: 'pending' } });
    const user = userEvent.setup();
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />);
    expect(await screen.findByText(/Legal hold since/)).toBeInTheDocument();
    expect(screen.getByText(/^Archived/)).toBeInTheDocument();
    await user.type(screen.getByLabelText(/reason/i), 'Order withdrawn by the court');
    await user.click(screen.getByRole('button', { name: 'Ask to release the hold' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url === '/api/approvals')).toBe(true));
    expect(JSON.parse(calls.find((c) => c.url === '/api/approvals')!.body as string)).toMatchObject({ action: 'legal_hold.release', target: 'h1', case_id: 'c1' });
  });

  it('does not offer hold or archive to a Court Clerk', async () => {
    routes['GET /api/documents/d1/custody'] = () => ({ body: CUSTODY });
    renderAt('/documents/d1', '/documents/:documentId', <LiveDocumentPage />, 'COURT_CLERK');
    await screen.findByRole('list', { name: 'Custody timeline' });
    expect(screen.queryByRole('button', { name: 'Place legal hold' })).not.toBeInTheDocument();
  });
});
