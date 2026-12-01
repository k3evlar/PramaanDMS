import React, { useState } from 'react';
import { renewBackupCodes, useSession } from '../../api/session';
import { endOwnSession, listOwnSessions, type OwnSession } from '../../api/staff';
import { errorMessage, useApi } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Field } from '../../components/ui/Field';
import { Input } from '../../components/ui/Input';
import { toast } from '../../components/ui/Toast';
import { ChangePassword } from '../settings/ChangePassword';
import { Async, Panel } from './LivePanel';

/** Settings for the signed-in account: profile, password, sessions and backup codes. Nothing here is demo data. */
export const LiveSettingsPage: React.FC = () => {
  const { user } = useSession();
  return (
    <>
      <PageHeader title="Settings" description="Your account on this server." />
      <Panel id="profile" title="Profile">
        <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3 text-body-md">
          <div><dt className="text-label-caps text-text-secondary">Name</dt><dd>{user.name}</dd></div>
          <div><dt className="text-label-caps text-text-secondary">Role</dt><dd>{user.roleTitle}</dd></div>
          <div><dt className="text-label-caps text-text-secondary">User ID</dt><dd className="font-mono text-code-md">{user.id}</dd></div>
        </dl>
        <p className="mt-3 text-body-sm text-text-secondary">Your name, user ID and role come from your account. An Admin changes them.</p>
      </Panel>
      <div className="mb-6"><ChangePassword /></div>
      <Sessions />
      <BackupCodes />
    </>
  );
};

const Sessions: React.FC = () => {
  const sessions = useApi(() => listOwnSessions(), []);
  const [ending, setEnding] = useState<OwnSession | null>(null);
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const end = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ending) return;
    setBusy(true);
    setProblem(null);
    try {
      await endOwnSession(ending.id, password);
      toast.success('That session was ended.');
      setEnding(null);
      setPassword('');
      sessions.reload();
    } catch (err) {
      setProblem(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel id="sessions" title="Where you are signed in" hint="Each place you are signed in. You can end any session except this one. Ending one asks for your password again.">
      <Async state={sessions} label="your sessions" empty="No other session is open.">
        {(rows) => (
          <ul className="divide-y divide-border">
            {rows.map((s) => (
              <li key={s.id} className="py-2 flex flex-wrap items-center gap-x-3 gap-y-2">
                <span className="text-body-md">
                  Since <time dateTime={s.created_at}>{formatDateTimeIST(s.created_at)}</time>, last used <time dateTime={s.last_seen_at}>{formatDateTimeIST(s.last_seen_at)}</time>
                  {s.client_ip ? `, from ${s.client_ip}` : ''}
                </span>
                {s.current ? (
                  <Badge variant="identical">This session</Badge>
                ) : (
                  <Button size="sm" variant="secondary" onClick={() => { setEnding(s); setPassword(''); setProblem(null); }}>End this session</Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Async>
      {ending && (
        <form onSubmit={end} aria-label="End a session" className="mt-4 flex flex-col sm:flex-row sm:items-end gap-3" noValidate>
          <Field label="Your password" error={problem ?? undefined} className="w-full sm:w-72">
            <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Button type="submit" isLoading={busy} disabled={!password}>End the session</Button>
          <Button type="button" variant="ghost" onClick={() => setEnding(null)}>Cancel</Button>
        </form>
      )}
    </Panel>
  );
};

const BackupCodes: React.FC = () => {
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);

  const renew = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      setCodes(await renewBackupCodes(code.trim()));
      setCode('');
    } catch (err) {
      setProblem(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel id="backup" title="Backup codes" hint="Backup codes let you sign in if you lose your phone. Each works once. Renewing makes ten new ones and cancels the old ones. It needs a fresh code from your authenticator app.">
      <form onSubmit={renew} aria-label="Renew backup codes" className="flex flex-col sm:flex-row sm:items-end gap-3" noValidate>
        <Field label="Code from your authenticator app" error={problem ?? undefined} className="w-full sm:w-72">
          <Input inputMode="numeric" autoComplete="one-time-code" maxLength={8} value={code} onChange={(e) => setCode(e.target.value)} />
        </Field>
        <Button type="submit" isLoading={busy} disabled={code.trim().length < 6}>Renew backup codes</Button>
      </form>
      {codes && (
        <div role="status" className="mt-4 bg-inconclusive-bg border border-inconclusive rounded-lg p-3">
          <p className="text-body-md font-medium text-inconclusive-text">Write these down now. They are shown once.</p>
          <ul className="mt-2 grid grid-cols-2 sm:grid-cols-5 gap-2 font-mono text-code-md">
            {codes.map((c) => <li key={c}>{c}</li>)}
          </ul>
          <Button size="sm" variant="secondary" className="mt-3" onClick={() => setCodes(null)}>I have saved them</Button>
        </div>
      )}
    </Panel>
  );
};
