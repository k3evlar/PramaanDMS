import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  FileStack,
  Lock,
  Fingerprint,
  BellRing,
  OctagonAlert,
  UploadCloud,
  KeyRound,
  ScrollText,
  BarChart3,
  Wrench,
  ArrowRight,
} from 'lucide-react';
import { getDashboardSummary, type DashboardSummary, type VerdictCounts } from '../../api/reports';
import { runIntegrityCheck, AUDIT_ACTION_LABELS } from '../../api/audit';
import { CASE_STATUS_LABELS, type CaseSummary } from '../../api/cases';
import { useSession } from '../../api/session';
import { errorMessage, useApi } from '../../api/useApi';
import { hasPermission, canSeeAccessRequests } from '../../store/sessionStore';
import { formatCount, formatDateTimeIST, formatOffsetHex, formatRelative, formatTimeIST, nowIST, percent } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { StatCard } from '../../components/domain/StatCard';
import { LedgerIntegrityWidget } from '../../components/domain/LedgerIntegrityWidget';
import { VerdictBadge } from '../../components/domain/VerdictBadge';
import { VERDICT_META, VERDICT_ORDER } from '../../components/domain/verdictMeta';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { Skeleton } from '../../components/ui/Skeleton';
import { ErrorState } from '../../components/ui/ErrorState';
import { Tabs } from '../../components/ui/Tabs';
import { toast } from '../../components/ui/Toast';
import type { AuditEntry, VerificationRecord } from '../../types';

function greeting(): string {
  const hour = Number(nowIST().slice(11, 13));
  if (hour < 12) return 'Good morning';
  if (hour < 17) return 'Good afternoon';
  return 'Good evening';
}

const plural = (n: number, word: string) => `${formatCount(n)} ${word}${n === 1 ? '' : 's'}`;

export const DashboardPage: React.FC = () => {
  const { user } = useSession();
  const { data, loading, error, reload } = useApi(() => getDashboardSummary(), []);
  const [checking, setChecking] = useState(false);
  const can = (p: Parameters<typeof hasPermission>[1]) => hasPermission(user.role, p);

  const runCheck = async () => {
    setChecking(true);
    try {
      const result = await runIntegrityCheck();
      if (result.ok) toast.success(`${plural(result.entriesChecked, 'entry')} verified.`, 'Ledger chain intact');
      else toast.error(`Chain breaks at entry #${result.brokenAtSeq}: ${result.reason}.`, 'Integrity check failed');
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setChecking(false);
    }
  };

  const firstName = user.name.replace(/^(Insp|SHO|SI)\.?\s+/, '');

  return (
    <>
      <PageHeader
        title={`${greeting()}, ${firstName}`}
        documentTitle="Dashboard"
        description={`${user.roleTitle} · ${user.station}. Sealed evidence, verification activity and ledger status.`}
        actions={
          <>
            {can('verify') && (
              <Link to="/verify" className="inline-flex items-center gap-2 h-[38px] px-3.5 rounded-md bg-navy text-surface text-body-md font-medium hover:bg-navy-hover">
                <Fingerprint className="w-4 h-4" aria-hidden="true" /> Verify document
              </Link>
            )}
            {can('upload') && (
              <Link to="/upload" className="inline-flex items-center gap-2 h-[38px] px-3.5 rounded-md border border-border bg-surface text-text text-body-md font-medium hover:bg-canvas">
                <UploadCloud className="w-4 h-4" aria-hidden="true" /> Upload &amp; seal
              </Link>
            )}
          </>
        }
      />

      {error ? (
        <ErrorState title="Could not load the dashboard" message={errorMessage(error)} onRetry={reload} />
      ) : loading || !data ? (
        <DashboardSkeleton />
      ) : (
        <DashboardBody data={data} role={user.role} onRunCheck={can('audit') ? runCheck : undefined} checking={checking} />
      )}
    </>
  );
};

