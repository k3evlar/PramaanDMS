import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderRoutes, signInAs, installFakeBackend, type Fake } from '../../test/fakeBackend';
import { leafHashHex } from '../../lib/merkle';
import { LiveUploadPage } from './LiveUploadPage';
import { LiveDocumentPage } from './LiveDocumentPage';
import { LiveVerifyPage } from './LiveVerifyPage';
import { LiveVerificationPage } from './LiveVerificationPage';
import { LiveDashboardPage } from './LiveDashboardPage';
import { LiveApprovalsPage } from './LiveApprovalsPage';
import { LiveAuditPage } from './LiveAuditPage';
import { LiveAdminPage } from './LiveAdminPage';

/**
 * One test per role: the role completes its main task on a fake backend, across more than one screen
 * (BUILD_PLAN.md Phase 26: "each role completes its main task in a scripted UI test").
 */
const fake = installFakeBackend();

const CASE = { id: 'c1', case_number: 'PRM-2026-1A2B3C4D', title: 'Theft at Hill Road', created_at: '2026-10-29T10:00:00Z', your_role: 'IO' };
const VERSION = {
  id: 'v1', version_no: 1, sha256: 'a'.repeat(64), size_bytes: 120_000, media_type: 'application/pdf', page_count: 1,
  original_name: 'fir.pdf', reason: null, uploaded_by: 'USR-IO-4491', uploaded_at: '2026-10-29T10:05:00Z',
  lock_mode: 'COMPLIANCE', retain_until: '2036-10-29T10:05:00Z',
};
const DOC = { id: 'd1', case_id: 'c1', doc_type: 'FIR', title: 'FIR_142_2026', created_by: 'USR-IO-4491', created_at: '2026-10-29T10:05:00Z', versions: [VERSION] };
const RECORD = {
  schema_version: '1', verdict: 'Tampered', severity: 'Major', rule: 'legal_hash_v1', changes: [], could_not_verify: [],
  redaction: { declared: false, boxes: [] },
  original: { version_no: 1, sha256: 'a'.repeat(64), page_count: 1, pages: [{ page: 1, width: 100, height: 100 }] },
  candidate: { sha256: 'b'.repeat(64), page_count: 1, pages: [{ page: 1, width: 100, height: 100 }], low_quality_pages: [] },
  thresholds: { min_conf: 0.8 }, versions: { app: '0.3.0', verify_rules: '1', git_commit: 'abc123' }, ms: 100,
};
const VERIFICATION = {
  verification_id: 'ver1', document_id: 'd1', version_no: 1, status: 'done', candidate_sha256: 'b'.repeat(64), page_count: 1, files: 1,
  declared_redacted: false, created_by: 'USR-IO-4491', created_at: '2026-11-03T09:00:00Z', errors: [], message: null,
  verdict: { verdict_id: 'vd1', verdict: 'Tampered', severity: 'Major', created_at: '2026-11-03T09:00:10Z', created_by: 'USR-IO-4491', rerun_of: null, record: RECORD },
  reruns: [],
};
const REPORT = {
  report_id: 'RP-ABCD-2345', kind: 'forensic', document_id: 'd1', version_no: 1, verification_id: 'ver1', pdf_sha256: 'c'.repeat(64),
  generated_by: 'USR-IO-4491', generated_at: '2026-11-03T09:20:00Z', key: { name: 'pramaan-seal', version: 1 },
};

/** The calls the document page and the result page make that these tests do not look at. */
function serveDocumentAndResult(f: Fake) {
  f.routes['GET /api/documents/d1'] = () => ({ body: DOC });
  f.routes['GET /api/documents/d1/ocr-jobs'] = () => ({ body: [] });
  f.routes['GET /api/documents/d1/verifications'] = () => ({ body: [] });
  f.routes['GET /api/verifications/ver1'] = () => ({ body: VERIFICATION });
  f.routes['GET /api/verifications/ver1/values'] = () => ({ body: { verification_id: 'ver1', available: false, changes: [], could_not_verify: [] } });
}

