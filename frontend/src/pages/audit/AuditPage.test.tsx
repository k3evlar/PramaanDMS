import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeEach, describe, expect, it } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import type { Role } from '../../types';
import { getDb, seedDatabase, setFixtureLoader } from '../../api/client';
import { tamperLedgerEntry } from '../../api/settings';
import { useSessionStore } from '../../store/sessionStore';
import { AuditPage } from './AuditPage';
import { AccessRequestsPage } from '../access/AccessRequestsPage';
import { SettingsPage } from '../settings/SettingsPage';

const fixture = (name: string) => new Uint8Array(readFileSync(resolve(__dirname, '../../../public/fixtures', name)));

function renderAt(path: string, element: React.ReactNode, role: Role) {
  useSessionStore.getState().signIn(role);
  const router = createMemoryRouter([{ path: path.split('?')[0], element }], { initialEntries: [path] });
  return render(<RouterProvider router={router} />);
}

beforeEach(async () => {
  setFixtureLoader(async (name) => fixture(name));
  await seedDatabase();
});

describe('Audit log page', () => {
  it('passes the integrity check, then fails at the tampered entry', async () => {
    const user = userEvent.setup();
    renderAt('/audit', <AuditPage />, 'AUDITOR');
    expect(await screen.findByRole('heading', { level: 1, name: 'Audit log' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /run chain integrity check/i }));
    expect(await screen.findByRole('heading', { name: 'Chain intact' }, { timeout: 15_000 })).toBeInTheDocument();

    const { seq } = await tamperLedgerEntry();
    await user.click(screen.getByRole('button', { name: /run chain integrity check/i }));
    expect(await screen.findByRole('heading', { name: `Integrity check failed at ledger entry #${seq}` }, { timeout: 15_000 })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: `Inspect entry #${seq}` })).toHaveAttribute('href', expect.stringContaining(`entry=${seq}`));
  }, 40_000); // re-hashes the whole ledger twice; the default 5 s is too short on a busy machine

  it('opens the entry drawer from ?entry= and shows both hashes', async () => {
    const db = await getDb();
    const first = db.audit[0];
    renderAt(`/audit?entry=${first.seq}`, <AuditPage />, 'AUDITOR');
    const dialog = await screen.findByRole('dialog', { name: `Ledger entry #${first.seq}` });
    await waitFor(() => expect(within(dialog).getByText(first.details)).toBeInTheDocument());
    expect(within(dialog).getAllByText(first.entryHash).length).toBeGreaterThan(0);
    expect(within(dialog).getByText(/prevHash is 64 zeros/)).toBeInTheDocument();
  });

  it('shows CSV export only to roles with export permission', async () => {
    renderAt('/audit', <AuditPage />, 'FORENSIC_ANALYST');
    await screen.findByRole('heading', { level: 1, name: 'Audit log' });
    expect(screen.queryByRole('button', { name: /export csv/i })).not.toBeInTheDocument();
  });
});

describe('Access requests page', () => {
  it('lets the SHO approve a pending request and records it in the ledger', async () => {
    const user = userEvent.setup();
    const before = (await getDb()).audit.length;
    renderAt('/access-requests', <AccessRequestsPage />, 'SHO');

    const approve = (await screen.findAllByRole('button', { name: /approve REQ-0003/i }))[0];
    await user.click(approve);
    const dialog = await screen.findByRole('dialog', { name: /approve access request REQ-0003/i });

    // A reason is required.
    await user.click(within(dialog).getByRole('button', { name: 'Approve access' }));
    expect(await within(dialog).findByText(/at least 5 characters/)).toBeInTheDocument();

    await user.type(within(dialog).getByLabelText(/reason for decision/i), 'Linked modus operandi');
    await user.click(within(dialog).getByRole('button', { name: 'Approve access' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    const db = await getDb();
    expect(db.accessRequests.find((r) => r.id === 'REQ-0003')).toMatchObject({ status: 'APPROVED', decisionReason: 'Linked modus operandi' });
    expect(db.audit).toHaveLength(before + 1);
    expect(db.audit[db.audit.length - 1]).toMatchObject({ action: 'ACCESS_APPROVED', target: 'REQ-0003' });
  });

  it('does not offer approve/deny to an IO', async () => {
    renderAt('/access-requests', <AccessRequestsPage />, 'IO');
    await screen.findByRole('heading', { level: 1, name: 'Access requests' });
    await waitFor(() => expect(screen.getAllByText('REQ-0003').length).toBeGreaterThan(0));
    expect(screen.queryByRole('button', { name: /approve/i })).not.toBeInTheDocument();
  });
});

describe('Settings demo tools', () => {
  it('tampers with a ledger entry after confirmation', async () => {
    const user = userEvent.setup();
    renderAt('/settings', <SettingsPage />, 'AUDITOR');
    await user.click(await screen.findByRole('button', { name: 'Tamper with a ledger entry' }));
    const dialog = await screen.findByRole('dialog', { name: /tamper with a ledger entry\?/i });
    await user.click(within(dialog).getByRole('button', { name: 'Edit the entry' }));
    expect(await screen.findByText(/was edited\. Its stored hash no longer matches/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /open the audit log/i })).toHaveAttribute('href', '/audit');
  });
});
