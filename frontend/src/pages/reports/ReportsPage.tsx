import React, { useId, useState } from 'react';
import { Link } from 'react-router-dom';
import { Printer } from 'lucide-react';
import type { VerificationRecord } from '../../types';
import { getReports, type ReportsData } from '../../api/reports';
import { useSession } from '../../api/session';
import { errorMessage, useApi } from '../../api/useApi';
import { formatDateIST, formatDateTimeIST, nowIST, percent } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { VerdictBadge } from '../../components/domain/VerdictBadge';
import { STATUTORY_NOTICE } from '../../components/domain/VerdictBanner';
import { VERDICT_META, VERDICT_ORDER } from '../../components/domain/verdictMeta';
import { Button } from '../../components/ui/Button';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { ErrorState } from '../../components/ui/ErrorState';
import { Skeleton } from '../../components/ui/Skeleton';

const RANGES = [7, 30, 90] as const;
type Range = (typeof RANGES)[number];

/** "2026-10-26" → "26 Oct" */
const shortDay = (day: string) => formatDateIST(`${day}T12:00:00+05:30`).slice(0, 6);

export const ReportsPage: React.FC = () => {
  const { user } = useSession();
  const [days, setDays] = useState<Range>(30);
  const rangeName = useId();
  const report = useApi(() => getReports({ days }), [days]);

  return (
    <div>
      <PageHeader
        title="Reports"
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Reports' }]}
        description="Verification outcomes and sealing activity, computed from the ledger-backed records."
        actions={
          <Button variant="secondary" onClick={() => window.print()} disabled={!report.data} leftIcon={<Printer className="w-4 h-4" aria-hidden="true" />}>
            Print report
          </Button>
        }
      />

      <fieldset className="no-print mb-6">
        <legend className="text-label-caps text-text-secondary mb-1.5">Reporting period</legend>
        <div className="inline-flex gap-1 bg-canvas border border-border p-1 rounded-md">
          {RANGES.map((r) => (
            <label
              key={r}
              className={`px-3 py-1.5 rounded text-body-md cursor-pointer has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-teal ${
                days === r ? 'bg-surface text-navy font-semibold shadow-tier-2' : 'text-text-secondary hover:text-text'
              }`}
            >
              <input type="radio" name={rangeName} value={r} checked={days === r} onChange={() => setDays(r)} className="sr-only" />
              Last {r} days
            </label>
          ))}
        </div>
      </fieldset>

      <div className="print-only mb-4 text-body-md">
        <p className="text-headline-md text-navy">Pramaan DMS · Verification report</p>
        <p>
          Period: last <span className="font-mono">{days}</span> days · Generated <span className="font-mono">{formatDateTimeIST(nowIST())}</span> by {user.name} (
          {user.roleTitle})
        </p>
      </div>

      {report.error ? (
        <ErrorState title="Could not load reports" message={errorMessage(report.error)} onRetry={report.reload} />
      ) : !report.data || report.loading ? (
        <div className="space-y-4" role="status" aria-label="Loading reports">
          <Skeleton height={96} />
          <Skeleton height={240} />
          <Skeleton height={160} />
        </div>
      ) : (
        <ReportBody data={report.data} />
      )}
    </div>
  );
};

const ReportBody: React.FC<{ data: ReportsData }> = ({ data }) => {
  const total = VERDICT_ORDER.reduce((sum, v) => sum + data.totals[v], 0);
  return (
    <div className="space-y-6">
      <section aria-labelledby="totals-title">
        <h2 id="totals-title" className="text-headline-sm text-navy mb-2">
          Verdicts in the last {data.days} days · <span className="font-mono">{total}</span> verifications
        </h2>
        <ul className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {VERDICT_ORDER.map((v) => {
            const meta = VERDICT_META[v];
            const Icon = meta.icon;
            return (
              <li key={v} className={`bg-surface border border-border border-l-2 ${meta.border} rounded-lg p-4 print-break-avoid`}>
                <span className={`flex items-center gap-1.5 text-body-md font-semibold ${meta.text}`}>
                  <Icon className={`w-4 h-4 ${meta.solid}`} aria-hidden="true" />
                  {meta.label}
                </span>
                <span className="mt-1 block text-display font-mono text-navy">{data.totals[v]}</span>
                <span className="text-body-sm text-text-secondary font-mono">{percent(data.totals[v], total)}% of verifications</span>
              </li>
            );
          })}
        </ul>
      </section>

      <VerdictsOverTime data={data} />
      <SealsByStation data={data} />
      <VerificationReport rows={data.verifications} days={data.days} />
    </div>
  );
};

