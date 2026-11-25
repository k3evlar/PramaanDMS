import React, { useEffect, useRef, useState } from 'react';
import { KeyRound, Smartphone, ShieldCheck, Copy } from 'lucide-react';
import {
  enrolConfirm,
  enrolStart,
  finishSignIn,
  login,
  replaceTemporaryPassword,
  secondFactor,
  type Enrolment,
} from '../../api/session';
import { errorMessage } from '../../api/useApi';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/Input';
import type { UserSession } from '../../types';

type Step = 'password' | 'mfa' | 'enrol' | 'codes' | 'change';

interface Props {
  onSignedIn: () => void;
}

const Alert: React.FC<{ text: string | null }> = ({ text }) =>
  text ? (
    <p
      role="alert"
      className="text-body-md text-altered-text bg-altered-bg border border-altered/30 rounded-md px-3 py-2"
    >
      {text}
    </p>
  ) : null;

const Label: React.FC<{ htmlFor: string; children: React.ReactNode }> = ({ htmlFor, children }) => (
  <label htmlFor={htmlFor} className="block text-body-md font-semibold text-text mb-1">
    {children}
  </label>
);

/**
 * Live sign-in (Phase 16): user name and password, then a code from an authenticator app. On the
 * first sign-in the user sets up the app from a QR code and gets ten backup codes, shown once.
 */
