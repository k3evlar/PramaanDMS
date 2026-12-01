import { describe, expect, it, vi } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { renderRoutes, signInAs, installFakeBackend } from '../../test/fakeBackend';
import { useToastStore } from '../../components/ui/Toast';
import { verifyInclusion, leafHashHex } from '../../lib/merkle';
import { LiveDashboardPage } from './LiveDashboardPage';
import { LiveApprovalsPage } from './LiveApprovalsPage';
import { LiveAdminPage } from './LiveAdminPage';
import { LiveAuditPage } from './LiveAuditPage';
import { LiveSettingsPage } from './LiveSettingsPage';
import { LiveReportsPage } from './LiveReportsPage';
import { LiveToolsPage } from './LiveToolsPage';
import { LiveDocumentPage } from './LiveDocumentPage';
import { LiveRoleGuard } from '../../components/layout/LiveRoleGuard';

const fake = installFakeBackend();

const at = (path: string, element: React.ReactElement) => renderRoutes(path, [{ path, element }]);

const CASE = { id: 'c1', case_number: 'PRM-2026-1A2B3C4D', title: 'Theft at Hill Road', created_at: '2026-10-29T10:00:00Z', your_role: 'IO' };
const DOCS = [{ document_id: 'd1', case_id: 'c1', case_number: CASE.case_number, title: 'FIR 142/2026', doc_type: 'FIR', version_no: 1, uploaded_by: 'USR-IO-4491', uploaded_at: '2026-11-03T09:00:00Z' }];
const CHECK = { verification_id: 'ver1', document_id: 'd1', case_id: 'c1', case_number: CASE.case_number, title: 'FIR 142/2026', version_no: 1, created_by: 'USR-IO-4491', created_at: '2026-11-03T09:10:00Z', verdict: 'Tampered', severity: 'Major' };
const REPORT = { report_id: 'RP-ABCD-2345', kind: 'forensic', document_id: 'd1', version_no: 1, verification_id: 'ver1', pdf_sha256: 'c'.repeat(64), generated_by: 'USR-IO-4491', generated_at: '2026-11-03T09:20:00Z', key: { name: 'pramaan-seal', version: 1 }, document_title: 'FIR 142/2026', doc_type: 'FIR', case_number: CASE.case_number };
const QR_REQ = { id: 'q1', document_id: 'd1', case_number: CASE.case_number, title: 'FIR 142/2026', version_no: 1, requested_by: 'USR-IO-4491', reason: 'Court needs a copy on Monday', requested_at: '2026-11-03T08:00:00Z', status: 'open' };

// ---- dashboards: one per role, from real data -------------------------------------------------------

