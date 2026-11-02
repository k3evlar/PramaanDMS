import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { webcrypto } from 'node:crypto';
import { beforeAll, describe, expect, it } from 'vitest';
import { render, screen, within, fireEvent } from '@testing-library/react';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import { seedDatabase, setFixtureLoader } from '../../api/client';
import { useDbStore } from '../../store/dbStore';
import { useSessionStore } from '../../store/sessionStore';
import { VerificationResultPage } from './VerificationResultPage';
import { CompareViewer } from '../../components/domain/CompareViewer';

// jsdom has no SubtleCrypto; the seed hashes real fixtures.
if (!globalThis.crypto?.subtle) {
  Object.defineProperty(globalThis, 'crypto', { value: webcrypto, configurable: true });
}

const fixture = (name: string) => new Uint8Array(readFileSync(resolve(__dirname, '../../../public/fixtures', name)));

beforeAll(async () => {
  setFixtureLoader(async (name) => fixture(name));
  await seedDatabase();
  useSessionStore.getState().signIn('COURT_CLERK');
});

function renderResult(id: string) {
  const router = createMemoryRouter([{ path: '/verify/:verificationId', element: <VerificationResultPage /> }], {
    initialEntries: [`/verify/${id}`],
  });
  return render(<RouterProvider router={router} />);
}

describe('VerificationResultPage', () => {
  it('shows the seeded MATERIALLY_ALTERED verification of the court copy', async () => {
    const altered = useDbStore.getState().data?.verifications.find((v) => v.verdict === 'MATERIALLY_ALTERED');
    expect(altered).toBeDefined();
    renderResult(altered!.id);

    expect(await screen.findByRole('heading', { level: 2, name: /tampering \/ mutation detected/i })).toBeInTheDocument();
    expect(screen.getByRole('heading', { level: 1, name: new RegExp(`Verification result ${altered!.id}`) })).toBeInTheDocument();

    // Field matrix: the date row with its delta, and live tab counts.
    expect(screen.getAllByText('Date shifted +2 days').length).toBeGreaterThan(0);
    expect(screen.getByRole('tab', { name: 'Changed only (1)' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'Changed only (1)' }));
    const panel = screen.getByRole('tabpanel', { name: /changed only/i });
    expect(within(panel).getAllByText('Incident date & time').length).toBeGreaterThan(0);

    // Shown in the verdict banner and in the print-only report header.
    expect(screen.getAllByText(/automated aid to investigation under BSA §63 \(formerly IEA §65B\), not a judicial finding/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole('button', { name: /flag for formal inquiry/i })).toBeInTheDocument();
  });

  it('shows a not-found state for an unknown ID', async () => {
    renderResult('VER-9999');
    expect(await screen.findByText('Verification VER-9999 was not found')).toBeInTheDocument();
  });
});

describe('CompareViewer', () => {
  it('steps through differences with the "Diff N of M" control', () => {
    render(
      <CompareViewer
        originalText={'a: 1\nb: 2\nc: 3\nd: 4\n'}
        submittedText={'a: 1\nb: 9\nc: 3\nd: 8\n'}
        originalName="original.txt"
        submittedName="copy.txt"
      />
    );
    expect(screen.getByText('Diff 1 of 2')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Next difference' }));
    expect(screen.getByText('Diff 2 of 2')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Next difference' }));
    expect(screen.getByText('Diff 1 of 2')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Previous difference' }));
    expect(screen.getByText('Diff 2 of 2')).toBeInTheDocument();
  });

  it('reports no differences for identical text', () => {
    render(<CompareViewer originalText="x\n" submittedText="x\n" originalName="a" submittedName="b" />);
    expect(screen.getByText('No line differences')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Next difference' })).toBeDisabled();
  });
});