const DashboardSkeleton: React.FC = () => (
  <div aria-busy="true" aria-label="Loading dashboard" className="space-y-6">
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
      {[0, 1, 2, 3].map((i) => (
        <Skeleton key={i} height={116} />
      ))}
    </div>
    <Skeleton height={96} />
    <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
      <Skeleton height={320} className="xl:col-span-2" />
      <Skeleton height={320} />
    </div>
  </div>
);

interface BodyProps {
  data: DashboardSummary;
  role: Parameters<typeof hasPermission>[0];
  onRunCheck?: () => void;
  checking: boolean;
}

const DashboardBody: React.FC<BodyProps> = ({ data, role, onRunCheck, checking }) => {
  const navigate = useNavigate();
  const can = (p: Parameters<typeof hasPermission>[1]) => hasPermission(role, p);
  const today = data.verdictsToday;
  const alerts = data.alteredUnflagged + data.pendingAccessRequests;

  const todayBreakdown = VERDICT_ORDER.filter((v) => today[v] > 0)
    .map((v) => `${today[v]} ${VERDICT_META[v].label.toLowerCase()}`)
    .join(' · ');

  return (
    <div className="space-y-6">
      <section aria-label="Key figures" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard label="Sealed documents" value={formatCount(data.totalDocuments)} detail={`${formatCount(data.documentsLast7Days)} sealed in the last 7 days`} icon={FileStack} />
        <StatCard label="Sealed today" value={formatCount(data.sealedToday)} detail="Each recorded as a ledger entry" icon={Lock} />
        <StatCard
          label="Verifications today"
          value={formatCount(data.verificationsToday)}
          detail={todayBreakdown || 'No verifications yet today'}
          icon={Fingerprint}
        />
        <StatCard
          label="Needs attention"
          value={formatCount(alerts)}
          tone={alerts > 0 ? 'altered' : 'default'}
          icon={BellRing}
          detail={`${plural(data.alteredUnflagged, 'altered copy')} not yet flagged · ${plural(data.pendingAccessRequests, 'pending access request')}`}
        />
      </section>

      {data.latestAltered && <TamperAlert alert={data.latestAltered.verification} canOpen={can('view_verifications')} />}

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 items-start">
        <div className="xl:col-span-2 space-y-6 min-w-0">
          {can('cases') ? <AssignedCases cases={data.assignedCases} onOpen={(c) => navigate(`/cases/${c.id}`)} /> : <RecentVerifications rows={data.recentVerifications} canOpen={can('view_verifications')} />}
          <RecentActivity entries={data.recentActivity} role={role} />
        </div>
        <div className="space-y-6 min-w-0">
          <QuickActions role={role} />
          <VerdictBreakdown today={data.verdictsToday} month={data.verdictsLast30Days} />
          <LedgerIntegrityWidget
            entryCount={data.ledger.entryCount}
            headHash={data.ledger.headHash}
            headSeq={data.ledger.headSeq}
            lastCheck={data.ledger.lastCheck}
            onRunCheck={onRunCheck}
            checking={checking}
            auditLink={can('audit') ? '/audit' : undefined}
          />
        </div>
      </div>
    </div>
  );
};