describe('Dashboard', () => {
  it('IO: my cases, recent uploads and checks', async () => {
    signInAs('IO');
    fake.routes['GET /api/cases'] = () => ({ body: [CASE] });
    fake.routes['GET /api/documents?limit=8'] = () => ({ body: DOCS });
    fake.routes['GET /api/verifications?limit=8'] = () => ({ body: [CHECK] });
    fake.routes['GET /api/qr-copy-requests'] = () => ({ body: [] });
    at('/dashboard', <LiveDashboardPage />);
    const mine = (await screen.findByRole('heading', { name: 'My cases' })).closest('section')!;
    expect(await within(mine).findByRole('link', { name: /PRM-2026-1A2B3C4D/ })).toHaveAttribute('href', '/cases/c1');
    const uploads = screen.getByRole('heading', { name: 'Recent uploads' }).closest('section')!;
    expect(await within(uploads).findByRole('link', { name: /FIR 142\/2026/ })).toHaveAttribute('href', '/documents/d1');
    const checks = screen.getByRole('heading', { name: 'Recent checks' }).closest('section')!;
    expect(await within(checks).findByText('Tampered (Major)')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Upload a document/ })).toHaveAttribute('href', '/upload');
    expect(document.body).not.toHaveTextContent(/demo data/i);
  });

  it('Supervisor: approvals, QR copy requests and recent Tampered checks', async () => {
    signInAs('SUPERVISOR');
    fake.routes['GET /api/approvals?status=pending'] = () => ({ body: [{ id: 'a1', action: 'role.grant', title: 'Grant the Supervisor or Admin role', target: 'USR-X', params: { role: 'SUPERVISOR' }, reason: 'Acting for the night shift', status: 'pending', requested_by: 'USR-ADM-0001', you_may_decide: true, you_asked: false }] });
    fake.routes['GET /api/qr-copy-requests'] = () => ({ body: [QR_REQ] });
    fake.routes['GET /api/verifications?limit=8&verdict=Tampered'] = () => ({ body: [CHECK] });
    fake.routes['GET /api/cases'] = () => ({ body: [{ ...CASE, your_role: 'SUPERVISOR' }] });
    at('/dashboard', <LiveDashboardPage />);
    const approvals = (await screen.findByRole('heading', { name: 'Approvals waiting for you', level: 2 })).closest('section')!;
    expect(await within(approvals).findByText(/Grant the Supervisor or Admin role for/)).toBeInTheDocument();
    expect(await screen.findByText(/Court needs a copy on Monday/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Issue' })).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Recent Tampered checks in my cases' })).toBeInTheDocument();
    expect(await screen.findByText('Tampered (Major)')).toBeInTheDocument();
  });

  it('Court Clerk: a verify shortcut and recent checks', async () => {
    signInAs('CLERK');
    fake.routes['GET /api/verifications?limit=8'] = () => ({ body: [CHECK] });
    fake.routes['GET /api/cases'] = () => ({ body: [] });
    at('/dashboard', <LiveDashboardPage />);
    expect(await screen.findByRole('link', { name: /Check a copy/ })).toHaveAttribute('href', '/verify');
    expect(await screen.findByText('Tampered (Major)')).toBeInTheDocument();
    expect(await screen.findByText(/You are not in any case yet/)).toBeInTheDocument();
  });

  it('Auditor: the latest tree head and the alerts', async () => {
    signInAs('AUDITOR');
    fake.routes['GET /api/ledger/tree-head'] = () => ({ body: { tree_head: { tree_size: 42, root_hash: 'd'.repeat(64), timestamp: '2026-11-03T10:00:00Z', key_name: 'pramaan-ledger', key_version: 1, algorithm: 'Ed25519', signature: 'x' }, alerts_total: 1, leaves: 42 } });
    fake.routes['GET /api/ledger/alerts'] = () => ({ body: { total: 1, alerts: [{ id: 1, kind: 'stalled_signer', details: {}, first_seen: '2026-11-03T09:00:00Z' }] } });
    at('/dashboard', <LiveDashboardPage />);
    expect(await screen.findByText('42 entries')).toBeInTheDocument();
    expect(screen.getByText('d'.repeat(64))).toBeInTheDocument();
    expect(await screen.findByText('stalled_signer')).toBeInTheDocument();
  });

  it('Auditor: says so when the log has no tree head yet', async () => {
    signInAs('AUDITOR');
    fake.routes['GET /api/ledger/tree-head'] = () => ({ status: 404, body: { error: 'no_tree_head', message: 'The log has no signed tree head yet.' } });
    fake.routes['GET /api/ledger/alerts'] = () => ({ body: { total: 0, alerts: [] } });
    at('/dashboard', <LiveDashboardPage />);
    expect(await screen.findByText(/The log has no signed tree head yet. The worker signs one/)).toBeInTheDocument();
  });

  it('Admin: a users summary and service health', async () => {
    signInAs('ADMIN');
    const u = (user_id: string, over = {}) => ({ user_id, display_name: user_id, role: 'IO', disabled: false, mfa_enrolled: true, locked_until: null, created_at: '', password_changed_at: null, ...over });
    fake.routes['GET /api/admin/users'] = () => ({ body: [u('a'), u('b', { disabled: true }), u('c', { locked_until: '2999-01-01T00:00:00Z' })] });
    fake.routes['GET /api/admin/health'] = () => ({ body: { ok: false, status: 'degraded', version: '0.3.0', checks: { postgres: { status: 'ok', latency_ms: 3 }, valkey: { status: 'fail', error: 'ConnectionError' } } } });
    at('/dashboard', <LiveDashboardPage />);
    expect(await screen.findByText('postgres')).toBeInTheDocument();
    expect(screen.getByText('A service is not answering')).toBeInTheDocument();
    expect(screen.getByText('not answering')).toBeInTheDocument();
    const stat = (label: string) => screen.getByText(label).closest('a')!;
    expect(stat('Accounts')).toHaveTextContent('3');
    expect(stat('Disabled')).toHaveTextContent('1');
    expect(stat('Locked')).toHaveTextContent('1');
  });

  it('shows an error box with a retry when the server fails', async () => {
    signInAs('CLERK');
    fake.routes['GET /api/verifications?limit=8'] = () => ({ status: 500, body: { error: 'internal_error', message: 'The server answered 500. Try again.' } });
    fake.routes['GET /api/cases'] = () => ({ body: [] });
    at('/dashboard', <LiveDashboardPage />);
    expect(await screen.findByText('Could not load the checks')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /retry|try again/i })).toBeInTheDocument();
  });
});

