import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PublicCheckPage } from './PublicCheckPage';

type Call = { method: string; url: string; credentials?: string; body: unknown };
let calls: Call[] = [];
let answers: Array<{ status: number; body: unknown }> = [];

const reply = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

beforeEach(() => {
  calls = [];
  answers = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      calls.push({ method: init.method ?? 'GET', url, credentials: init.credentials, body: init.body });
      if ((init.method ?? 'GET') === 'POST') return reply(202, { token: 'tok-abc', status: 'working' });
      const next = answers.shift() ?? { status: 200, body: { status: 'working' } };
      return reply(next.status, next.body);
    })
  );
});
afterEach(() => vi.unstubAllGlobals());

const photo = () => new File(['x'], 'IMG_0001.jpg', { type: 'image/jpeg' });

async function sendOnePhoto() {
  const user = userEvent.setup();
  render(<PublicCheckPage />);
  await user.upload(screen.getByLabelText('Choose photos or a PDF'), photo());
  expect(screen.getByText('1 file ready.')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Check this copy' }));
}

describe('public check page', () => {
  it('works without signing in: no cookies are sent, and only /api/public paths are used', async () => {
    answers = [{ status: 200, body: { status: 'done', outcome: 'match', message: 'This copy matches the sealed record.', copy_id: 'QC-ABCD-EFGH' } }];
    await sendOnePhoto();
    expect(await screen.findByText('This copy matches the sealed record.', undefined, { timeout: 4000 })).toBeInTheDocument();
    expect(screen.getByText('QC-ABCD-EFGH')).toBeInTheDocument();
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual(['POST /api/public/checks', 'GET /api/public/checks/tok-abc']);
    expect(calls.every((c) => c.credentials === 'omit')).toBe(true);
    expect(calls[0].body).toBeInstanceOf(FormData);
  });

  it('shows the fixed message for a critical change and nothing else the server might add', async () => {
    answers = [
      {
        status: 200,
        body: { status: 'done', outcome: 'critical_change', message: 'A critical field was changed.', copy_id: 'QC-ABCD-EFGH', field: 'fir_number', page: 1 },
      },
    ];
    await sendOnePhoto();
    expect(await screen.findByText('A critical field was changed.', undefined, { timeout: 4000 })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/fir_number|page 1/i);
  });

  it.each([
    ['qr_invalid', 'This QR code is not valid.'],
    ['no_qr', 'No QR code was found on this page.'],
    ['unreadable', 'We could not check this copy. Please take a clearer photo of the whole page.'],
  ])('shows the message for %s', async (outcome, message) => {
    answers = [{ status: 200, body: { status: 'done', outcome, message, copy_id: null } }];
    await sendOnePhoto();
    expect(await screen.findByText(message, undefined, { timeout: 4000 })).toBeInTheDocument();
  });

  it('shows the server message when a file is refused', async () => {
    const user = userEvent.setup();
    vi.stubGlobal('fetch', vi.fn(async () => reply(422, { error: 'file_not_accepted', message: 'This file could not be accepted. Send one photo, or one PDF, of the page.' })));
    render(<PublicCheckPage />);
    await user.upload(screen.getByLabelText('Choose photos or a PDF'), photo());
    await user.click(screen.getByRole('button', { name: 'Check this copy' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('This file could not be accepted.');
  });

  it('offers a camera and a file picker with the right inputs for a phone', () => {
    render(<PublicCheckPage />);
    const camera = screen.getByLabelText('Take a photo of the page');
    expect(camera).toHaveAttribute('capture', 'environment');
    expect(camera).toHaveAttribute('accept', 'image/*,application/pdf');
    expect(screen.getByRole('button', { name: /Take a photo/ })).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Check a paper copy' })).toBeInTheDocument();
  });

  it('can add several pages before checking', async () => {
    const user = userEvent.setup();
    render(<PublicCheckPage />);
    await user.upload(screen.getByLabelText('Choose photos or a PDF'), [photo(), photo()]);
    await waitFor(() => expect(screen.getByText('2 files ready.')).toBeInTheDocument());
  });
});