const TamperAlert: React.FC<{ alert: VerificationRecord; canOpen: boolean }> = ({ alert, canOpen }) => {
  const lead = alert.fields.find((f) => f.status !== 'MATCH' && f.status !== 'NORMALIZED');
  return (
    <section aria-labelledby="tamper-alert-title" className="rounded-lg border border-border border-l-2 border-l-altered bg-altered-bg p-4 flex flex-col md:flex-row md:items-center gap-4">
      <OctagonAlert className="w-7 h-7 text-altered shrink-0" aria-hidden="true" />
      <div className="flex-1 min-w-0">
        <p className="text-label-caps text-altered-text">Latest tamper alert{alert.flaggedForInquiry ? ' · flagged for inquiry' : ''}</p>
        <h2 id="tamper-alert-title" className="text-headline-sm text-altered-text">
          FIR <span className="font-mono">{alert.firNumber}</span>: materially altered copy submitted
        </h2>
        <p className="text-body-md text-text mt-0.5">
          {lead ? (
            <>
              {lead.label} changed from <span className="font-mono">{lead.original ?? 'blank'}</span> to{' '}
              <span className="font-mono">{lead.submitted ?? 'blank'}</span> ({lead.delta}).
            </>
          ) : (
            alert.summary
          )}
        </p>
        <p className="text-body-sm text-text-secondary mt-1">
          <span className="font-mono">{alert.submittedFileName}</span>
          {alert.firstDiffOffset !== null && (
            <>
              {' '}
              · first differing byte <span className="font-mono">{formatOffsetHex(alert.firstDiffOffset)}</span>
            </>
          )}{' '}
          · verified by {alert.verifiedBy}{' '}
          <time dateTime={alert.verifiedAt} title={formatDateTimeIST(alert.verifiedAt)}>
            {formatRelative(alert.verifiedAt)}
          </time>
        </p>
      </div>
      {canOpen && (
        <Link
          to={`/verify/${alert.id}`}
          className="inline-flex items-center gap-1.5 h-[38px] px-3.5 rounded-md bg-altered text-surface text-body-md font-medium hover:bg-altered/90 self-start md:self-auto shrink-0"
        >
          Review <span className="font-mono">{alert.id}</span>
          <ArrowRight className="w-4 h-4" aria-hidden="true" />
        </Link>
      )}
    </section>
  );
};

const AssignedCases: React.FC<{ cases: CaseSummary[]; onOpen: (c: CaseSummary) => void }> = ({ cases, onOpen }) => {
  const columns: Column<CaseSummary>[] = [
    { key: 'id', header: 'Case', hideOnMobile: true, render: (c) => <span className="font-mono font-medium text-navy whitespace-nowrap">{c.id}</span> },
    { key: 'firNumber', header: 'FIR', render: (c) => <span className="font-mono whitespace-nowrap">{c.firNumber}</span> },
    { key: 'station', header: 'Station' },
    { key: 'status', header: 'Status', render: (c) => CASE_STATUS_LABELS[c.status] },
    { key: 'documentCount', header: 'Docs', mono: true, render: (c) => formatCount(c.documentCount) },
    {
      key: 'lastActivityAt',
      header: 'Last activity',
      render: (c) => (
        <time dateTime={c.lastActivityAt} title={formatDateTimeIST(c.lastActivityAt)} className="font-mono text-code-md">
          {formatRelative(c.lastActivityAt)}
        </time>
      ),
    },
    { key: 'assignedOfficer', header: 'Officer', hideOnMobile: true },
  ];
  return (
    <section aria-labelledby="assigned-cases-title">
      <div className="flex items-center justify-between mb-2">
        <h2 id="assigned-cases-title" className="text-headline-md text-navy">
          Your cases <span className="text-body-md text-text-secondary font-normal">({formatCount(cases.length)})</span>
        </h2>
        <Link to="/cases" className="text-body-md font-medium text-navy hover:underline">
          View all cases
        </Link>
      </div>
      <DataTable
        caption="Cases you can access"
        columns={columns}
        data={cases.slice(0, 5)}
        keyField="id"
        onRowClick={onOpen}
        rowLabel={(c) => `Open case ${c.id}, FIR ${c.firNumber}`}
        mobileTitle={(c) => <span className="font-mono">{c.id}</span>}
        emptyMessage="No cases are assigned to you."
      />
    </section>
  );
};