const VerdictsOverTime: React.FC<{ data: ReportsData }> = ({ data }) => {
  const max = Math.max(1, ...data.verdictsByDay.map((d) => d.total));
  const labelEvery = data.days <= 7 ? 1 : data.days <= 30 ? 5 : 15;
  return (
    <section aria-labelledby="over-time-title" className="bg-surface border border-border rounded-lg p-4 print-break-avoid">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="over-time-title" className="text-headline-sm text-navy">
          Verifications per day
        </h2>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-body-sm text-text-secondary" aria-label="Legend">
          {VERDICT_ORDER.map((v) => (
            <li key={v} className="flex items-center gap-1.5">
              <span className={`w-2.5 h-2.5 rounded-sm ${VERDICT_META[v].bar}`} aria-hidden="true" />
              {VERDICT_META[v].label}
            </li>
          ))}
        </ul>
      </div>
      <p className="text-body-sm text-text-secondary mt-1">
        Tallest bar: <span className="font-mono">{max}</span> {max === 1 ? 'verification' : 'verifications'}. A data table follows for screen readers.
      </p>

      <div aria-hidden="true" className="mt-4">
        <div className="h-48 flex items-end gap-px border-b border-border">
          {data.verdictsByDay.map((d) => (
            <div
              key={d.day}
              className="flex-1 min-w-0 flex flex-col-reverse h-full"
              title={`${shortDay(d.day)}: ${d.total} (${VERDICT_ORDER.filter((v) => d.counts[v]).map((v) => `${d.counts[v]} ${VERDICT_META[v].label.toLowerCase()}`).join(', ') || 'none'})`}
            >
              {VERDICT_ORDER.map((v) =>
                d.counts[v] ? <div key={v} className={`${VERDICT_META[v].bar} w-full`} style={{ height: `${(d.counts[v] / max) * 100}%` }} /> : null
              )}
            </div>
          ))}
        </div>
        <div className="flex gap-px mt-1">
          {data.verdictsByDay.map((d, i) => (
            <div key={d.day} className="flex-1 min-w-0 text-center text-body-sm text-text-secondary font-mono overflow-visible whitespace-nowrap">
              {(data.verdictsByDay.length - 1 - i) % labelEvery === 0 ? shortDay(d.day) : ''}
            </div>
          ))}
        </div>
      </div>

      <table className="sr-only">
        <caption>Verifications per day by verdict, last {data.days} days</caption>
        <thead>
          <tr>
            <th scope="col">Date</th>
            {VERDICT_ORDER.map((v) => (
              <th key={v} scope="col">
                {VERDICT_META[v].label}
              </th>
            ))}
            <th scope="col">Total</th>
          </tr>
        </thead>
        <tbody>
          {data.verdictsByDay
            .filter((d) => d.total > 0)
            .map((d) => (
              <tr key={d.day}>
                <th scope="row">{formatDateIST(`${d.day}T12:00:00+05:30`)}</th>
                {VERDICT_ORDER.map((v) => (
                  <td key={v}>{d.counts[v]}</td>
                ))}
                <td>{d.total}</td>
              </tr>
            ))}
        </tbody>
      </table>
      {data.verdictsByDay.every((d) => d.total === 0) && <p className="mt-3 text-body-md text-text-secondary">No verifications in this period.</p>}
    </section>
  );
};

