import React, { useState } from 'react';
import { changePassword } from '../../api/session';
import { errorMessage } from '../../api/useApi';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/Input';
import { toast } from '../../components/ui/Toast';

/** Live mode (Phase 16): change the password. Needs the current one; other sessions end. */
export const ChangePassword: React.FC = () => {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [again, setAgain] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mismatch = again.length > 0 && next !== again;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (next !== again) return;
    setBusy(true);
    setError(null);
    try {
      const ended = await changePassword(current, next);
      setCurrent('');
      setNext('');
      setAgain('');
      toast.success(
        ended > 0
          ? `You were signed out on ${ended} other device(s).`
          : 'Use the new password from now on.',
        'Password changed'
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      aria-labelledby="password-title"
      className="bg-surface border border-border rounded-lg p-4 sm:p-5"
    >
      <h2 id="password-title" className="text-headline-md text-navy">
        Password
      </h2>
      <p className="text-body-md text-text-secondary mt-1">
        At least 12 characters. Any characters are allowed, including spaces. A long phrase is
        easier to remember than a short mix of symbols. Changing it signs you out on your other
        devices.
      </p>
      <form onSubmit={submit} className="mt-4 grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
        <div>
          <label htmlFor="pw-current" className="block text-body-md font-semibold mb-1">
            Current password
          </label>
          <Input
            id="pw-current"
            type="password"
            autoComplete="current-password"
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            required
          />
        </div>
        <div>
          <label htmlFor="pw-new" className="block text-body-md font-semibold mb-1">
            New password
          </label>
          <Input
            id="pw-new"
            type="password"
            autoComplete="new-password"
            value={next}
            onChange={(e) => setNext(e.target.value)}
            maxLength={128}
            required
          />
        </div>
        <div>
          <label htmlFor="pw-again" className="block text-body-md font-semibold mb-1">
            New password again
          </label>
          <Input
            id="pw-again"
            type="password"
            autoComplete="new-password"
            value={again}
            onChange={(e) => setAgain(e.target.value)}
            maxLength={128}
            required
            hasError={mismatch}
          />
        </div>
        {(error || mismatch) && (
          <p role="alert" className="sm:col-span-3 text-body-md text-altered-text">
            {mismatch ? 'The two new passwords differ.' : error}
          </p>
        )}
        <div className="sm:col-span-3">
          <Button type="submit" isLoading={busy} disabled={!current || !next || next !== again}>
            Change password
          </Button>
        </div>
      </form>
    </section>
  );
};
