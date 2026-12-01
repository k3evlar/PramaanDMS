import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { FolderArchive, Fingerprint, KeyRound, ScrollText, ShieldAlert, UploadCloud, Users } from 'lucide-react';
import { declineQrRequest, issueQrRequest, listCases, ROLE_LABELS, type BackendRole } from '../../api/live';
import {
  getLatestHead,
  getServiceHealth,
  listAlerts,
  listApprovals,
  listOpenQrRequests,
  listRecentChecks,
  listRecentDocuments,
  listUsers,
  type RecentCheck,
} from '../../api/staff';
import { useBackendRole, useSession } from '../../api/session';
import { ApiError } from '../../api/client';
import { errorMessage, useApi } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { StatCard } from '../../components/domain/StatCard';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { toast } from '../../components/ui/Toast';
import { Async, Panel } from './LivePanel';

const SIDE_LINK = 'inline-flex items-center gap-2 h-11 px-4 rounded-md text-body-md';

const verdictText = (c: RecentCheck) =>
  c.verdict ? `${c.verdict}${c.severity && c.severity !== 'None' ? ` (${c.severity})` : ''}` : 'Not finished';

const ChecksList: React.FC<{ checks: RecentCheck[] }> = ({ checks }) => (
  <ul className="divide-y divide-border">
    {checks.map((c) => (
      <li key={c.verification_id}>
        <Link to={`/verify/${c.verification_id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 min-h-11 hover:bg-canvas">
          <Badge variant={c.verdict === 'Tampered' ? 'altered' : c.verdict === 'Inconclusive' ? 'inconclusive' : 'neutral'}>{verdictText(c)}</Badge>
          <span className="text-body-md text-text">{c.title}</span>
          <span className="text-body-sm text-text-secondary">
            {c.case_number} · v{c.version_no} · {c.created_by} · <time dateTime={c.created_at}>{formatDateTimeIST(c.created_at)}</time>
          </span>
        </Link>
      </li>
    ))}
  </ul>
);

const MyCases: React.FC = () => {
  const cases = useApi(() => listCases(), []);
  return (
    <Panel id="my-cases" title="My cases" actions={<Link to="/cases" className="text-body-sm text-navy underline">All cases</Link>}>
      <Async state={cases} label="your cases" empty="You are not in any case yet. An Investigating Officer can add you to a case.">
        {(rows) => (
          <ul className="divide-y divide-border">
            {rows.slice(0, 6).map((c) => (
              <li key={c.id}>
                <Link to={`/cases/${c.id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 min-h-11 hover:bg-canvas">
                  <span className="font-mono text-code-md text-navy">{c.case_number}</span>
                  <span className="text-body-md">{c.title}</span>
                  <span className="text-body-sm text-text-secondary">{ROLE_LABELS[c.your_role] ?? c.your_role}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Async>
    </Panel>
  );
};

const RecentUploads: React.FC = () => {
  const docs = useApi(() => listRecentDocuments(8), []);
  return (
    <Panel id="recent-uploads" title="Recent uploads">
      <Async state={docs} label="the uploads" empty="Nothing has been uploaded to your cases yet.">
        {(rows) => (
          <ul className="divide-y divide-border">
            {rows.map((d) => (
              <li key={`${d.document_id}-${d.version_no}`}>
                <Link to={`/documents/${d.document_id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 min-h-11 hover:bg-canvas">
                  <span className="text-body-md text-text">{d.title}</span>
                  <span className="text-body-sm text-text-secondary">
                    {d.case_number} · v{d.version_no} · {d.uploaded_by} · <time dateTime={d.uploaded_at}>{formatDateTimeIST(d.uploaded_at)}</time>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Async>
    </Panel>
  );
};

const RecentChecks: React.FC<{ title?: string; verdict?: string; empty?: string }> = ({ title = 'Recent checks', verdict, empty }) => {
  const checks = useApi(() => listRecentChecks(8, verdict), [verdict]);
  return (
    <Panel id={`checks-${verdict ?? 'all'}`} title={title}>
      <Async state={checks} label="the checks" empty={empty ?? 'No copy has been checked in your cases yet.'}>
        {(rows) => <ChecksList checks={rows} />}
      </Async>
    </Panel>
  );
};

const IoDashboard: React.FC = () => (
  <>
    <div className="flex flex-wrap gap-3 mb-6">
      <Link to="/upload" className={`${SIDE_LINK} bg-navy text-surface hover:bg-navy-hover`}><UploadCloud className="w-4 h-4" aria-hidden="true" /> Upload a document</Link>
      <Link to="/verify" className={`${SIDE_LINK} border border-border text-navy hover:bg-canvas`}><Fingerprint className="w-4 h-4" aria-hidden="true" /> Check a copy</Link>
    </div>
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-x-6">
      <MyCases />
      <RecentUploads />
    </div>
    <RecentChecks />
    <QrRequestsPanel canDecide={false} />
  </>
);

const QrRequestsPanel: React.FC<{ canDecide: boolean }> = ({ canDecide }) => {
  const requests = useApi(() => listOpenQrRequests(), []);
  const [busy, setBusy] = useState<string | null>(null);
  const run = async (id: string, fn: () => Promise<unknown>, ok: string) => {
    setBusy(id);
    try {
      await fn();
      toast.success(ok);
      requests.reload();
    } catch (err) {
      toast.error(errorMessage(err), 'Not done');
    } finally {
      setBusy(null);
    }
  };
  return (
    <Panel
      id="qr-requests"
      title="QR-sealed copy requests"
      hint={canDecide ? 'Requests from Investigating Officers in your cases. Issuing checks the stored original first.' : 'Requests in your cases that a Supervisor has not decided yet.'}
    >
      <Async state={requests} label="the requests" empty="No request is waiting.">
        {(rows) => (
          <ul className="divide-y divide-border">
            {rows.map((r) => (
              <li key={r.id} className="py-2 flex flex-wrap items-center gap-x-3 gap-y-2">
                <Link to={`/documents/${r.document_id}`} className="text-body-md text-navy underline">{r.title}</Link>
                <span className="text-body-sm text-text-secondary">
                  {r.case_number} · v{r.version_no} · asked by {r.requested_by} on <time dateTime={r.requested_at}>{formatDateTimeIST(r.requested_at)}</time>: {r.reason}
                </span>
                {canDecide && (
                  <span className="flex gap-2">
                    <Button size="sm" disabled={busy === r.id} onClick={() => run(r.id, () => issueQrRequest(r.id), 'QR-sealed copy issued')}>Issue</Button>
                    <Button size="sm" variant="secondary" disabled={busy === r.id} onClick={() => run(r.id, () => declineQrRequest(r.id, 'Declined by the Supervisor'), 'Request declined')}>Decline</Button>
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </Async>
    </Panel>
  );
};

const SupervisorDashboard: React.FC = () => {
  const approvals = useApi(() => listApprovals('pending'), []);
  const toDecide = (approvals.data ?? []).filter((a) => a.you_may_decide);
  return (
    <>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
        <StatCard label="Approvals waiting for you" value={approvals.loading && !approvals.data ? '…' : toDecide.length} icon={KeyRound} to="/approvals" tone={toDecide.length > 0 ? 'inconclusive' : 'default'} />
        <StatCard label="Cases" value="Open" icon={FolderArchive} to="/cases" />
        <StatCard label="Check a copy" value="Verify" icon={Fingerprint} to="/verify" />
      </div>
      <Panel id="pending-approvals" title="Approvals waiting for you" actions={<Link to="/approvals" className="text-body-sm text-navy underline">Open approvals</Link>}>
        <Async state={approvals} label="the approvals" empty="Nothing is waiting for your decision.">
          {() =>
            toDecide.length === 0 ? (
              <p className="text-body-md text-text-secondary">Nothing is waiting for your decision.</p>
            ) : (
              <ul className="divide-y divide-border">
                {toDecide.map((a) => (
                  <li key={a.id} className="py-2 text-body-md">
                    {a.title} for <span className="font-mono">{a.target}</span>, asked by {a.requested_by}: {a.reason}
                  </li>
                ))}
              </ul>
            )
          }
        </Async>
      </Panel>
      <QrRequestsPanel canDecide />
      <RecentChecks title="Recent Tampered checks in my cases" verdict="Tampered" empty="No check in your cases has found a change." />
      <MyCases />
    </>
  );
};

const ClerkDashboard: React.FC = () => (
  <>
    <div className="flex flex-wrap gap-3 mb-6">
      <Link to="/verify" className={`${SIDE_LINK} bg-navy text-surface hover:bg-navy-hover`}><Fingerprint className="w-4 h-4" aria-hidden="true" /> Check a copy</Link>
      <Link to="/reports" className={`${SIDE_LINK} border border-border text-navy hover:bg-canvas`}>Reports</Link>
    </div>
    <RecentChecks />
    <MyCases />
  </>
);

const AuditorDashboard: React.FC = () => {
  const head = useApi(() => getLatestHead(), []);
  const alerts = useApi(() => listAlerts(), []);
  const noHead = head.error instanceof ApiError && head.error.status === 404;
  return (
    <>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
        <StatCard label="Entries in the log" value={head.data ? head.data.leaves : noHead ? 0 : '…'} icon={ScrollText} to="/audit" />
        <StatCard label="Log alerts" value={alerts.data ? alerts.data.total : alerts.error ? '?' : '…'} icon={ShieldAlert} to="/audit" tone={(alerts.data?.total ?? 0) > 0 ? 'altered' : 'default'} />
        <StatCard label="Open the log" value="Audit" icon={ScrollText} to="/audit" />
      </div>
      <Panel id="tree-head" title="Latest signed tree head" actions={<Link to="/audit" className="text-body-sm text-navy underline">Open the log</Link>}>
        {noHead ? (
          <p className="text-body-md text-text-secondary">The log has no signed tree head yet. The worker signs one after the first events.</p>
        ) : (
          <Async state={head} label="the tree head" empty="The log has no signed tree head yet.">
            {(h) => (
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2 text-body-md">
                <div><dt className="text-label-caps text-text-secondary">Size</dt><dd>{h.tree_head.tree_size} entries</dd></div>
                <div><dt className="text-label-caps text-text-secondary">Signed</dt><dd><time dateTime={h.tree_head.timestamp}>{formatDateTimeIST(h.tree_head.timestamp)}</time></dd></div>
                <div className="sm:col-span-2 min-w-0"><dt className="text-label-caps text-text-secondary">Root hash</dt><dd className="font-mono text-code-md break-all">{h.tree_head.root_hash}</dd></div>
              </dl>
            )}
          </Async>
        )}
      </Panel>
      <Panel id="alerts" title="Alerts from the log checker">
        <Async state={alerts} label="the alerts" empty="The checker has found no problem." isEmpty={(a) => a.alerts.length === 0}>
          {(a) => (
            <ul className="divide-y divide-border">
              {a.alerts.slice(0, 5).map((x) => (
                <li key={x.id} className="py-2 text-body-md">
                  <span className="font-medium">{x.kind}</span>{' '}
                  <span className="text-body-sm text-text-secondary">first seen <time dateTime={x.first_seen}>{formatDateTimeIST(x.first_seen)}</time></span>
                </li>
              ))}
            </ul>
          )}
        </Async>
      </Panel>
    </>
  );
};

const AdminDashboard: React.FC = () => {
  const users = useApi(() => listUsers(), []);
  const health = useApi(() => getServiceHealth(), []);
  const list = users.data ?? [];
  const locked = list.filter((u) => u.locked_until && new Date(u.locked_until) > new Date()).length;
  return (
    <>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-6">
        <StatCard label="Accounts" value={users.data ? list.length : '…'} icon={Users} to="/admin" />
        <StatCard label="Disabled" value={users.data ? list.filter((u) => u.disabled).length : '…'} icon={Users} to="/admin" />
        <StatCard label="Locked" value={users.data ? locked : '…'} icon={Users} to="/admin" tone={locked > 0 ? 'inconclusive' : 'default'} />
      </div>
      <Panel id="health" title="Service health" hint="The same check as the health page, run now. Names and status only." actions={<Button size="sm" variant="secondary" onClick={health.reload}>Check again</Button>}>
        <Async state={health} label="the service health" empty="No health answer.">
          {(h) => (
            <>
              <p className="text-body-md mb-2">
                Overall: <Badge variant={h.ok ? 'identical' : 'altered'}>{h.ok ? 'All services answered' : 'A service is not answering'}</Badge>{' '}
                <span className="text-body-sm text-text-secondary">version {h.version}</span>
              </p>
              <ul className="divide-y divide-border">
                {Object.entries(h.checks).map(([name, c]) => (
                  <li key={name} className="py-2 flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="font-mono text-code-md">{name}</span>
                    <Badge variant={c.status === 'ok' ? 'identical' : 'altered'}>{c.status === 'ok' ? 'ok' : 'not answering'}</Badge>
                    {c.latency_ms !== undefined && <span className="text-body-sm text-text-secondary">{c.latency_ms} ms</span>}
                  </li>
                ))}
              </ul>
            </>
          )}
        </Async>
      </Panel>
      <p className="text-body-md"><Link to="/admin" className="text-navy underline">Manage accounts</Link>. An Admin manages accounts and never sees case documents.</p>
    </>
  );
};

const BY_ROLE: Record<BackendRole, React.FC> = {
  IO: IoDashboard,
  SUPERVISOR: SupervisorDashboard,
  CLERK: ClerkDashboard,
  AUDITOR: AuditorDashboard,
  ADMIN: AdminDashboard,
};

/** The first screen after sign-in: real data from the server, a different one for each role. */
export const LiveDashboardPage: React.FC = () => {
  const role = useBackendRole();
  const { user } = useSession();
  const Body = BY_ROLE[role];
  return (
    <>
      <PageHeader title="Dashboard" description={`${user.name}, ${ROLE_LABELS[role]}. Everything here is read from the server now.`} />
      <Body />
    </>
  );
};