// ---- approvals --------------------------------------------------------------------------------------

describe('Approvals', () => {
  const req = (over = {}) => ({
    id: 'a1', action: 'role.grant', title: 'Grant the Supervisor or Admin role', target: 'USR-X', case_id: null, params: { role: 'SUPERVISOR' },
    reason: 'Acting for the night shift', status: 'pending', requested_by: 'USR-ADM-0001', requested_role: 'ADMIN', decided_by: null, decided_role: null,
    decision_note: null, created_at: '2026-11-03T09:00:00Z', expires_at: '2026-11-04T09:00:00Z', decided_at: null, executed_at: null,
    you_asked: false, you_may_decide: true, ...over,
  });

  it('a Supervisor approves a request that someone else asked for', async () => {
    signInAs('SUPERVISOR');
    fake.routes['GET /api/approvals'] = () => ({ body: [req()] });
    fake.routes['POST /api/approvals/a1/approve'] = () => ({ body: { id: 'a1' } });
    at('/approvals', <LiveApprovalsPage />);
    const user = userEvent.setup();
    expect(await screen.findByText(/Expires/)).toBeInTheDocument();
    await user.click(await screen.findByRole('button', { name: 'Approve' }));
    await waitFor(() => expect(fake.called('POST /api/approvals/a1/approve')).toHaveLength(1));
  });

  it('a person cannot approve their own request, and the screen says why', async () => {
    signInAs('ADMIN');
    fake.routes['GET /api/approvals'] = () => ({ body: [req({ you_asked: true, you_may_decide: false })] });
    at('/approvals', <LiveApprovalsPage />);
    expect(await screen.findByText(/You asked for this, so you cannot approve it/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Withdraw' })).toBeInTheDocument();
  });

  it('shows expiry and status, and the asker carries out an approved request once', async () => {
    signInAs('ADMIN');
    fake.routes['GET /api/approvals'] = () => ({ body: [req({ status: 'approved', you_asked: true, you_may_decide: false, decided_by: 'USR-SHO-1002' })] });
    fake.routes['POST /api/approvals/a1/execute'] = () => ({ body: { request: req({ status: 'done' }), result: { user_id: 'USR-X', role: 'SUPERVISOR', previous_role: 'IO' } } });
    at('/approvals', <LiveApprovalsPage />);
    expect(await screen.findByText('Approved, not carried out')).toBeInTheDocument();
    expect(screen.getByText(/Expires/)).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'Carry out' }));
    await waitFor(() => expect(fake.called('POST /api/approvals/a1/execute')).toHaveLength(1));
    expect(await screen.findByText(/previous role: IO/)).toBeInTheDocument();
  });

  it('an Admin asks for a role grant and the screen reminds that case membership stays as it was', async () => {
    signInAs('ADMIN');
    fake.routes['GET /api/approvals'] = () => ({ body: [] });
    fake.routes['POST /api/approvals'] = () => ({ status: 201, body: req() });
    at('/approvals', <LiveApprovalsPage />);
    const user = userEvent.setup();
    expect(await screen.findByText(/must be added to each case again/)).toBeInTheDocument();
    await user.type(screen.getByLabelText('User name'), 'USR-X');
    await user.type(screen.getByLabelText('Reason'), 'Acting for the night shift');
    await user.click(screen.getByRole('button', { name: 'Ask for approval' }));
    await waitFor(() => expect(fake.called('POST /api/approvals')).toHaveLength(1));
    expect(JSON.parse(fake.called('POST /api/approvals')[0].body as string)).toEqual({ action: 'role.grant', target: 'USR-X', reason: 'Acting for the night shift', params: { role: 'SUPERVISOR' } });
  });

  it('an IO is pointed to the document page for hold release and archive', async () => {
    signInAs('IO');
    fake.routes['GET /api/approvals'] = () => ({ body: [] });
    at('/approvals', <LiveApprovalsPage />);
    expect(await screen.findByText(/open the document and ask there/)).toBeInTheDocument();
    expect(await screen.findByText('There are no requests.')).toBeInTheDocument();
  });
});

