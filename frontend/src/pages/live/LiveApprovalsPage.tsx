import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Info } from 'lucide-react';
import {
  APPROVAL_ACTIONS,
  approveRequest,
  askApproval,
  cancelRequest,
  executeRequest,
  listApprovals,
  rejectRequest,
  type ApprovalItem,
  type ApprovalStatus,
} from '../../api/staff';
import { useBackendRole } from '../../api/session';
import { errorMessage, useApi } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { Badge, type BadgeVariant } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Field } from '../../components/ui/Field';
import { Input } from '../../components/ui/Input';
import { toast } from '../../components/ui/Toast';
import { Async, Panel } from './LivePanel';

const STATUS_TEXT: Record<ApprovalStatus, { label: string; variant: BadgeVariant; help: string }> = {
  pending: { label: 'Waiting for a second person', variant: 'inconclusive', help: 'A different person must approve or reject it.' },
  approved: { label: 'Approved, not carried out', variant: 'primary', help: 'The person who asked can carry it out once, before it expires.' },
  done: { label: 'Carried out', variant: 'identical', help: '' },
  rejected: { label: 'Rejected', variant: 'altered', help: '' },
  cancelled: { label: 'Withdrawn', variant: 'neutral', help: '' },
  expired: { label: 'Expired', variant: 'neutral', help: 'It was not decided and carried out in time. Ask again if it is still needed.' },
};

const ROLE_CHOICES = [
  { value: 'SUPERVISOR', label: 'Supervisor' },
  { value: 'ADMIN', label: 'Admin' },
];
const KEY_CHOICES = ['pramaan-kek', 'pramaan-seal', 'pramaan-ledger'];

interface Shown {
  title: string;
  lines: string[];
}

/** Two-person approvals: ask, approve, reject, cancel and carry out. The server enforces every rule; the screen explains them. */
export const LiveApprovalsPage: React.FC = () => {
  const role = useBackendRole();
  const list = useApi(() => listApprovals(), []);
  const [shown, setShown] = useState<Shown | null>(null);
  const canAsk = APPROVAL_ACTIONS.some((a) => a.askers.includes(role));

  return (
    <>
      <PageHeader
        title="Approvals"
        description="Some actions need two people: one asks and a different person approves. Nobody can approve their own request."
      />
      {shown && (
        <div role="status" className="bg-identical-bg border border-identical rounded-lg p-4 mb-6 text-body-md">
          <p className="font-medium text-identical-text">{shown.title}</p>
          {shown.lines.map((l) => <p key={l} className="mt-1 break-words">{l}</p>)}
          <p className="text-body-sm text-text-secondary mt-2">This is shown once. It is not stored on this screen.</p>
          <Button size="sm" variant="secondary" className="mt-2" onClick={() => setShown(null)}>Close</Button>
        </div>
      )}
      {canAsk ? (
        <AskForm onAsked={list.reload} />
      ) : (
        <p role="note" className="flex gap-2 items-start bg-canvas border border-border rounded-lg p-3 mb-6 text-body-md">
          <Info className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
          <span>
            To release a legal hold or archive a document, open the document and ask there. A Supervisor of the case then decides it here.
          </span>
        </p>
      )}
      <Panel id="requests" title="Requests" hint="Requests you asked for, and requests you may decide.">
        <Async state={list} label="the requests" empty="There are no requests.">
          {(rows) => (
            <ul className="divide-y divide-border">
              {rows.map((r) => <RequestRow key={r.id} item={r} onChanged={list.reload} onShow={setShown} />)}
            </ul>
          )}
        </Async>
      </Panel>
    </>
  );
};

