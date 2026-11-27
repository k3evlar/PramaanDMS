import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import type { BackendRole } from '../../api/live';
import { QrCopiesPanel } from './QrCopiesPanel';

type Call = { method: string; url: string; body: unknown };
let calls: Call[] = [];

const COPY = {
  copy_id: 'QC-ABCD-EFGH',
  version_no: 1,
  issued_by: 'USR-SHO-1',
  issued_at: '2026-11-27T10:00:00Z',
  reason: 'For the court',
  public_checks: [
    { checked_at: '2026-11-27T11:00:00Z', outcome: 'critical_change', verification_id: 'v-1', verdict: 'Tampered', severity: 'Major' },
  ],
};
const REQUEST = { id: 'r-1', version_no: 1, requested_by: 'USR-IO-1', reason: 'Court copy', requested_at: '2026-11-27T09:00:00Z', status: 'open', decided_by: null, note: null, copy_id: null };

beforeEach(() => {
  calls = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const method = init.method ?? 'GET';
      calls.push({ method, url, body: init.body ? JSON.parse(String(init.body)) : undefined });
      const body = url.endsWith('/qr-copies') && method === 'GET' ? [COPY]
        : url.endsWith('/qr-copy-requests') && method === 'GET' ? [REQUEST]
        : { copy_id: 'QC-NEW1-NEW2' };
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
    })
  );
});
afterEach(() => vi.unstubAllGlobals());

const show = (role: BackendRole) =>
  render(
    <MemoryRouter>
      <QrCopiesPanel documentId="d-1" versionNo={1} role={role} />
    </MemoryRouter>
  );

describe('QR-sealed copies panel', () => {
  it('lets a Supervisor issue, issue a request or decline it', async () => {
    const user = userEvent.setup();
    show('SUPERVISOR');
    expect(await screen.findByText('QC-ABCD-EFGH')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Issue a QR-sealed copy/ })).toBeDisabled(); // a reason is needed first
    expect(screen.queryByRole('button', { name: /Ask a Supervisor/ })).toBeNull();
    await user.type(screen.getByLabelText(/Why this copy/), 'For the court file');
    await user.click(screen.getByRole('button', { name: /Issue a QR-sealed copy/ }));
    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.url === '/api/documents/d-1/versions/1/qr-copies')).toBe(true));
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({ reason: 'For the court file' });
    await user.click(await screen.findByRole('button', { name: 'Issue' }));
    await waitFor(() => expect(calls.some((c) => c.url === '/api/qr-copy-requests/r-1/issue')).toBe(true));
    expect(screen.getByRole('button', { name: 'Decline' })).toBeInTheDocument();
  });

  it('lets an IO only ask, not issue', async () => {
    const user = userEvent.setup();
    show('IO');
    await screen.findByText('QC-ABCD-EFGH');
    expect(screen.queryByRole('button', { name: /Issue a QR-sealed copy/ })).toBeNull();
    await user.type(screen.getByLabelText(/Why this copy/), 'Court needs it');
    await user.click(screen.getByRole('button', { name: /Ask a Supervisor/ }));
    await waitFor(() => expect(calls.some((c) => c.url === '/api/documents/d-1/versions/1/qr-copy-requests' && c.method === 'POST')).toBe(true));
    expect(screen.queryByRole('button', { name: 'Decline' })).toBeNull();
  });

  it('shows a Court Clerk the copies, the download and the public checks but no buttons', async () => {
    show('CLERK');
    expect(await screen.findByText('QC-ABCD-EFGH')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Download PDF/ })).toHaveAttribute('href', '/api/qr-copies/QC-ABCD-EFGH/download');
    expect(screen.getByText(/A critical field was changed\./)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Full change list' })).toHaveAttribute('href', '/verify/v-1');
    expect(screen.queryByRole('button')).toBeNull();
    expect(calls.some((c) => c.url.endsWith('/qr-copy-requests'))).toBe(false);
  });

  it('is not shown to an Auditor', () => {
    show('AUDITOR');
    expect(screen.queryByText('QR-sealed copies')).toBeNull();
  });
});