export const LiveLogin: React.FC<Props> = ({ onSignedIn }) => {
  const [step, setStep] = useState<Step>('password');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [enrolment, setEnrolment] = useState<Enrolment | null>(null);
  const [done, setDone] = useState<{
    user: UserSession;
    backupCodes: string[];
    mustChange: boolean;
  } | null>(null);
  const [temporary, setTemporary] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [again, setAgain] = useState('');
  const [saved, setSaved] = useState(false);
  const codeRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (step === 'mfa' || step === 'enrol') codeRef.current?.focus();
  }, [step, enrolment]);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const restart = (message: string | null) => {
    setStep('password');
    setPassword('');
    setCode('');
    setEnrolment(null);
    setError(message);
  };

  const submitPassword = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const next = await login(username.trim(), password);
      setPassword('');
      if (next === 'enrol') setEnrolment(await enrolStart());
      setStep(next);
    });
  };

  const submitCode = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      try {
        if (step === 'mfa') {
          const r = await secondFactor(code.trim());
          if (r.mustChange) setStep('change');
          else onSignedIn();
        } else {
          setDone(await enrolConfirm(code.trim()));
          setStep('codes');
        }
      } catch (err) {
        setCode('');
        if (
          err instanceof Error &&
          'code' in err &&
          (err.code === 'session_expired' || err.code === 'account_locked')
        ) {
          restart(errorMessage(err));
          return;
        }
        throw err;
      }
    });
  };

  if (step === 'codes' && done) {
    return (
      <section
        aria-labelledby="codes-title"
        className="bg-surface border border-border rounded-lg p-6 max-w-lg"
      >
        <h2 id="codes-title" className="text-headline-sm text-navy flex items-center gap-2">
          <ShieldCheck className="w-5 h-5 text-teal" aria-hidden="true" /> Save your backup codes
        </h2>
        <p className="text-body-md text-text-secondary mt-2">
          Each code works once, in place of a code from the app, if you lose your phone. They are
          shown only now. Keep them somewhere safe, away from this device.
        </p>
        <ul
          aria-label="Backup codes"
          className="mt-4 grid grid-cols-2 gap-2 font-mono text-body-md"
        >
          {done.backupCodes.map((c) => (
            <li key={c} className="bg-canvas border border-border rounded px-2 py-1 text-center">
              {c}
            </li>
          ))}
        </ul>
        <div className="mt-4 flex flex-wrap gap-2">
          <Button
            variant="secondary"
            leftIcon={<Copy className="w-4 h-4" aria-hidden="true" />}
            onClick={() => void navigator.clipboard?.writeText(done.backupCodes.join('\n'))}
          >
            Copy codes
          </Button>
        </div>
        <label className="mt-4 flex items-center gap-2 text-body-md">
          <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} />I
          have saved these codes
        </label>
        <Button
          className="mt-4"
          disabled={!saved}
          onClick={() => {
            if (done.mustChange) {
              setStep('change');
              return;
            }
            finishSignIn(done.user);
            onSignedIn();
          }}
        >
          Continue
        </Button>
      </section>
    );
  }

  if (step === 'change') {
    const mismatch = again.length > 0 && newPassword !== again;
    const submitChange = (e: React.FormEvent) => {
      e.preventDefault();
      if (newPassword !== again) return;
      void run(async () => {
        try {
          await replaceTemporaryPassword(temporary, newPassword);
          setTemporary('');
          setNewPassword('');
          setAgain('');
          onSignedIn();
        } catch (err) {
          if (err instanceof Error && 'code' in err && err.code === 'session_expired') {
            restart(errorMessage(err));
            return;
          }
          throw err;
        }
      });
    };
    return (
      <form
        onSubmit={submitChange}
        aria-labelledby="change-title"
        className="bg-surface border border-border rounded-lg p-6 max-w-lg space-y-4"
      >
        <h2 id="change-title" className="text-headline-sm text-navy flex items-center gap-2">
          <KeyRound className="w-5 h-5 text-teal" aria-hidden="true" /> Choose your own password
        </h2>
        <p className="text-body-md text-text-secondary">
          Your account was reset, so you signed in with a temporary password. Choose a new one now.
          At least 12 characters; a long phrase is easiest to remember.
        </p>
        <Alert text={mismatch ? 'The two new passwords differ.' : error} />
        <div>
          <Label htmlFor="tmp-password">Temporary password</Label>
          <Input
            id="tmp-password"
            type="password"
            autoComplete="current-password"
            value={temporary}
            onChange={(e) => setTemporary(e.target.value)}
            required
          />
        </div>
        <div>
          <Label htmlFor="new-password">New password</Label>
          <Input
            id="new-password"
            type="password"
            autoComplete="new-password"
            value={newPassword}
            onChange={(e) => setNewPassword(e.target.value)}
            maxLength={128}
            required
          />
        </div>
        <div>
          <Label htmlFor="new-password-again">New password again</Label>
          <Input
            id="new-password-again"
            type="password"
            autoComplete="new-password"
            value={again}
            onChange={(e) => setAgain(e.target.value)}
            maxLength={128}
            required
            hasError={mismatch}
          />
        </div>
        <Button
          type="submit"
          isLoading={busy}
          disabled={!temporary || !newPassword || newPassword !== again}
        >
          Save and sign in
        </Button>
      </form>
    );
  }

  if (step === 'mfa' || step === 'enrol') {
    const enrol = step === 'enrol';
    return (
      <form
        onSubmit={submitCode}
        aria-labelledby="code-title"
        className="bg-surface border border-border rounded-lg p-6 max-w-lg space-y-4"
      >
        <h2 id="code-title" className="text-headline-sm text-navy flex items-center gap-2">
          <Smartphone className="w-5 h-5 text-teal" aria-hidden="true" />
          {enrol ? 'Set up your authenticator app' : 'Enter the code from your app'}
        </h2>
        {enrol && enrolment && (
          <div className="space-y-3">
            <p className="text-body-md text-text-secondary">
              This account needs a second step at every sign-in. Scan this QR code with an
              authenticator app (for example Google Authenticator, Microsoft Authenticator or
              FreeOTP), then type the 6-digit code it shows.
            </p>
            <img
              src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(enrolment.qr_svg)}`}
              alt="QR code for the authenticator app"
              className="w-48 h-48 border border-border rounded bg-white p-1"
            />
            <p className="text-body-sm text-text-secondary">
              Cannot scan? Enter this key in the app instead:{' '}
              <span className="font-mono text-text break-all" aria-label="Setup key">
                {enrolment.secret}
              </span>
            </p>
          </div>
        )}
        {!enrol && (
          <p className="text-body-md text-text-secondary">
            Open your authenticator app and type the 6-digit code for Pramaan DMS. Lost your phone?
            Type one of your backup codes.
          </p>
        )}
        <Alert text={error} />
        <div>
          <Label htmlFor="otp">{enrol ? '6-digit code' : 'Code'}</Label>
          <Input
            id="otp"
            ref={codeRef}
            value={code}
            onChange={(e) => setCode(e.target.value)}
            autoComplete="one-time-code"
            inputMode={enrol ? 'numeric' : 'text'}
            maxLength={16}
            required
            hasError={Boolean(error)}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <Button type="submit" isLoading={busy} disabled={!code.trim()}>
            {enrol ? 'Turn on and sign in' : 'Sign in'}
          </Button>
          <Button variant="ghost" onClick={() => restart(null)} disabled={busy}>
            Start again
          </Button>
        </div>
      </form>
    );
  }

  return (
    <form
      onSubmit={submitPassword}
      aria-labelledby="signin-title"
      className="bg-surface border border-border rounded-lg p-6 max-w-md space-y-4"
    >
      <h2 id="signin-title" className="text-headline-sm text-navy flex items-center gap-2">
        <KeyRound className="w-5 h-5 text-teal" aria-hidden="true" /> Sign in
      </h2>
      <Alert text={error} />
      <div>
        <Label htmlFor="username">User name</Label>
        <Input
          id="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          autoComplete="username"
          maxLength={64}
          required
        />
      </div>
      <div>
        <Label htmlFor="password">Password</Label>
        <Input
          id="password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
          maxLength={128}
          required
        />
      </div>
      <Button type="submit" isLoading={busy} disabled={!username.trim() || !password}>
        Continue
      </Button>
      <p className="text-body-sm text-text-secondary">
        Accounts are created by an administrator. Too many wrong attempts in a row lock the account
        for a while.
      </p>
    </form>
  );
};
