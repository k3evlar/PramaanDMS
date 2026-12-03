import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { BackdatingPanel } from './BackdatingPanel';

const answer = (body: unknown) =>
  vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })));
afterEach(() => vi.unstubAllGlobals());

describe('date checks panel', () => {
  it('lists flags and the checks that could not be made', async () => {
    answer({
      document_id: 'd-1', version_no: 1, status: 'checked', note: 'x',
      flags: [{ rule: 'T1', severity: 'high', message: 'The date of incident (5 March 2026) is after the date of report (1 March 2026).', fields: ['date_of_incident', 'date_of_report'] }],
      not_checked: [{ rule: 'S1', reason: 'Needs a usable document date and a sealed version.' }],
    });
    render(<BackdatingPanel documentId="d-1" versionNo={1} />);
    expect(await screen.findByText(/is after the date of report/)).toBeInTheDocument();
    expect(screen.getByText('Could not check')).toBeInTheDocument();
    expect(screen.getByText(/Needs a usable document date/)).toBeInTheDocument();
  });

  it('says so when there is no problem', async () => {
    answer({ document_id: 'd-1', version_no: 1, status: 'checked', note: 'x', flags: [], not_checked: [] });
    render(<BackdatingPanel documentId="d-1" versionNo={1} />);
    expect(await screen.findByText('No date problems found.')).toBeInTheDocument();
  });
});