// ---- admin ------------------------------------------------------------------------------------------

describe('Admin accounts', () => {
  const u = (user_id: string, over = {}) => ({ user_id, display_name: `Name of ${user_id}`, role: 'CLERK', disabled: false, mfa_enrolled: true, locked_until: null, created_at: '', password_changed_at: null, ...over });

  it('lists accounts with their status and explains that a role change does not change case membership', async () => {
    signInAs('ADMIN', 'USR-ADM-0001');
    fake.routes['GET /api/admin/users'] = () => ({ body: [u('USR-ADM-0001', { role: 'ADMIN' }), u('USR-A', { locked_until: '2999-01-01T00:00:00Z' }), u('USR-B', { disabled: true, mfa_enrolled: false })] });
    at('/admin', <LiveAdminPage />);
    expect(await screen.findByText('USR-A')).toBeInTheDocument();
    expect(screen.getByText(/A role change does not change case membership/)).toBeInTheDocument();
    expect(screen.getByText('Disabled')).toBeInTheDocument();
    expect(screen.getByText(/Locked until/)).toBeInTheDocument();
    expect(screen.getByText('Second factor not set up')).toBeInTheDocument();
    expect(screen.getByText(/This is your own account/)).toBeInTheDocument();
  });

  it('unlocks, disables and enables', async () => {
    signInAs('ADMIN', 'USR-ADM-0001');
    fake.routes['GET /api/admin/users'] = () => ({ body: [u('USR-A', { locked_until: '2999-01-01T00:00:00Z' }), u('USR-B', { disabled: true })] });
    fake.routes['POST /api/admin/users/USR-A/unlock'] = () => ({ body: { unlocked: true } });
    fake.routes['POST /api/admin/users/USR-A/disable'] = () => ({ body: { sessions_ended: 1 } });
    fake.routes['POST /api/admin/users/USR-B/enable'] = () => ({ body: { enabled: true } });
    at('/admin', <LiveAdminPage />);
    const user = userEvent.setup();
    await screen.findByText('USR-A');
    await user.click(screen.getByRole('button', { name: 'Unlock' }));
    await user.click(screen.getByRole('button', { name: 'Disable' }));
    await user.click(screen.getByRole('button', { name: 'Enable' }));
    await waitFor(() => expect(fake.called('POST /api/admin/users')).toHaveLength(3));
  });

  it('a Supervisor grant goes through approvals with a reason; an IO role is set at once', async () => {
    signInAs('ADMIN', 'USR-ADM-0001');
    fake.routes['GET /api/admin/users'] = () => ({ body: [u('USR-A')] });
    fake.routes['POST /api/approvals'] = () => ({ status: 201, body: { id: 'a9' } });
    fake.routes['POST /api/admin/users/USR-A/role'] = () => ({ body: { user_id: 'USR-A', role: 'IO', previous_role: 'CLERK' } });
    at('/admin', <LiveAdminPage />);
    const user = userEvent.setup();
    await screen.findByText('USR-A');
    await user.click(screen.getByRole('button', { name: 'Change role' }));
    await user.click(screen.getByRole('button', { name: 'Ask for approval' }));
    expect(fake.called('POST /api/approvals')).toHaveLength(0); // no reason yet
    await user.type(screen.getByLabelText('Reason'), 'Acting Supervisor for the night shift');
    await user.click(screen.getByRole('button', { name: 'Ask for approval' }));
    await waitFor(() => expect(fake.called('POST /api/approvals')).toHaveLength(1));
    expect(JSON.parse(fake.called('POST /api/approvals')[0].body as string)).toMatchObject({ action: 'role.grant', target: 'USR-A', params: { role: 'SUPERVISOR' } });
    await user.click(screen.getByRole('button', { name: 'Change role' }));
    await user.selectOptions(screen.getByLabelText('New role'), 'IO');
    await user.click(within(screen.getByRole('group', { name: /Change the role of USR-A/ })).getByRole('button', { name: 'Change role' }));
    await waitFor(() => expect(fake.called('POST /api/admin/users/USR-A/role')).toHaveLength(1));
  });

  it('is closed to every role but Admin', () => {
    signInAs('AUDITOR');
    renderRoutes('/admin', [{ path: '/admin', element: <LiveRoleGuard allow={(r) => r === 'ADMIN'}><LiveAdminPage /></LiveRoleGuard> }]);
    expect(screen.queryByRole('heading', { name: 'Accounts' })).not.toBeInTheDocument();
  });
});