/** The report calls of the result page: none made yet, then the report once it is made. */
function serveReports() {
  let made = false;
  fake.routes['GET /api/documents/d1/reports'] = () => ({ body: made ? [REPORT] : [] });
  fake.routes['POST /api/verifications/ver1/report'] = () => {
    made = true;
    return { status: 201, body: REPORT };
  };
  fake.routes['GET /api/reports/RP-ABCD-2345/download'] = () => ({ file: { name: 'forensic-report-RP-ABCD-2345.pdf' } });
}

/** Make the report from the result page, then download it. Shared by the IO and the Clerk. */
async function makeAndDownloadReport(user: ReturnType<typeof userEvent.setup>) {
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
  await user.click(await screen.findByRole('button', { name: 'Forensic report' }));
  expect(await screen.findByText('RP-ABCD-2345')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Download PDF' }));
  await waitFor(() => expect(fake.called('GET /api/reports/RP-ABCD-2345/download')).toHaveLength(1));
  expect(click).toHaveBeenCalled();
  click.mockRestore();
}

describe('Role tasks', () => {
  it('IO: uploads a document, checks a copy and makes the forensic report', async () => {
    signInAs('IO');
    fake.routes['GET /api/cases'] = () => ({ body: [CASE] });
    fake.routes['POST /api/cases/c1/documents'] = () => ({ status: 201, body: { document_id: 'd1', version_id: 'v1', version_no: 1, sha256: 'a'.repeat(64), size_bytes: 4, media_type: 'application/pdf', page_count: 1 } });
    fake.routes['POST /api/documents/d1/versions/1/ocr'] = () => ({ status: 202, body: { job_id: 'j1', status: 'queued' } });
    fake.routes['POST /api/documents/d1/versions/1/verify'] = () => ({ status: 202, body: { ...VERIFICATION, status: 'queued', verdict: null } });
    serveDocumentAndResult(fake);
    serveReports();
    fake.routes['GET /api/documents/d1/versions/1/pages/1'] = () => ({ image: true });
    fake.routes['GET /api/verifications/ver1/pages/1'] = () => ({ image: true });
    const router = renderRoutes('/upload?case=c1', [
      { path: '/upload', element: <LiveUploadPage /> },
      { path: '/documents/:documentId', element: <LiveDocumentPage /> },
      { path: '/verify', element: <LiveVerifyPage /> },
      { path: '/verify/:verificationId', element: <LiveVerificationPage /> },
    ]);
    const user = userEvent.setup();
    // 1. upload
    await screen.findByRole('option', { name: /PRM-2026-1A2B3C4D/ });
    await user.upload(document.querySelector('input[type="file"]') as HTMLInputElement, new File(['%PDF'], 'FIR_142_2026.pdf', { type: 'application/pdf' }));
    await user.click(screen.getByRole('button', { name: /upload and read/i }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/documents/d1'));
    expect(await screen.findByRole('heading', { name: 'FIR_142_2026' })).toBeInTheDocument();
    // 2. check a copy of it
    await router.navigate('/verify?document=d1');
    await user.upload(await screen.findByLabelText('Choose files'), new File(['copy'], 'copy.pdf', { type: 'application/pdf' }));
    await user.click(screen.getByRole('button', { name: 'Check the copy' }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/verify/ver1'));
    expect(await screen.findByRole('heading', { name: 'Tampered (Major)' })).toBeInTheDocument();
    // 3. the signed report
    await makeAndDownloadReport(user);
  });

  it('Supervisor: issues a requested QR-sealed copy and approves a request', async () => {
    signInAs('SUPERVISOR');
    const approval = {
      id: 'a1', action: 'role.grant', title: 'Grant the Supervisor or Admin role', target: 'USR-X', case_id: null, params: { role: 'SUPERVISOR' },
      reason: 'Acting for the night shift', status: 'pending', requested_by: 'USR-ADM-0001', requested_role: 'ADMIN', decided_by: null,
      decided_role: null, decision_note: null, created_at: '2026-11-03T09:00:00Z', expires_at: '2026-11-04T09:00:00Z', decided_at: null,
      executed_at: null, you_asked: false, you_may_decide: true,
    };
    let issued = false;
    fake.routes['GET /api/qr-copy-requests'] = () => ({ body: issued ? [] : [{ id: 'q1', document_id: 'd1', case_number: CASE.case_number, title: 'FIR_142_2026', version_no: 1, requested_by: 'USR-IO-4491', reason: 'Court needs a copy', requested_at: '2026-11-03T08:00:00Z', status: 'open' }] });
    fake.routes['POST /api/qr-copy-requests/q1/issue'] = () => {
      issued = true;
      return { status: 201, body: { copy_id: 'QC-ABCD-EFGH' } };
    };
    fake.routes['GET /api/approvals?status=pending'] = () => ({ body: [approval] });
    fake.routes['GET /api/approvals'] = () => ({ body: [approval] });
    fake.routes['POST /api/approvals/a1/approve'] = () => ({ body: { id: 'a1' } });
    fake.routes['GET /api/verifications?limit=8&verdict=Tampered'] = () => ({ body: [] });
    fake.routes['GET /api/cases'] = () => ({ body: [] });
    const router = renderRoutes('/dashboard', [
      { path: '/dashboard', element: <LiveDashboardPage /> },
      { path: '/approvals', element: <LiveApprovalsPage /> },
    ]);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Issue' }));
    await waitFor(() => expect(fake.called('POST /api/qr-copy-requests/q1/issue')).toHaveLength(1));
    expect(await screen.findByText('No request is waiting.')).toBeInTheDocument();
    await user.click(screen.getAllByRole('link', { name: 'Open approvals' })[0]);
    await waitFor(() => expect(router.state.location.pathname).toBe('/approvals'));
    await user.click(await screen.findByRole('button', { name: 'Approve' }));
    await waitFor(() => expect(fake.called('POST /api/approvals/a1/approve')).toHaveLength(1));
  });

  it('Court Clerk: checks a copy and downloads the report', async () => {
    signInAs('CLERK');
    fake.routes['GET /api/cases'] = () => ({ body: [{ ...CASE, your_role: 'CLERK' }] });
    fake.routes['GET /api/cases/c1/documents'] = () => ({ body: [DOC] });
    fake.routes['POST /api/documents/d1/versions/1/verify'] = () => ({ status: 202, body: { ...VERIFICATION, status: 'queued', verdict: null } });
    serveDocumentAndResult(fake);
    serveReports();
    fake.routes['GET /api/verifications/ver1/pages/1'] = () => ({ image: true });
    fake.routes['GET /api/documents/d1/versions/1/pages/1'] = () => ({ image: true });
    const router = renderRoutes('/verify', [
      { path: '/verify', element: <LiveVerifyPage /> },
      { path: '/verify/:verificationId', element: <LiveVerificationPage /> },
    ]);
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText('Case'), 'c1');
    await user.click(await screen.findByRole('button', { name: /FIR_142_2026/ }));
    await user.upload(await screen.findByLabelText('Choose files'), new File(['copy'], 'copy.pdf', { type: 'application/pdf' }));
    await user.click(screen.getByRole('button', { name: 'Check the copy' }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/verify/ver1'));
    expect(await screen.findByRole('heading', { name: 'Tampered (Major)' })).toBeInTheDocument();
    await makeAndDownloadReport(user);
  });

  it('Auditor: reads the log and checks the proof of one event', async () => {
    signInAs('AUDITOR');
    const enc = (s: string) => new TextEncoder().encode(s);
    const leaf0 = '{"e":0}';
    const leaf1 = '{"e":1}';
    const h0 = await leafHashHex(leaf0);
    const h1 = await leafHashHex(leaf1);
    const bytes = (hex: string) => Uint8Array.from(hex.match(/../g)!.map((x) => parseInt(x, 16)));
    const node = new Uint8Array(await crypto.subtle.digest('SHA-256', new Uint8Array([1, ...bytes(h0), ...bytes(h1)])));
    const root = Array.from(node, (x) => x.toString(16).padStart(2, '0')).join('');
    void enc;
    const head = { tree_size: 2, root_hash: root, timestamp: '2026-11-03T10:00:00Z', key_name: 'pramaan-ledger', key_version: 1, algorithm: 'Ed25519', signature: 's' };
    fake.routes['GET /api/ledger/tree-head'] = () => ({ body: { tree_head: head, alerts_total: 0, leaves: 2 } });
    fake.routes['GET /api/ledger/tree-heads?limit=10'] = () => ({ body: { tree_heads: [head], more: false } });
    fake.routes['GET /api/ledger/alerts'] = () => ({ body: { total: 0, alerts: [] } });
    fake.routes['GET /api/custody/events?offset=0&limit=50'] = () => ({
      body: { events: [{ id: 11, event_type: 'report.generated', actor_id: 'USR-IO-4491', actor_role: 'IO', case_id: 'c1', document_id: 'd1', version_id: 'v1', client_ip: null, reason: null, details: {}, occurred_at: '2026-11-03T09:20:00Z', log_index: 1 }], more: false },
    });
    fake.routes['GET /api/ledger/proof/inclusion?index=1'] = () => ({ body: { index: 1, tree_size: 2, leaf_data: leaf1, leaf_hash: h1, proof: [h0], root_hash: root, tree_head: head } });
    renderRoutes('/audit', [{ path: '/audit', element: <LiveAuditPage /> }]);
    const user = userEvent.setup();
    expect(await screen.findByText('report.generated')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Check proof of entry 1' }));
    expect(await screen.findByText(/Entry 1 is in the log. The proof of 1 hashes leads to the root of the tree of 2 entries/)).toBeInTheDocument();
  });

  it('Admin: unlocks a user and asks for a role change through approvals', async () => {
    signInAs('ADMIN', 'USR-ADM-0001');
    const users = [
      { user_id: 'USR-ADM-0001', display_name: 'System Admin', role: 'ADMIN', disabled: false, mfa_enrolled: true, locked_until: null, created_at: '', password_changed_at: null },
      { user_id: 'USR-CLK-8821', display_name: 'A. Mehta', role: 'CLERK', disabled: false, mfa_enrolled: true, locked_until: '2999-01-01T00:00:00Z', created_at: '', password_changed_at: null },
    ];
    fake.routes['GET /api/admin/users'] = () => ({ body: users });
    fake.routes['POST /api/admin/users/USR-CLK-8821/unlock'] = () => {
      users[1] = { ...users[1], locked_until: null as unknown as string };
      return { body: { unlocked: true } };
    };
    fake.routes['POST /api/approvals'] = () => ({ status: 201, body: { id: 'a1' } });
    renderRoutes('/admin', [{ path: '/admin', element: <LiveAdminPage /> }]);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'Unlock' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Unlock' })).not.toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: 'Change role' }));
    await user.type(screen.getByLabelText('Reason'), 'Acting Supervisor for the night shift');
    await user.click(within(screen.getByRole('group', { name: /Change the role of USR-CLK-8821/ })).getByRole('button', { name: 'Ask for approval' }));
    await waitFor(() => expect(fake.called('POST /api/approvals')).toHaveLength(1));
    expect(JSON.parse(fake.called('POST /api/approvals')[0].body as string)).toEqual({
      action: 'role.grant', target: 'USR-CLK-8821', reason: 'Acting Supervisor for the night shift', params: { role: 'SUPERVISOR' },
    });
    expect(fake.called('POST /api/admin/users/USR-CLK-8821/role')).toHaveLength(0); // never directly
  });
});