const RecentVerifications: React.FC<{ rows: VerificationRecord[]; canOpen: boolean }> = ({ rows, canOpen }) => {
  const navigate = useNavigate();
  const columns: Column<VerificationRecord>[] = [
    { key: 'id', header: 'Verification', render: (v) => <span className="font-mono whitespace-nowrap">{v.id}</span> },
    { key: 'firNumber', header: 'FIR', render: (v) => <span className="font-mono">{v.firNumber}</span> },
    { key: 'submittedFileName', header: 'Submitted file', render: (v) => <span className="font-mono break-all">{v.submittedFileName}</span> },
    { key: 'verdict', header: 'Verdict', render: (v) => <VerdictBadge verdict={v.verdict} /> },
    {
      key: 'verifiedAt',
      header: 'When',
      render: (v) => (
        <time dateTime={v.verifiedAt} title={formatDateTimeIST(v.verifiedAt)} className="font-mono text-code-md">
          {formatRelative(v.verifiedAt)}
        </time>
      ),
    },
  ];
  return (
    <section aria-labelledby="recent-ver-title">
      <h2 id="recent-ver-title" className="text-headline-md text-navy mb-2">
        Recent verifications
      </h2>
      <DataTable
        caption="Five most recent verifications"
        columns={columns}
        data={rows}
        keyField="id"
        onRowClick={canOpen ? (v) => navigate(`/verify/${v.id}`) : undefined}
        rowLabel={(v) => `Open verification ${v.id}`}
        mobileTitle={(v) => <span className="font-mono">{v.id}</span>}
        emptyMessage="No verifications have been run yet."
      />
    </section>
  );
};

function entryLink(e: AuditEntry, role: BodyProps['role']): string | null {
  if (e.target.startsWith('VER-') && hasPermission(role, 'view_verifications')) return `/verify/${e.target}`;
  if (hasPermission(role, 'audit')) return `/audit?entry=${e.seq}`;
  if (e.caseId && hasPermission(role, 'cases')) return `/cases/${e.caseId}`;
  return null;
}