const SealsByStation: React.FC<{ data: ReportsData }> = ({ data }) => {
  const max = Math.max(1, ...data.sealsByStation.map((s) => s.count));
  return (
    <section aria-labelledby="seals-title" className="bg-surface border border-border rounded-lg p-4 print-break-avoid">
      <h2 id="seals-title" className="text-headline-sm text-navy">
        Sealed documents per station
      </h2>
      <p className="text-body-sm text-text-secondary">All time, from the sealed document register.</p>
      {data.sealsByStation.length === 0 ? (
        <p className="mt-3 text-body-md text-text-secondary">No documents have been sealed yet.</p>
      ) : (
        <ul className="mt-3 space-y-3">
          {data.sealsByStation.map((s) => (
            <li key={s.station}>
              <div className="flex justify-between gap-2 text-body-md">
                <span>{s.station}</span>
                <span className="font-mono font-semibold">
                  {s.count} <span className="sr-only">{s.count === 1 ? 'document' : 'documents'}</span>
                </span>
              </div>
              <div className="mt-1 h-2.5 bg-canvas border border-border rounded-full overflow-hidden" aria-hidden="true">
                <div className="h-full bg-navy" style={{ width: `${(s.count / max) * 100}%` }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};

const VerificationReport: React.FC<{ rows: VerificationRecord[]; days: number }> = ({ rows, days }) => {
  const columns: Column<VerificationRecord>[] = [
    {
      key: 'id',
      header: 'Verification',
      render: (v) => (
        <Link to={`/verify/${v.id}`} className="font-mono text-code-md text-navy underline underline-offset-2 hover:text-teal">
          {v.id}
        </Link>
      ),
    },
    {
      key: 'verifiedAt',
      header: 'Verified',
      render: (v) => (
        <time dateTime={v.verifiedAt} className="font-mono text-code-md whitespace-nowrap">
          {formatDateTimeIST(v.verifiedAt)}
        </time>
      ),
    },
    {
      key: 'case',
      header: 'Case / FIR',
      render: (v) => (
        <span className="flex flex-col font-mono text-code-md">
          <span>{v.caseId}</span>
          <span className="text-text-secondary">FIR {v.firNumber}</span>
        </span>
      ),
    },
    { key: 'submitted', header: 'Submitted file', render: (v) => <span className="break-all">{v.submittedFileName}</span> },
    { key: 'verdict', header: 'Verdict', render: (v) => <VerdictBadge verdict={v.verdict} /> },
    { key: 'verifier', header: 'Verified by', render: (v) => v.verifiedBy },
    { key: 'ledgerSeq', header: 'Ledger entry', mono: true, render: (v) => `#${v.ledgerSeq}` },
  ];

  return (
    <section aria-labelledby="report-title" className="space-y-3">
      <h2 id="report-title" className="text-headline-sm text-navy">
        Verification report · <span className="font-mono">{rows.length}</span> in the last {days} days
      </h2>
      <div className="no-print">
        <DataTable
          columns={columns}
          data={rows}
          keyField="id"
          caption={`Verifications in the last ${days} days`}
          emptyMessage="No verifications in this period."
          mobileTitle={(v) => <span className="font-mono">{v.id}</span>}
        />
      </div>
      <table className="print-only w-full border-collapse text-[11px]">
        <caption className="sr-only">Verifications in the last {days} days</caption>
        <thead>
          <tr>
            {['Verification', 'Verified (IST)', 'Case / FIR', 'Submitted file', 'Verdict', 'Verified by', 'Ledger #'].map((h) => (
              <th key={h} scope="col" className="text-left border-b border-text p-1">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((v) => (
            <tr key={v.id} className="print-break-avoid">
              <td className="border-b border-border p-1 font-mono">{v.id}</td>
              <td className="border-b border-border p-1 font-mono">{formatDateTimeIST(v.verifiedAt)}</td>
              <td className="border-b border-border p-1 font-mono">
                {v.caseId} / {v.firNumber}
              </td>
              <td className="border-b border-border p-1 break-all">{v.submittedFileName}</td>
              <td className="border-b border-border p-1">{VERDICT_META[v.verdict].label}</td>
              <td className="border-b border-border p-1">{v.verifiedBy}</td>
              <td className="border-b border-border p-1 font-mono">{v.ledgerSeq}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-body-sm text-text-secondary">{STATUTORY_NOTICE}</p>
    </section>
  );
};
