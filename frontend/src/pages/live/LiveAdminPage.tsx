import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Info } from 'lucide-react';
import { ROLE_LABELS, type BackendRole } from '../../api/live';
import {
  askApproval,
  disableUser,
  enableUser,
  listUsers,
  setUserRole,
  unlockUser,
  type AdminUser,
} from '../../api/staff';
import { useSession } from '../../api/session';
import { errorMessage, useApi } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/Input';
import { toast } from '../../components/ui/Toast';
import { Async, Panel } from './LivePanel';

const isLocked = (u: AdminUser) => Boolean(u.locked_until && new Date(u.locked_until) > new Date());
const ROLE_OPTIONS: BackendRole[] = ['IO', 'CLERK', 'AUDITOR', 'SUPERVISOR', 'ADMIN'];
const NEEDS_APPROVAL: BackendRole[] = ['SUPERVISOR', 'ADMIN'];

/** Accounts for the Admin: disable, enable, unlock, and ask for a role change. An Admin never sees case documents. */
export const LiveAdminPage: React.FC = () => {
  const users = useApi(() => listUsers(), []);
  const { user: me } = useSession();
  return (
    <>
      <PageHeader title="Accounts" description="Manage who can sign in. An Admin manages accounts and never sees case documents." />
      <p role="note" className="flex gap-2 items-start bg-canvas border border-border rounded-lg p-3 mb-6 text-body-md">
        <Info className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
        <span>
          <strong>A role change does not change case membership.</strong> A person with a new role must be added to each case again by an Investigating Officer or Supervisor of that case. Granting the Supervisor or Admin role also needs a second person to approve it, under <Link to="/approvals" className="underline text-navy">Approvals</Link>.
        </span>
      </p>
      <Panel id="users" title="Accounts">
        <Async state={users} label="the accounts" empty="There are no accounts.">
          {(rows) => (
            <ul className="divide-y divide-border">
              {rows.map((u) => <UserRow key={u.user_id} u={u} isMe={u.user_id === me.id} onChanged={users.reload} />)}
            </ul>
          )}
        </Async>
      </Panel>
    </>
  );
};

const UserRow: React.FC<{ u: AdminUser; isMe: boolean; onChanged: () => void }> = ({ u, isMe, onChanged }) => {
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const [role, setRole] = useState<BackendRole>('SUPERVISOR');
  const [reason, setReason] = useState('');
  const locked = isLocked(u);

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    try {
      await fn();
      toast.success(ok);
      onChanged();
    } catch (err) {
      toast.error(errorMessage(err), 'Not done');
    } finally {
      setBusy(false);
    }
  };

  const changeRole = () => {
    if (NEEDS_APPROVAL.includes(role)) {
      if (reason.trim().length < 10) return toast.error('Give a reason of at least 10 characters.', 'Reason needed');
      return run(async () => {
        await askApproval({ action: 'role.grant', target: u.user_id, reason: reason.trim(), params: { role } });
        setOpen(false);
        setReason('');
      }, `Asked. A different Supervisor or Admin must approve ${ROLE_LABELS[role]} for ${u.user_id}.`);
    }
    return run(async () => {
      await setUserRole(u.user_id, role);
      setOpen(false);
    }, `Role of ${u.user_id} is now ${ROLE_LABELS[role]}. Add them to each case again.`);
  };

  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-mono text-code-md text-navy">{u.user_id}</span>
        <span className="text-body-md">{u.display_name}</span>
        <Badge variant="primary">{ROLE_LABELS[u.role] ?? u.role}</Badge>
        {u.disabled && <Badge variant="altered">Disabled</Badge>}
        {locked && <Badge variant="inconclusive">Locked until {formatDateTimeIST(u.locked_until!)}</Badge>}
        {!u.mfa_enrolled && <Badge variant="neutral">Second factor not set up</Badge>}
      </div>
      {isMe ? (
        <p className="text-body-sm text-text-secondary mt-1">This is your own account. You cannot change it here.</p>
      ) : (
        <div className="flex flex-wrap gap-2 mt-2">
          {locked && <Button size="sm" disabled={busy} onClick={() => run(() => unlockUser(u.user_id), `${u.user_id} unlocked`)}>Unlock</Button>}
          {u.disabled ? (
            <Button size="sm" variant="secondary" disabled={busy} onClick={() => run(() => enableUser(u.user_id), `${u.user_id} enabled`)}>Enable</Button>
          ) : (
            <Button size="sm" variant="secondary" disabled={busy} onClick={() => run(() => disableUser(u.user_id), `${u.user_id} disabled and signed out everywhere`)}>Disable</Button>
          )}
          <Button size="sm" variant="ghost" aria-expanded={open} onClick={() => setOpen((o) => !o)}>Change role</Button>
        </div>
      )}
      {open && !isMe && (
        <div className="mt-3 grid grid-cols-1 md:grid-cols-3 gap-3 items-end" role="group" aria-label={`Change the role of ${u.user_id}`}>
          <label className="block text-body-sm text-text-secondary">
            New role
            <select className="mt-1 h-11 w-full rounded-md border border-border bg-surface px-2 text-body-md text-text" value={role} onChange={(e) => setRole(e.target.value as BackendRole)}>
              {ROLE_OPTIONS.filter((r) => r !== u.role).map((r) => <option key={r} value={r}>{ROLE_LABELS[r]}{NEEDS_APPROVAL.includes(r) ? ' (needs approval)' : ''}</option>)}
            </select>
          </label>
          {NEEDS_APPROVAL.includes(role) && (
            <label htmlFor={`reason-${u.user_id}`} className="block text-body-sm text-text-secondary">
              Reason
              <Input id={`reason-${u.user_id}`} className="mt-1" value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} placeholder="Acting Supervisor for the night shift" />
            </label>
          )}
          <Button size="sm" disabled={busy} onClick={changeRole}>{NEEDS_APPROVAL.includes(role) ? 'Ask for approval' : 'Change role'}</Button>
        </div>
      )}
    </li>
  );
};