const RecentActivity: React.FC<{ entries: AuditEntry[]; role: BodyProps['role'] }> = ({ entries, role }) => (
  <section aria-labelledby="activity-title" className="bg-surface border border-border rounded-lg">
    <div className="flex items-center justify-between px-4 py-3 border-b border-border">
      <h2 id="activity-title" className="text-headline-md text-navy">
        Recent ledger activity
      </h2>
      {entries[0] && <span className="text-body-sm text-text-secondary font-mono">Head: entry #{entries[0].seq}</span>}
    </div>
    <ol className="divide-y divide-border">
      {entries.map((e) => {
        const to = entryLink(e, role);
        return (
          <li key={e.seq} className="px-4 py-3 flex gap-3">
            <span className="font-mono text-code-md text-text-secondary w-12 shrink-0 pt-0.5">#{e.seq}</span>
            <div className="min-w-0 flex-1">
              <p className="text-body-md font-semibold text-text">
                {AUDIT_ACTION_LABELS[e.action]}{' '}
                {to ? (
                  <Link to={to} className="font-mono font-normal text-navy hover:underline">
                    {e.target}
                  </Link>
                ) : (
                  <span className="font-mono font-normal">{e.target}</span>
                )}
              </p>
              <p className="text-body-md text-text-secondary break-words">{e.details}</p>
              <p className="text-body-sm text-text-secondary mt-0.5">
                {e.actor} ·{' '}
                <time dateTime={e.timestamp} className="font-mono" title={formatDateTimeIST(e.timestamp, true)}>
                  {formatRelative(e.timestamp) === 'just now' ? 'just now' : formatTimeIST(e.timestamp, false)}
                </time>
                {formatRelative(e.timestamp) !== 'just now' && <> · {formatRelative(e.timestamp)}</>}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  </section>
);

const QuickActions: React.FC<{ role: BodyProps['role'] }> = ({ role }) => {
  const actions = [
    { to: '/verify', label: 'Verify a copy', hint: 'Check a document against its sealed original', icon: Fingerprint, show: hasPermission(role, 'verify') },
    { to: '/upload', label: 'Upload & seal', hint: 'Hash and seal a new original', icon: UploadCloud, show: hasPermission(role, 'upload') },
    { to: '/access-requests', label: hasPermission(role, 'decide_access') ? 'Review access requests' : 'Request case access', hint: 'Cross-station case access', icon: KeyRound, show: canSeeAccessRequests(role) },
    { to: '/investigation-tools', label: 'Investigation tools', hint: 'Hash calculator and byte diff', icon: Wrench, show: hasPermission(role, 'tools') },
    { to: '/audit', label: hasPermission(role, 'export') ? 'Audit log & export' : 'Audit log', hint: 'Search the hash-chained ledger', icon: ScrollText, show: hasPermission(role, 'audit') },
    { to: '/reports', label: 'Reports', hint: 'Verdicts and seals over time', icon: BarChart3, show: hasPermission(role, 'reports') },
  ].filter((a) => a.show);

  return (
    <section aria-labelledby="quick-actions-title" className="bg-surface border border-border rounded-lg p-4">
      <h2 id="quick-actions-title" className="text-headline-sm text-navy mb-2">
        Quick actions
      </h2>
      <ul className="space-y-1">
        {actions.map((a) => {
          const Icon = a.icon;
          return (
            <li key={a.to}>
              <Link to={a.to} className="flex items-center gap-3 rounded-md px-2 py-2 hover:bg-canvas">
                <span className="w-8 h-8 rounded-md bg-canvas border border-border flex items-center justify-center shrink-0">
                  <Icon className="w-4 h-4 text-navy" aria-hidden="true" />
                </span>
                <span className="min-w-0">
                  <span className="block text-body-md font-medium text-text">{a.label}</span>
                  <span className="block text-body-sm text-text-secondary">{a.hint}</span>
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
    </section>
  );
};

const VerdictBreakdown: React.FC<{ today: VerdictCounts; month: VerdictCounts }> = ({ today, month }) => {
  const todayTotal = VERDICT_ORDER.reduce((n, v) => n + today[v], 0);
  const [range, setRange] = useState<'today' | 'month'>(todayTotal > 0 ? 'today' : 'month');
  const counts = range === 'today' ? today : month;
  const total = VERDICT_ORDER.reduce((n, v) => n + counts[v], 0);

  return (
    <section aria-labelledby="breakdown-title" className="bg-surface border border-border rounded-lg p-4">
      <div className="flex items-center justify-between gap-2 mb-3 flex-wrap">
        <h2 id="breakdown-title" className="text-headline-sm text-navy">
          Verdict breakdown
        </h2>
        <Tabs
          aria-label="Breakdown period"
          tabs={[
            { id: 'today', label: 'Today' },
            { id: 'month', label: '30 days' },
          ]}
          activeTab={range}
          onChange={(id) => setRange(id as 'today' | 'month')}
        />
      </div>
      <div id={`panel-${range}`} role="tabpanel" aria-labelledby={`tab-${range}`}>
        <p className="text-body-md text-text-secondary mb-2">
          {plural(total, 'verification')} {range === 'today' ? 'today' : 'in the last 30 days'}
        </p>
        {total > 0 && (
          <div className="flex h-2.5 rounded-full overflow-hidden bg-canvas border border-border" aria-hidden="true">
            {VERDICT_ORDER.map((v) =>
              counts[v] > 0 ? <span key={v} className={VERDICT_META[v].bar} style={{ width: `${(counts[v] / total) * 100}%` }} /> : null
            )}
          </div>
        )}
        <ul className="mt-3 space-y-2">
          {VERDICT_ORDER.map((v) => {
            const meta = VERDICT_META[v];
            const Icon = meta.icon;
            return (
              <li key={v} className="flex items-center justify-between gap-2 text-body-md">
                <span className="flex items-center gap-2">
                  <Icon className={`w-4 h-4 ${meta.solid}`} aria-hidden="true" />
                  {meta.label}
                </span>
                <span className="font-mono text-text">
                  {formatCount(counts[v])} <span className="text-text-secondary">({percent(counts[v], total)}%)</span>
                </span>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
};