const RequestRow: React.FC<{ item: ApprovalItem; onChanged: () => void; onShow: (s: Shown) => void }> = ({ item, onChanged, onShow }) => {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const st = STATUS_TEXT[item.status];

  const run = async (fn: () => Promise<Record<string, unknown>>, ok: string) => {
    setBusy(true);
    try {
      const out = await fn();
      toast.success(ok);
      const result = (out.result ?? out) as Record<string, unknown>;
      const lines = ['your_half', 'next_step', 'temporary_password', 'new_version', 'previous_role']
        .filter((k) => typeof result[k] === 'string' || typeof result[k] === 'number')
        .map((k) => `${k.replace(/_/g, ' ')}: ${String(result[k])}`);
      if (lines.length > 0) onShow({ title: ok, lines });
      onChanged();
    } catch (err) {
      toast.error(errorMessage(err), 'Not done');
    } finally {
      setBusy(false);
    }
  };

  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="text-body-md font-medium text-text">{item.title}</span>
        <Badge variant={st.variant}>{st.label}</Badge>
      </div>
      <p className="text-body-sm text-text-secondary mt-1">
        For <span className="font-mono">{item.target}</span>
        {item.params?.role ? ` (role ${item.params.role})` : ''}. Asked by {item.requested_by} on <time dateTime={item.created_at}>{formatDateTimeIST(item.created_at)}</time>.
        {' '}Reason: {item.reason}
      </p>
      <p className="text-body-sm text-text-secondary">
        {item.status === 'pending' || item.status === 'approved'
          ? <>Expires <time dateTime={item.expires_at}>{formatDateTimeIST(item.expires_at)}</time>. </>
          : null}
        {item.decided_by ? `Decided by ${item.decided_by}${item.decision_note ? `: ${item.decision_note}` : ''}. ` : ''}
        {item.executed_at ? <>Carried out <time dateTime={item.executed_at}>{formatDateTimeIST(item.executed_at)}</time>.</> : st.help}
      </p>
      {item.case_id && <Link to={`/cases/${item.case_id}`} className="text-body-sm text-navy underline">Open the case</Link>}

      {item.status === 'pending' && item.you_asked && (
        <p className="text-body-sm text-inconclusive-text mt-2">
          You asked for this, so you cannot approve it. A different person must decide it, so that no one acts alone.
        </p>
      )}
      <div className="flex flex-wrap items-end gap-2 mt-2">
        {item.status === 'pending' && item.you_may_decide && (
          <>
            <Field label="Note (optional)" className="w-full sm:w-64">
              <Input value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
            </Field>
            <Button size="sm" disabled={busy} onClick={() => run(() => approveRequest(item.id, note), 'Approved')}>Approve</Button>
            <Button size="sm" variant="secondary" disabled={busy} onClick={() => run(() => rejectRequest(item.id, note), 'Rejected')}>Reject</Button>
          </>
        )}
        {item.you_asked && item.status === 'approved' && (
          <Button size="sm" disabled={busy} onClick={() => run(() => executeRequest(item.id) as unknown as Promise<Record<string, unknown>>, 'Carried out')}>Carry out</Button>
        )}
        {item.you_asked && (item.status === 'pending' || item.status === 'approved') && (
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(() => cancelRequest(item.id), 'Withdrawn')}>Withdraw</Button>
        )}
      </div>
    </li>
  );
};

const AskForm: React.FC<{ onAsked: () => void }> = ({ onAsked }) => {
  const role = useBackendRole();
  const actions = APPROVAL_ACTIONS.filter((a) => a.askers.includes(role));
  const [action, setAction] = useState(actions[0]?.action ?? 'role.grant');
  const [target, setTarget] = useState('');
  const [grant, setGrant] = useState('SUPERVISOR');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const isKey = action === 'key.rotate';

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const t = isKey ? target || KEY_CHOICES[0] : target.trim();
    if (!t) return setProblem('Enter the user name the request is about.');
    if (reason.trim().length < 10) return setProblem('Give a reason of at least 10 characters.');
    setBusy(true);
    setProblem(null);
    try {
      await askApproval({ action, target: t, reason: reason.trim(), params: action === 'role.grant' ? { role: grant } : undefined });
      toast.success('Asked. A different Supervisor or Admin must approve it.', 'Request made');
      setReason('');
      setTarget('');
      onAsked();
    } catch (err) {
      setProblem(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel id="ask" title="Ask for an approval" hint="Granting the Supervisor or Admin role, resetting a password and second factor, and rotating a key need a second person.">
      <form onSubmit={submit} noValidate aria-label="Ask for an approval" className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <Field label="Action">
          <select className="h-11 w-full rounded-md border border-border bg-surface px-2 text-body-md" value={action} onChange={(e) => { setAction(e.target.value); setTarget(''); }}>
            {actions.map((a) => <option key={a.action} value={a.action}>{a.label}</option>)}
          </select>
        </Field>
        {isKey ? (
          <Field label="Key">
            <select className="h-11 w-full rounded-md border border-border bg-surface px-2 text-body-md" value={target || KEY_CHOICES[0]} onChange={(e) => setTarget(e.target.value)}>
              {KEY_CHOICES.map((k) => <option key={k} value={k}>{k}</option>)}
            </select>
          </Field>
        ) : (
          <Field label="User name">
            <Input value={target} maxLength={64} onChange={(e) => setTarget(e.target.value)} placeholder="USR-CLK-8821" />
          </Field>
        )}
        {action === 'role.grant' && (
          <Field label="Role to grant" helpText="A role change does not change case membership. The person must be added to each case again.">
            <select className="h-11 w-full rounded-md border border-border bg-surface px-2 text-body-md" value={grant} onChange={(e) => setGrant(e.target.value)}>
              {ROLE_CHOICES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
            </select>
          </Field>
        )}
        <Field label="Reason" error={problem ?? undefined} className="md:col-span-2">
          <Input value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} placeholder="Acting Supervisor for the night shift" />
        </Field>
        <div className="md:col-span-2">
          <Button type="submit" isLoading={busy}>Ask for approval</Button>
        </div>
      </form>
    </Panel>
  );
};