// ---- audit ------------------------------------------------------------------------------------------

describe('Audit log', () => {
  const head = { tree_size: 3, root_hash: '', timestamp: '2026-11-03T10:00:00Z', key_name: 'pramaan-ledger', key_version: 1, algorithm: 'Ed25519', signature: 's' };

  const serve = () => {
    fake.routes['GET /api/ledger/tree-head'] = () => ({ body: { tree_head: { ...head, root_hash: 'e'.repeat(64) }, alerts_total: 0, leaves: 3 } });
    fake.routes['GET /api/ledger/tree-heads?limit=10'] = () => ({ body: { tree_heads: [{ ...head, root_hash: 'e'.repeat(64) }], more: false } });
    fake.routes['GET /api/ledger/alerts'] = () => ({ body: { total: 0, alerts: [] } });
    fake.routes['GET /api/custody/events?offset=0&limit=50'] = () => ({
      body: {
        events: [
          { id: 7, event_type: 'report.generated', actor_id: 'USR-IO-4491', actor_role: 'IO', case_id: 'c1', document_id: 'd1', version_id: 'v1', client_ip: '10.0.0.1', reason: null, details: {}, occurred_at: '2026-11-03T09:20:00Z', log_index: 2 },
          { id: 8, event_type: 'report.downloaded', actor_id: 'USR-CLK-8821', actor_role: 'CLERK', case_id: 'c1', document_id: 'd1', version_id: 'v1', client_ip: null, reason: null, details: {}, occurred_at: '2026-11-03T09:30:00Z', log_index: null },
        ],
        more: false,
      },
    });
  };

  it('shows custody events, the tree head and the alerts; an event not in the log yet says so', async () => {
    signInAs('AUDITOR');
    serve();
    at('/audit', <LiveAuditPage />);
    expect(await screen.findByText('report.generated')).toBeInTheDocument();
    expect(screen.getByText('not yet in the log')).toBeInTheDocument();
    expect(await screen.findByText('3 entries', { selector: 'dd' })).toBeInTheDocument();
    expect(screen.getByText('The checker has found no problem.')).toBeInTheDocument();
  });

  it('filters the custody events', async () => {
    signInAs('AUDITOR');
    serve();
    fake.routes['GET /api/custody/events?event_type=report.&offset=0&limit=50'] = () => ({ body: { events: [], more: false } });
    at('/audit', <LiveAuditPage />);
    const user = userEvent.setup();
    await screen.findByText('report.generated');
    await user.type(screen.getByLabelText('Event type'), 'report.');
    await user.click(screen.getByRole('button', { name: 'Apply filters' }));
    expect(await screen.findByText('No event matches.')).toBeInTheDocument();
  });

  it('runs a check of the log and reports the outcome', async () => {
    signInAs('AUDITOR');
    serve();
    fake.routes['POST /api/ledger/check'] = () => ({ body: { ok: true, complete: true, leaves_checked: 3, heads_checked: 1, late_entries: 0, new_alerts: 0, alerts_total: 0, problems: [], errors: [] } });
    at('/audit', <LiveAuditPage />);
    await userEvent.setup().click(await screen.findByRole('button', { name: /Run a check/ }));
    expect(await screen.findByText(/The check found no problem. It read 3 entries and 1 tree heads/)).toBeInTheDocument();
  });

  it('checks the inclusion proof of one entry in the browser, and catches a proof that does not fit', async () => {
    signInAs('AUDITOR');
    serve();
    const enc = (s: string) => new TextEncoder().encode(s);
    const sha = async (...p: Uint8Array[]) => {
      const all = new Uint8Array(p.reduce((n, x) => n + x.length, 0));
      let o = 0;
      for (const x of p) { all.set(x, o); o += x.length; }
      return new Uint8Array(await crypto.subtle.digest('SHA-256', all));
    };
    const hex = (b: Uint8Array) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
    const leaves = ['{"e":0}', '{"e":1}', '{"e":2}'];
    const h = await Promise.all(leaves.map((l) => sha(new Uint8Array([0]), enc(l))));
    const n01 = await sha(new Uint8Array([1]), h[0], h[1]);
    const root = await sha(new Uint8Array([1]), n01, h[2]);
    let proofOf2 = [hex(n01)];
    fake.routes['GET /api/ledger/proof/inclusion?index=2'] = () => ({ body: { index: 2, tree_size: 3, leaf_data: leaves[2], leaf_hash: hex(h[2]), proof: proofOf2, root_hash: hex(root), tree_head: { ...head, root_hash: hex(root) } } });
    at('/audit', <LiveAuditPage />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Entry number'), '2');
    await user.click(screen.getByRole('button', { name: 'Check the proof' }));
    expect(await screen.findByText(/Entry 2 is in the log. The proof of 1 hashes leads to the root of the tree of 3 entries/)).toBeInTheDocument();
    proofOf2 = [hex(h[0])]; // a proof from the wrong place
    await user.click(screen.getByRole('button', { name: 'Check the proof' }));
    expect(await screen.findByText(/did not check: The proof does not lead to the root hash/)).toBeInTheDocument();
  });

  it('a proof from an event row that does not fit its tree is reported, not trusted', async () => {
    signInAs('AUDITOR');
    serve();
    const leaf = '{"e":2}';
    const lh = await leafHashHex(leaf);
    fake.routes['GET /api/ledger/proof/inclusion?index=2'] = () => ({ body: { index: 2, tree_size: 1, leaf_data: leaf, leaf_hash: lh, proof: [], root_hash: lh, tree_head: { ...head, root_hash: lh } } });
    at('/audit', <LiveAuditPage />);
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Check proof of entry 2' }));
    expect(await screen.findByText(/did not check: The index is not inside the tree/)).toBeInTheDocument();
  });
});

describe('Merkle proof check', () => {
  it('accepts a leaf in a one-leaf tree and refuses a wrong leaf hash or a bad hash', async () => {
    const leaf = 'x';
    const lh = await leafHashHex(leaf);
    expect(await verifyInclusion(leaf, lh, 0, 1, [], lh)).toEqual({ ok: true });
    expect((await verifyInclusion('y', lh, 0, 1, [], lh)).ok).toBe(false);
    expect((await verifyInclusion(leaf, lh, 0, 1, ['zz'], lh)).ok).toBe(false);
    expect((await verifyInclusion(leaf, lh, 1, 1, [], lh)).ok).toBe(false);
  });
});

// ---- settings ---------------------------------------------------------------------------------------

describe('Settings', () => {
  const sessions = [
    { id: 's1', created_at: '2026-11-03T09:00:00Z', last_seen_at: '2026-11-03T09:10:00Z', client_ip: '10.0.0.1', current: true },
    { id: 's2', created_at: '2026-11-02T09:00:00Z', last_seen_at: '2026-11-02T09:10:00Z', client_ip: '10.0.0.2', current: false },
  ];

  it('lists sessions and ends another one with the password', async () => {
    signInAs('IO');
    fake.routes['GET /api/auth/sessions'] = () => ({ body: sessions });
    fake.routes['POST /api/auth/sessions/s2/end'] = () => ({ body: { ended: true } });
    at('/settings', <LiveSettingsPage />);
    const user = userEvent.setup();
    expect(await screen.findByText('This session')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'End this session' }));
    await user.type(screen.getByLabelText('Your password'), 'my-password-1234');
    await user.click(screen.getByRole('button', { name: 'End the session' }));
    await waitFor(() => expect(fake.called('POST /api/auth/sessions/s2/end')).toHaveLength(1));
    expect(JSON.parse(fake.called('POST /api/auth/sessions/s2/end')[0].body as string)).toEqual({ current_password: 'my-password-1234' });
  });

  it('changes the password', async () => {
    signInAs('IO');
    fake.routes['GET /api/auth/sessions'] = () => ({ body: sessions });
    fake.routes['POST /api/auth/password'] = () => ({ body: { other_sessions_ended: 1, signed_in: true } });
    at('/settings', <LiveSettingsPage />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Current password'), 'old-password-1234');
    await user.type(screen.getByLabelText('New password'), 'new-password-5678');
    await user.type(screen.getByLabelText('New password again'), 'new-password-5678');
    await user.click(screen.getByRole('button', { name: 'Change password' }));
    await waitFor(() => expect(fake.called('POST /api/auth/password')).toHaveLength(1));
  });

  it('renews backup codes and shows the new ones once', async () => {
    signInAs('CLERK');
    fake.routes['GET /api/auth/sessions'] = () => ({ body: sessions });
    fake.routes['POST /api/auth/backup-codes'] = () => ({ body: { backup_codes: ['aaaaa-bbbbb', 'ccccc-ddddd'] } });
    at('/settings', <LiveSettingsPage />);
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText('Code from your authenticator app'), '123456');
    await user.click(screen.getByRole('button', { name: 'Renew backup codes' }));
    expect(await screen.findByText('aaaaa-bbbbb')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'I have saved them' }));
    expect(screen.queryByText('aaaaa-bbbbb')).not.toBeInTheDocument();
  });

  it('shows an error when the sessions cannot be loaded', async () => {
    signInAs('IO');
    fake.routes['GET /api/auth/sessions'] = () => ({ status: 500, body: { error: 'x', message: 'The server answered 500. Try again.' } });
    at('/settings', <LiveSettingsPage />);
    expect(await screen.findByText('Could not load your sessions')).toBeInTheDocument();
  });
});

