import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { TamperWindowPanel } from './TamperWindowPanel';

type Call = { method: string; url: string };
let calls: Call[] = [];
let windowBody: unknown;

const CHECK = (kind: string, result: string, copy: string | null = null) => ({
  id: 'c', kind, result, checked_at: '2026-11-27T09:25:00.000000Z', copy_id: copy, custody_event_id: 1, verification_id: null,
});

const WINDOW = {
  document_id: 'd-1',
  copy_id: null,
  status: 'window',
  checks_total: 3,
  checks: [],
  window: {
    start: '2026-11-27T09:25:00.000000Z',
    end: '2026-11-27T09:40:00.000000Z',
    start_kind: 'checkpoint',
    start_check: CHECK('staff_verify', 'equivalent'),
    end_check: CHECK('public_verify', 'tampered', 'QC-ABCD-EFGH'),
    note: null,
  },
  events: [
    { id: 11, event_type: 'document.custody_viewed', label: 'Custody timeline viewed', actor_id: 'io.sharma', actor_role: 'IO', occurred_at: '2026-11-27T09:30:00.000000Z', document_id: 'd-1', copy_id: null, log: { status: 'proof_available', leaf_index: 4, tree_size: 9 } },
    { id: 12, event_type: 'document.viewed', label: 'Document opened', actor_id: 'clerk.a', actor_role: 'CLERK', occurred_at: '2026-11-27T09:35:00.000000Z', document_id: 'd-1', copy_id: null, log: { status: 'not_yet_in_the_log' } },
  ],
  events_truncated: false,
  users: [{ user_id: 'clerk.a', role: 'CLERK', events: 1 }, { user_id: 'io.sharma', role: 'IO', events: 1 }],
  other_actors: [{ actor_id: 'public', kind: 'public', events: 1 }],
  members_with_access: [{ user_id: 'io.sharma', role: 'IO', since: '2026-11-27T09:00:00.000000Z' }, { user_id: 'sho.a', role: 'SUPERVISOR', since: '2026-11-27T09:00:00.000000Z' }],
  note: null,
};

beforeEach(() => {
  calls = [];
  windowBody = WINDOW;
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      calls.push({ method: init.method ?? 'GET', url });
      const body = url.includes('/proofs/')
        ? { event_id: 11, index: 4, tree_size: 9, verified: { ok: true, message: 'Entry 4 is in the tree of size 9, and its head is signed.' } }
        : windowBody;
      return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
    })
  );
});
afterEach(() => vi.unstubAllGlobals());

describe('tamper window panel', () => {
  it('shows the window, the checks at each end, the people and the events', async () => {
    render(<TamperWindowPanel documentId="d-1" copies={['QC-ABCD-EFGH']} />);
    expect(await screen.findByText(/A change was found\. It can have happened between/)).toBeInTheDocument();
    expect(screen.getByText(/a copy checked by staff, found unchanged/)).toBeInTheDocument();
    expect(screen.getByText(/a copy checked on the public page, found a change \(copy QC-ABCD-EFGH\)/)).toBeInTheDocument();
    const people = screen.getByRole('list', { name: 'People in the window' });
    expect(within(people).getByText(/clerk\.a \(CLERK\)/)).toBeInTheDocument();
    expect(within(people).getByText(/io\.sharma \(IO\)/)).toBeInTheDocument();
    const events = screen.getByRole('list', { name: 'Events in the window' });
    expect(within(events).getByText('Custody timeline viewed')).toBeInTheDocument();
    expect(within(events).getByText('log #4, tree size 9')).toBeInTheDocument();
    expect(within(events).getByText('not yet in the log')).toBeInTheDocument();
    expect(screen.getByText(/sho\.a \(SUPERVISOR\)/)).toBeInTheDocument(); // a member who could have opened it
  });

  it('checks one log proof and shows the answer; an event not yet in the log has no button', async () => {
    const user = userEvent.setup();
    render(<TamperWindowPanel documentId="d-1" copies={[]} />);
    await screen.findByText(/A change was found/);
    expect(screen.getAllByRole('button', { name: 'Check log proof' })).toHaveLength(1);
    await user.click(screen.getByRole('button', { name: 'Check log proof' }));
    expect(await screen.findByText('Entry 4 is in the tree of size 9, and its head is signed.')).toBeInTheDocument();
    expect(calls.some((c) => c.url === '/api/documents/d-1/tamper-window/proofs/11')).toBe(true);
  });

  it('asks for the window of one copy when it is chosen', async () => {
    const user = userEvent.setup();
    render(<TamperWindowPanel documentId="d-1" copies={['QC-ABCD-EFGH']} />);
    await screen.findByText(/A change was found/);
    await user.selectOptions(screen.getByLabelText('Show the window for'), 'QC-ABCD-EFGH');
    await waitFor(() => expect(calls.some((c) => c.url === '/api/documents/d-1/tamper-window?copy_id=QC-ABCD-EFGH')).toBe(true));
  });

  it('says so when no check found a change', async () => {
    windowBody = { ...WINDOW, status: 'no_tampering_found', window: null, events: [], users: [], checks: [CHECK('copy_issue', 'equivalent', 'QC-ABCD-EFGH')], note: 'No check has found a change. The last check that found the document unchanged is listed above.' };
    render(<TamperWindowPanel documentId="d-1" copies={[]} />);
    expect(await screen.findByText(/No check has found a change/)).toBeInTheDocument();
    expect(screen.queryByRole('list', { name: 'Events in the window' })).toBeNull();
    expect(screen.getByRole('list', { name: 'Checks made' })).toBeInTheDocument();
  });

  it('says when the window starts at the seal', async () => {
    windowBody = { ...WINDOW, window: { ...WINDOW.window, start_kind: 'sealing', start_check: null, note: 'No earlier check found the document unchanged, so the window starts when the version was sealed.' } };
    render(<TamperWindowPanel documentId="d-1" copies={[]} />);
    expect(await screen.findByText(/No earlier check found the document unchanged/)).toBeInTheDocument();
  });
});
