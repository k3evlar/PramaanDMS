import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import { seedDatabase, setFixtureLoader } from '../../api/client';
import { useSessionStore } from '../../store/sessionStore';
import { useDbStore } from '../../store/dbStore';
import { UploadPage } from './UploadPage';

// jsdom's Web Crypto cannot digest jsdom-realm buffers; the hash itself is covered by lib tests.
vi.mock('../../lib/hash', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../lib/hash')>();
  return {
    ...actual,
    hashFile: vi.fn(async (file: File, onProgress?: (n: number) => void) => {
      onProgress?.(1);
      return { sha256: 'c0ffee'.padEnd(64, '0'), size: file.size };
    }),
  };
});

const fixture = (name: string) => new Uint8Array(readFileSync(resolve(__dirname, '../../../public/fixtures', name)));

beforeAll(async () => {
  setFixtureLoader(async (name) => fixture(name));
  URL.createObjectURL = vi.fn(() => 'blob:preview');
  URL.revokeObjectURL = vi.fn();
});

beforeEach(async () => {
  await seedDatabase();
  useSessionStore.getState().signIn('IO');
});

function renderWizard() {
  const router = createMemoryRouter(
    [
      { path: '/upload', element: <UploadPage /> },
      { path: '/dashboard', element: <p>Dashboard</p> },
    ],
    { initialEntries: ['/upload'] }
  );
  const view = render(<RouterProvider router={router} />);
  return { router, ...view };
}

async function chooseFile(container: HTMLElement, file: File) {
  await screen.findByRole('button', { name: /choose the document to seal/i });
  const input = container.querySelector<HTMLInputElement>('input[type="file"]');
  if (!input) throw new Error('file input missing');
  fireEvent.change(input, { target: { files: [file] } });
  const next = screen.getByRole('button', { name: 'Continue' });
  await waitFor(() => expect(next).toBeEnabled());
  return next;
}

describe('Upload & Seal wizard', () => {
  it('blocks Proceed until every low-confidence OCR field is confirmed, then seals', async () => {
    const user = userEvent.setup();
    const { container } = renderWizard();
    const pdf = new File([new Uint8Array([0x25, 0x50, 0x44, 0x46, 0x2d, 0x31, 0x2e, 0x37])], 'FIR_scan.pdf', { type: 'application/pdf' });
    await user.click(await chooseFile(container, pdf));

    await screen.findByRole('heading', { name: /review extracted fields/i });
    await user.selectOptions(screen.getByLabelText(/associated case/i), 'CR-2026-0891');

    const proceed = screen.getByRole('button', { name: /proceed to review/i });
    const confirms = screen.getAllByRole('checkbox', { name: /i checked this value/i });
    expect(confirms.length).toBeGreaterThan(0);
    expect(proceed).toBeDisabled();
    expect(screen.getByText(/low-confidence field/)).toBeInTheDocument();

    // Confirm all but one: still blocked.
    for (const box of confirms.slice(0, -1)) await user.click(box);
    expect(proceed).toBeDisabled();

    // Editing the last one counts as confirming it.
    const lastRow = confirms[confirms.length - 1].closest('li');
    if (!lastRow) throw new Error('row missing');
    await user.type(within(lastRow).getByRole('textbox'), ' (checked)');
    expect(confirms[confirms.length - 1]).toBeChecked();
    expect(proceed).toBeEnabled();

    await user.click(proceed);
    await screen.findByRole('heading', { name: /review and seal/i });
    const sealButton = screen.getByRole('button', { name: /seal document/i });
    expect(sealButton).toBeDisabled();
    await user.click(screen.getByRole('checkbox', { name: /i confirm this is the original record/i }));
    await user.click(sealButton);

    await screen.findByRole('heading', { name: /document sealed/i });
    const docs = useDbStore.getState().data?.documents ?? [];
    const sealed = docs[docs.length - 1];
    expect(sealed.fileName).toBe('FIR_scan.pdf');
    expect(sealed.caseId).toBe('CR-2026-0891');
    expect(sealed.fields.filter((f) => f.confirmedByUser).length).toBe(confirms.length);
    expect(screen.getByRole('link', { name: /verify a copy/i })).toHaveAttribute('href', `/verify?doc=${sealed.id}`);
  });

  it('parses .txt fields, matches the case by FIR number, and notes duplicates without blocking', async () => {
    const user = userEvent.setup();
    const { container } = renderWizard();
    const bytes = fixture('FIR_214_2026_original.txt');
    const txt = new File([bytes], 'FIR_214_2026_original.txt', { type: 'text/plain' });
    // Pretend the mocked hash matches the seeded FIR 214 original.
    const db = useDbStore.getState().data;
    const original = db?.documents.find((d) => d.fileName === 'FIR_214_2026_original.txt');
    const { hashFile } = await import('../../lib/hash');
    vi.mocked(hashFile).mockResolvedValueOnce({ sha256: original?.sha256 ?? '', size: bytes.length });

    const next = await chooseFile(container, txt);
    expect(await screen.findByText(/sealing again creates a separate record/i)).toBeInTheDocument();
    await user.click(next);

    await screen.findByText(/parsed from text/i);
    expect(screen.getByLabelText(/associated case/i)).toHaveValue('CR-2026-0891');
    expect(screen.getByText('12/08/2026 21:30 IST')).toBeInTheDocument();
    expect(screen.queryAllByRole('checkbox', { name: /i checked this value/i })).toHaveLength(0);
    expect(screen.getByRole('button', { name: /proceed to review/i })).toBeEnabled();
  });

  it('saves a draft and offers to resume it', async () => {
    const user = userEvent.setup();
    const { container, unmount } = renderWizard();
    const txt = new File([fixture('FIR_214_2026_reformatted.txt')], 'FIR_214_2026_reformatted.txt', { type: 'text/plain' });
    await user.click(await chooseFile(container, txt));
    await user.click(screen.getByRole('button', { name: /save draft/i }));
    await waitFor(() => expect(useDbStore.getState().data?.uploadDraft?.fileName).toBe('FIR_214_2026_reformatted.txt'));
    unmount();

    renderWizard();
    await user.click(await screen.findByRole('button', { name: /resume draft/i }));
    expect(await screen.findByRole('heading', { name: /review extracted fields/i })).toBeInTheDocument();
  });

  it('asks before leaving with unsaved changes', async () => {
    const user = userEvent.setup();
    const { container, router } = renderWizard();
    const txt = new File([fixture('FIR_214_2026_original.txt')], 'FIR_214_2026_original.txt', { type: 'text/plain' });
    await chooseFile(container, txt);

    await router.navigate('/dashboard');
    const dialog = await screen.findByRole('dialog', { name: /leave without saving/i });
    await user.click(within(dialog).getByRole('button', { name: /stay on this page/i }));
    expect(router.state.location.pathname).toBe('/upload');

    await router.navigate('/dashboard');
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: /leave without saving/i }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/dashboard'));
  });
});