// ---- reports and tools -----------------------------------------------------------------------------

describe('Reports', () => {
  it('lists reports of my cases, downloads one and checks its signature', async () => {
    signInAs('CLERK');
    fake.routes['GET /api/reports'] = () => ({ body: [REPORT] });
    fake.routes['GET /api/reports/RP-ABCD-2345/download'] = () => ({ file: { name: 'forensic-report-RP-ABCD-2345.pdf' } });
    fake.routes['GET /api/reports/RP-ABCD-2345/verify'] = () => ({ body: { report_id: 'RP-ABCD-2345', ok: true, pdf_hash_ok: true, signature_ok: true, key: { name: 'pramaan-seal', version: 1 }, recomputed_pdf_sha256: 'c'.repeat(64), reasons: [] } });
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined);
    at('/reports', <LiveReportsPage />);
    const user = userEvent.setup();
    expect(await screen.findByText('RP-ABCD-2345')).toBeInTheDocument();
    expect(screen.getByText('Forensic report')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Download PDF' }));
    await waitFor(() => expect(click).toHaveBeenCalled());
    await user.click(screen.getByRole('button', { name: 'Check signature' }));
    expect(await screen.findByText(/Signature good. The stored PDF matches the signed manifest/)).toBeInTheDocument();
    click.mockRestore();
  });

  it('says when a report fails its check', async () => {
    signInAs('IO');
    fake.routes['GET /api/reports'] = () => ({ body: [REPORT] });
    fake.routes['GET /api/reports/RP-ABCD-2345/verify'] = () => ({ body: { report_id: 'RP-ABCD-2345', ok: false, pdf_hash_ok: false, signature_ok: true, key: { name: 'pramaan-seal', version: 1 }, recomputed_pdf_sha256: 'f'.repeat(64), reasons: ['the PDF does not match the SHA-256 in the manifest'] } });
    at('/reports', <LiveReportsPage />);
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Check signature' }));
    expect(await screen.findByText(/The check failed: the PDF does not match the SHA-256/)).toBeInTheDocument();
  });

  it('has an empty state', async () => {
    signInAs('IO');
    fake.routes['GET /api/reports'] = () => ({ body: [] });
    at('/reports', <LiveReportsPage />);
    expect(await screen.findByText('No report has been made in your cases yet.')).toBeInTheDocument();
  });
});

