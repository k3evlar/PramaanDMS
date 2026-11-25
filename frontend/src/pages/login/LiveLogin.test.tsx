import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useSessionStore } from '../../store/sessionStore';
import { LiveLogin } from './LiveLogin';

// A tiny fake of the Phase 16 sign-in endpoints.
type Reply = { status?: number; body: unknown };
let routes: Record<string, (body: unknown) => Reply> = {};
let calls: Array<{
  method: string;
  url: string;
  headers: Record<string, string>;
  body: unknown;
  credentials?: string;
}> = [];

beforeEach(() => {
  routes = {};
  calls = [];
  useSessionStore.getState().signOut();
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init: RequestInit = {}) => {
      const method = init.method ?? 'GET';
      const body = init.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({
        method,
        url,
        headers: init.headers as Record<string, string>,
        body,
        credentials: init.credentials,
      });
      const h = routes[`${method} ${url}`];
      const r = h ? h(body) : { status: 404, body: { error: 'not_found', message: 'no route' } };
      return new Response(JSON.stringify(r.body), {
        status: r.status ?? 200,
        headers: { 'Content-Type': 'application/json' },
      });
    })
  );
});

afterEach(() => vi.unstubAllGlobals());

const ME = { user_id: 'USR-CLK-8821', display_name: 'A. Mehta', role: 'CLERK' };
const PASSWORD = 'aaaa-bbbb-cccc-1111'; // test-only, low entropy

async function passwordStep(
  user: ReturnType<typeof userEvent.setup>,
  name = 'USR-CLK-8821',
  password = PASSWORD
) {
  await user.type(screen.getByLabelText('User name'), name);
  await user.type(screen.getByLabelText('Password'), password);
  await user.click(screen.getByRole('button', { name: 'Continue' }));
}

describe('Live sign-in', () => {
  it('asks for the password, then the app code, and signs in with the account role', async () => {
    routes['POST /api/auth/login'] = () => ({ body: { next: 'mfa' } });
    routes['POST /api/auth/mfa'] = () => ({ body: ME });
    const onSignedIn = vi.fn();
    const user = userEvent.setup();
    render(<LiveLogin onSignedIn={onSignedIn} />);
    await passwordStep(user);
    await user.type(await screen.findByLabelText('Code'), '123456');
    expect(screen.queryByDisplayValue(PASSWORD)).not.toBeInTheDocument(); // not kept after the first step
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    await waitFor(() => expect(onSignedIn).toHaveBeenCalled());
    const s = useSessionStore.getState();
    expect(s.signedIn).toBe(true);
    expect(s.currentUser).toMatchObject({
      id: 'USR-CLK-8821',
      role: 'COURT_CLERK',
      name: 'A. Mehta',
    });
    expect(calls[0]).toMatchObject({
      body: { username: 'USR-CLK-8821', password: PASSWORD },
      credentials: 'same-origin',
    });
    expect(calls.every((c) => c.headers['X-Pramaan-CSRF'] === '1')).toBe(true);
  });

  it('shows the server message for a wrong password', async () => {
    routes['POST /api/auth/login'] = () => ({
      status: 401,
      body: { error: 'sign_in_failed', message: 'The user name or password is wrong.' },
    });
    const user = userEvent.setup();
    render(<LiveLogin onSignedIn={vi.fn()} />);
    await passwordStep(user, 'USR-IO-4491', 'wrong-password-99');
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The user name or password is wrong.'
    );
    expect(useSessionStore.getState().signedIn).toBe(false);
  });

  it('starts again when the account is locked during the code step', async () => {
    routes['POST /api/auth/login'] = () => ({ body: { next: 'mfa' } });
    routes['POST /api/auth/mfa'] = () => ({
      status: 429,
      body: {
        error: 'account_locked',
        message: 'Too many failed attempts. Wait 15 minutes, then try again.',
      },
    });
    const user = userEvent.setup();
    render(<LiveLogin onSignedIn={vi.fn()} />);
    await passwordStep(user);
    await user.type(await screen.findByLabelText('Code'), '000000');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many failed attempts');
    expect(screen.getByLabelText('Password')).toBeInTheDocument();
  });

  it('sets up the app on first sign-in and shows the backup codes before signing in', async () => {
    routes['POST /api/auth/login'] = () => ({ body: { next: 'enrol' } });
    routes['POST /api/auth/enrol/start'] = () => ({
      body: {
        secret: 'AAAABBBBCCCCDDDD',
        uri: 'otpauth://totp/x',
        qr_svg: '<svg xmlns="http://www.w3.org/2000/svg"></svg>',
      },
    });
    routes['POST /api/auth/enrol/confirm'] = () => ({
      body: { user: ME, backup_codes: ['abcde-fghjk', 'mnpqr-stuvw'] },
    });
    const onSignedIn = vi.fn();
    const user = userEvent.setup();
    render(<LiveLogin onSignedIn={onSignedIn} />);
    await passwordStep(user);
    const qr = await screen.findByAltText('QR code for the authenticator app');
    expect(qr.getAttribute('src')).toMatch(/^data:image\/svg\+xml/);
    expect(screen.getByLabelText('Setup key')).toHaveTextContent('AAAABBBBCCCCDDDD');
    await user.type(screen.getByLabelText('6-digit code'), '123456');
    await user.click(screen.getByRole('button', { name: 'Turn on and sign in' }));
    expect(await screen.findByText('abcde-fghjk')).toBeInTheDocument();
    expect(useSessionStore.getState().signedIn).toBe(false); // not until the codes are saved
    const go = screen.getByRole('button', { name: 'Continue' });
    expect(go).toBeDisabled();
    await user.click(screen.getByLabelText('I have saved these codes'));
    await user.click(go);
    expect(onSignedIn).toHaveBeenCalled();
    expect(useSessionStore.getState().currentUser.id).toBe('USR-CLK-8821');
  });
  it('after a reset, asks for a new password before signing in', async () => {
    routes['POST /api/auth/login'] = () => ({ body: { next: 'mfa' } });
    routes['POST /api/auth/mfa'] = () => ({ body: { ...ME, must_change_password: true } });
    routes['POST /api/auth/password'] = () => ({
      body: { other_sessions_ended: 0, signed_in: true },
    });
    routes['GET /api/auth/me'] = () => ({ body: { ...ME, must_change_password: false } });
    const onSignedIn = vi.fn();
    const user = userEvent.setup();
    render(<LiveLogin onSignedIn={onSignedIn} />);
    await passwordStep(user);
    await user.type(await screen.findByLabelText('Code'), '123456');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('Choose your own password')).toBeInTheDocument();
    expect(useSessionStore.getState().signedIn).toBe(false); // nothing opens before the change
    expect(onSignedIn).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText('Temporary password'), 'tmp-half-a-tmp-half-b');
    await user.type(screen.getByLabelText('New password'), 'dddd-eeee-ffff-2222');
    await user.type(screen.getByLabelText('New password again'), 'dddd-eeee-ffff-2222');
    await user.click(screen.getByRole('button', { name: 'Save and sign in' }));
    await waitFor(() => expect(onSignedIn).toHaveBeenCalled());
    expect(useSessionStore.getState().signedIn).toBe(true);
    expect(calls.find((c) => c.url === '/api/auth/password')?.body).toEqual({
      current_password: 'tmp-half-a-tmp-half-b',
      new_password: 'dddd-eeee-ffff-2222',
    });
  });
});