describe('Investigation tools', () => {
  it('links each document to its tamper window and says backdating checks arrive in Phase 25', async () => {
    signInAs('IO');
    fake.routes['GET /api/documents?limit=50'] = () => ({ body: DOCS });
    at('/investigation-tools', <LiveToolsPage />);
    expect(await screen.findByRole('link', { name: /FIR 142\/2026/ })).toHaveAttribute('href', '/documents/d1');
    expect(screen.getByText(/arrive in Phase 25/)).toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(/demo/i);
  });
});

// ---- the document page: report buttons and their role rules ---------------------------------------------

describe('Document page reports', () => {
  const VERSION = { id: 'v1', version_no: 1, sha256: 'a'.repeat(64), size_bytes: 1200, media_type: 'application/pdf', page_count: 1, original_name: 'fir.pdf', reason: null, uploaded_by: 'USR-IO-4491', uploaded_at: '2026-10-29T10:05:00Z', lock_mode: 'COMPLIANCE', retain_until: '2036-10-29T10:05:00Z' };
  const DOC = { id: 'd1', case_id: 'c1', doc_type: 'FIR', title: 'FIR 142/2026', created_by: 'USR-IO-4491', created_at: '2026-10-29T10:05:00Z', versions: [VERSION] };
  const serve = (reports: unknown[]) => {
    fake.routes['GET /api/documents/d1'] = () => ({ body: DOC });
    fake.routes['GET /api/documents/d1/ocr-jobs'] = () => ({ body: [] });
    fake.routes['GET /api/documents/d1/verifications'] = () => ({ body: [{ verification_id: 'ver1', version_no: 1, created_at: '2026-11-03T09:00:00Z', created_by: 'USR-IO-4491', verdict: 'Tampered', severity: 'Major' }] });
    fake.routes['GET /api/documents/d1/reports'] = () => ({ body: reports });
  };
  const open = (role: 'IO' | 'CLERK' | 'SUPERVISOR') => {
    signInAs(role);
    return renderRoutes('/documents/d1', [{ path: '/documents/:documentId', element: <LiveDocumentPage /> }]);
  };

  it('an IO has "Forensic report" on each check and "Section 63 draft" on the version', async () => {
    serve([]);
    open('IO');
    expect(await screen.findByRole('button', { name: 'Forensic report' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Section 63 draft' })).toBeInTheDocument();
    expect(screen.getByText(/the declarations and signatures stay blank/)).toBeInTheDocument();
  });

  it('makes a Section 63 draft and says the declarations are left blank', async () => {
    serve([]);
    fake.routes['POST /api/documents/d1/versions/1/section-63-draft'] = () => ({ status: 201, body: { ...REPORT, report_id: 'RP-WXYZ-6789', kind: 'section63', verification_id: null } });
    open('SUPERVISOR');
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Section 63 draft' }));
    await waitFor(() => expect(fake.called('POST /api/documents/d1/versions/1/section-63-draft')).toHaveLength(1));
  });

  it('a Court Clerk can make the forensic report but has no Section 63 draft button', async () => {
    serve([]);
    open('CLERK');
    expect(await screen.findByRole('button', { name: 'Forensic report' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Section 63 draft' })).not.toBeInTheDocument();
    expect(screen.queryByText(/declarations and signatures stay blank/)).not.toBeInTheDocument();
  });

  it('shows the existing report instead of a second button', async () => {
    serve([REPORT]);
    open('IO');
    expect(await screen.findAllByText(/RP-ABCD-2345/)).not.toHaveLength(0);
    expect(screen.queryByRole('button', { name: 'Forensic report' })).not.toBeInTheDocument();
  });

  it('shows the server refusal when the stored original fails its check', async () => {
    serve([]);
    fake.routes['POST /api/verifications/ver1/report'] = () => ({ status: 409, body: { error: 'original_check_failed', message: 'The stored original did not pass its hash and seal check, so no report was made. This is recorded.' } });
    open('IO');
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Forensic report' }));
    await waitFor(() => expect(useToastStore.getState().toasts.map((x) => x.message).join(' ')).toMatch(/did not pass its hash and seal check/));
  });
});
