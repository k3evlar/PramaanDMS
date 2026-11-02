import React, { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Download, Search, ShieldCheck, ShieldX, X } from 'lucide-react';
import type { AuditAction, AuditEntry, IntegrityCheckResult, Role } from '../../types';
import {
  AUDIT_ACTION_LABELS,
  ROLE_LABELS,
  exportAuditCsv,
  getAuditEntry,
  getLedgerStatus,
  listAuditEntries,
  runIntegrityCheck,
  type AuditFilters,
} from '../../api/audit';
import { useSession } from '../../api/session';
import { errorMessage, useApi } from '../../api/useApi';
import { downloadFile } from '../../lib/csv';
import { formatDateIST, formatDateTimeIST, formatTimeIST } from '../../lib/format';
import { hasPermission } from '../../store/sessionStore';
import { PageHeader } from '../../components/domain/PageHeader';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { LedgerIntegrityWidget } from '../../components/domain/LedgerIntegrityWidget';
import { Button } from '../../components/ui/Button';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { Drawer } from '../../components/ui/Drawer';
import { Input } from '../../components/ui/Input';
import { Select } from '../../components/ui/Select';
import { Pagination } from '../../components/ui/Pagination';
import { ErrorState } from '../../components/ui/ErrorState';
import { Skeleton } from '../../components/ui/Skeleton';
import { toast } from '../../components/ui/Toast';
import { ActionBadge, TargetCell, targetHref } from './auditPresentation';

const PAGE_SIZE = 15;
const ACTIONS = Object.keys(AUDIT_ACTION_LABELS) as AuditAction[];
const ROLES = Object.keys(ROLE_LABELS) as Array<Role | 'SYSTEM'>;

type FilterKey = 'q' | 'action' | 'role' | 'from' | 'to' | 'station';

function useAuditParams() {
  const [params, setParams] = useSearchParams();
  const get = (k: string) => params.get(k) ?? '';
  const filters = {
    q: get('q'),
    action: get('action') as AuditAction | '',
    role: get('role') as Role | 'SYSTEM' | '',
    from: get('from'),
    to: get('to'),
    station: get('station'),
  };
  const page = Math.max(1, Number(params.get('page')) || 1);
  const entrySeq = params.get('entry') ? Number(params.get('entry')) : null;

  /** Update params; filter changes reset to page 1. */
  const update = (patch: Record<string, string | null>, resetPage = true) => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
        if (resetPage) next.delete('page');
        return next;
      },
      { replace: true }
    );
  };
  return { params, filters, page, entrySeq, update };
}

function toApiFilters(f: ReturnType<typeof useAuditParams>['filters']): AuditFilters {
  return {
    search: f.q || undefined,
    actions: f.action ? [f.action] : undefined,
    roles: f.role ? [f.role] : undefined,
    from: f.from || undefined,
    to: f.to || undefined,
    station: f.station || undefined,
  };
}

export const AuditPage: React.FC = () => {
  const { user } = useSession();
  const { params, filters, page, entrySeq, update } = useAuditParams();
  const [searchText, setSearchText] = useState(filters.q);
  const [checking, setChecking] = useState(false);
  const [checkResult, setCheckResult] = useState<IntegrityCheckResult | null>(null);
  const [exporting, setExporting] = useState(false);
  const canExport = hasPermission(user.role, 'export');

  // Debounce the search box into the URL.
  useEffect(() => {
    if (searchText === filters.q) return;
    const t = setTimeout(() => update({ q: searchText.trim() || null }), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchText]);

  const apiFilters = useMemo(() => toApiFilters(filters), [filters.q, filters.action, filters.role, filters.from, filters.to, filters.station]); // eslint-disable-line react-hooks/exhaustive-deps
  const list = useApi(() => listAuditEntries({ ...apiFilters, page, pageSize: PAGE_SIZE }), [apiFilters, page]);
  const ledger = useApi(() => getLedgerStatus(), []);
  const entry = useApi(() => (entrySeq ? getAuditEntry(entrySeq) : Promise.resolve(null)), [entrySeq]);

  const lastResult = checkResult ?? ledger.data?.lastCheck ?? null;
  const brokenSeq = lastResult && !lastResult.ok ? lastResult.brokenAtSeq : null;

  const linkWith = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)));
    return `?${next.toString()}`;
  };

  const runCheck = async () => {
    setChecking(true);
    try {
      const result = await runIntegrityCheck();
      setCheckResult(result);
      if (result.ok) toast.success(`${result.entriesChecked} entries verified.`, 'Chain intact');
      else toast.error(`First broken entry: #${result.brokenAtSeq}.`, 'Integrity check failed');
    } catch (err) {
      toast.error(errorMessage(err), 'Integrity check could not run');
    } finally {
      setChecking(false);
    }
  };

  const doExport = async () => {
    setExporting(true);
    try {
      const { fileName, csv, count } = await exportAuditCsv(apiFilters);
      downloadFile(fileName, csv);
      toast.success(`${count} entries exported to ${fileName}.`, 'CSV downloaded');
    } catch (err) {
      toast.error(errorMessage(err), 'Export failed');
    } finally {
      setExporting(false);
    }
  };

  const chips: Array<{ key: FilterKey; label: string }> = [];
  if (filters.q) chips.push({ key: 'q', label: `Search: “${filters.q}”` });
  if (filters.action) chips.push({ key: 'action', label: `Action: ${AUDIT_ACTION_LABELS[filters.action]}` });
  if (filters.role) chips.push({ key: 'role', label: `Role: ${ROLE_LABELS[filters.role]}` });
  if (filters.from) chips.push({ key: 'from', label: `From: ${filters.from}` });
  if (filters.to) chips.push({ key: 'to', label: `To: ${filters.to}` });
  if (filters.station) chips.push({ key: 'station', label: `Station: ${filters.station}` });

  const removeChip = (key: FilterKey) => {
    if (key === 'q') setSearchText('');
    update({ [key]: null });
  };
  const clearAll = () => {
    setSearchText('');
    update({ q: null, action: null, role: null, from: null, to: null, station: null });
  };

  const openEntry = (e: AuditEntry) => update({ entry: String(e.seq) }, false);

  const columns: Column<AuditEntry>[] = [
    {
      key: 'seq',
      header: 'Entry',
      mono: true,
      render: (e) =>
        e.seq === brokenSeq ? (
          <span className="inline-flex items-center gap-1 text-altered-text font-semibold">
            <ShieldX className="w-3.5 h-3.5 text-altered" aria-hidden="true" />#{e.seq}
            <span className="sr-only"> (integrity check failed here)</span>
          </span>
        ) : (
          `#${e.seq}`
        ),
    },
    {
      key: 'timestamp',
      header: 'Timestamp',
      render: (e) => (
        <time dateTime={e.timestamp} className="flex flex-col font-mono text-code-md whitespace-nowrap">
          <span>{formatDateIST(e.timestamp)}</span>
          <span className="text-text-secondary">{formatTimeIST(e.timestamp)}</span>
        </time>
      ),
    },
    {
      key: 'actor',
      header: 'Actor & role',
      render: (e) => (
        <span className="flex flex-col">
          <span className="font-medium">{e.actor}</span>
          <span className="text-body-sm text-text-secondary">{ROLE_LABELS[e.role]}</span>
        </span>
      ),
    },
    { key: 'action', header: 'Action', render: (e) => <ActionBadge entry={e} /> },
    { key: 'target', header: 'Target', render: (e) => <TargetCell entry={e} role={user.role} /> },
    {
      key: 'device',
      header: 'Station & device',
      hideOnMobile: true,
      className: 'max-w-[14rem]',
      render: (e) => (
        <span className="flex flex-col">
          <span>{e.station}</span>
          <span className="text-body-sm text-text-secondary">{e.device}</span>
        </span>
      ),
    },
    {
      key: 'entryHash',
      header: 'Entry hash',
      render: (e) => <HashDisplay hash={e.entryHash} compact keep={4} label={`Entry #${e.seq} hash`} />,
    },
  ];

  const items = list.data?.items ?? [];

  return (
    <div>
      <PageHeader
        title="Audit log"
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Audit log' }]}
        description="Append-only, hash-chained record of every seal, verification, access decision and administrative action."
        actions={
          <>
            <Button variant="secondary" onClick={runCheck} isLoading={checking} leftIcon={<ShieldCheck className="w-4 h-4" aria-hidden="true" />}>
              Run chain integrity check
            </Button>
            {canExport && (
              <Button onClick={doExport} isLoading={exporting} leftIcon={<Download className="w-4 h-4" aria-hidden="true" />}>
                Export CSV
              </Button>
            )}
          </>
        }
      />

      <div aria-live="polite">
        {checkResult && (
          <section
            aria-labelledby="integrity-result-title"
            className={`mb-6 rounded-lg border border-border border-l-2 p-4 ${checkResult.ok ? 'border-l-identical bg-identical-bg' : 'border-l-altered bg-altered-bg'}`}
          >
            <h2 id="integrity-result-title" className={`flex items-center gap-2 text-headline-sm ${checkResult.ok ? 'text-identical-text' : 'text-altered-text'}`}>
              {checkResult.ok ? <ShieldCheck className="w-5 h-5 text-identical" aria-hidden="true" /> : <ShieldX className="w-5 h-5 text-altered" aria-hidden="true" />}
              {checkResult.ok ? 'Chain intact' : `Integrity check failed at ledger entry #${checkResult.brokenAtSeq}`}
            </h2>
            {checkResult.ok ? (
              <p className="text-body-md text-text mt-1">
                Recomputed <span className="font-mono">{checkResult.entriesChecked}</span> entry hashes and links from the genesis entry. Every entry matches its
                stored hash and links to the one before it.
              </p>
            ) : (
              <p className="text-body-md text-text mt-1">
                {checkResult.reason}. Entries <span className="font-mono">#1 to #{(checkResult.brokenAtSeq ?? 1) - 1}</span> verified before the break.{' '}
                <Link to={linkWith({ entry: String(checkResult.brokenAtSeq) })} className="font-semibold text-navy underline underline-offset-2">
                  Inspect entry #{checkResult.brokenAtSeq}
                </Link>
              </p>
            )}
            <div className="mt-2 flex flex-wrap items-center gap-2 text-body-sm text-text-secondary">
              <span>Head hash at check time:</span>
              <HashDisplay hash={checkResult.headHash} compact keep={10} label="Head hash" />
              <span className="font-mono">{formatDateTimeIST(checkResult.checkedAt, true)}</span>
            </div>
          </section>
        )}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-[1fr_18rem] gap-6 items-start">
        <div className="min-w-0 space-y-4">
          <section aria-labelledby="audit-filters-title" className="bg-surface border border-border rounded-lg p-4">
            <h2 id="audit-filters-title" className="sr-only">
              Filters
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              <div className="sm:col-span-2 lg:col-span-3">
                <label htmlFor="audit-search" className="text-label-caps text-text-secondary">
                  Search
                </label>
                <Input
                  id="audit-search"
                  type="search"
                  value={searchText}
                  onChange={(e) => setSearchText(e.target.value)}
                  placeholder="Entry #, actor, target, case, details or hash"
                  leftIcon={<Search className="w-4 h-4" aria-hidden="true" />}
                />
              </div>
              <div>
                <label htmlFor="audit-action" className="text-label-caps text-text-secondary">
                  Action
                </label>
                <Select id="audit-action" value={filters.action} onChange={(e) => update({ action: e.target.value || null })}>
                  <option value="">All actions</option>
                  {ACTIONS.map((a) => (
                    <option key={a} value={a}>
                      {AUDIT_ACTION_LABELS[a]}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label htmlFor="audit-role" className="text-label-caps text-text-secondary">
                  Role
                </label>
                <Select id="audit-role" value={filters.role} onChange={(e) => update({ role: e.target.value || null })}>
                  <option value="">All roles</option>
                  {ROLES.map((r) => (
                    <option key={r} value={r}>
                      {ROLE_LABELS[r]}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label htmlFor="audit-station" className="text-label-caps text-text-secondary">
                  Station
                </label>
                <Select id="audit-station" value={filters.station} onChange={(e) => update({ station: e.target.value || null })}>
                  <option value="">All stations</option>
                  {(list.data?.stations ?? []).map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label htmlFor="audit-from" className="text-label-caps text-text-secondary">
                  From (IST date)
                </label>
                <Input id="audit-from" type="date" value={filters.from} max={filters.to || undefined} onChange={(e) => update({ from: e.target.value || null })} />
              </div>
              <div>
                <label htmlFor="audit-to" className="text-label-caps text-text-secondary">
                  To (IST date)
                </label>
                <Input id="audit-to" type="date" value={filters.to} min={filters.from || undefined} onChange={(e) => update({ to: e.target.value || null })} />
              </div>
            </div>

            {chips.length > 0 && (
              <div className="mt-3 pt-3 border-t border-border flex flex-wrap items-center gap-2">
                <span className="text-label-caps text-text-secondary">Active filters</span>
                <ul className="flex flex-wrap gap-2">
                  {chips.map((c) => (
                    <li key={c.key}>
                      <button
                        type="button"
                        onClick={() => removeChip(c.key)}
                        aria-label={`Remove filter ${c.label}`}
                        className="inline-flex items-center gap-1 rounded-md border border-teal/40 bg-teal/5 px-2 py-1 text-body-sm text-navy hover:bg-teal/10"
                      >
                        {c.label}
                        <X className="w-3.5 h-3.5" aria-hidden="true" />
                      </button>
                    </li>
                  ))}
                </ul>
                <button type="button" onClick={clearAll} className="text-body-sm font-semibold text-navy underline underline-offset-2 hover:text-teal">
                  Clear all
                </button>
              </div>
            )}
          </section>

          <section aria-labelledby="audit-entries-title">
            <div className="flex flex-wrap items-baseline justify-between gap-2 mb-2">
              <h2 id="audit-entries-title" className="text-headline-sm text-navy">
                Ledger entries
              </h2>
              {list.data && (
                <p className="text-body-md text-text-secondary" aria-live="polite">
                  <span className="font-mono">{list.data.total}</span> {list.data.total === 1 ? 'entry matches' : 'entries match'}
                  {chips.length ? ' the filters' : ''}, newest first
                </p>
              )}
            </div>

            {list.error ? (
              <ErrorState title="Could not load the audit log" message={errorMessage(list.error)} onRetry={list.reload} />
            ) : (
              <>
                <div className="hidden md:block">
                  <DataTable
                    columns={columns}
                    data={items}
                    keyField={(e) => String(e.seq)}
                    caption="Audit ledger entries, newest first"
                    isLoading={list.loading}
                    emptyMessage={chips.length ? 'No entries match these filters.' : 'The ledger is empty.'}
                    onRowClick={openEntry}
                    rowLabel={(e) => `Open ledger entry #${e.seq}: ${AUDIT_ACTION_LABELS[e.action]} by ${e.actor}`}
                    rowClassName={(e) => (e.seq === brokenSeq ? 'bg-altered-bg hover:bg-altered-bg' : undefined)}
                  />
                </div>
                <AuditTimeline entries={items} loading={list.loading} brokenSeq={brokenSeq} onOpen={openEntry} empty={chips.length ? 'No entries match these filters.' : 'The ledger is empty.'} />
                {list.data && list.data.pageCount > 1 && (
                  <Pagination
                    className="mt-3 border border-border rounded-lg"
                    currentPage={list.data.page}
                    totalPages={list.data.pageCount}
                    totalItems={list.data.total}
                    pageSize={PAGE_SIZE}
                    onPageChange={(p) => update({ page: p > 1 ? String(p) : null }, false)}
                  />
                )}
              </>
            )}
          </section>
        </div>

        <aside aria-label="Ledger status" className="space-y-4">
          {ledger.data ? (
            <LedgerIntegrityWidget
              entryCount={ledger.data.entryCount}
              headHash={ledger.data.headHash}
              headSeq={ledger.data.headSeq}
              lastCheck={lastResult}
              headingLevel={2}
            />
          ) : (
            <Skeleton height={220} />
          )}
          <div className="bg-surface border border-border rounded-lg p-4 text-body-md text-text-secondary">
            <h2 className="text-headline-sm text-navy mb-1">How the chain works</h2>
            <p>
              Each entry stores the previous entry’s hash. Its own hash is <span className="font-mono text-code-md">SHA-256(prevHash + canonical JSON)</span>, so
              editing any stored entry breaks the chain from that point. The first entry links to 64 zeros.
            </p>
          </div>
        </aside>
      </div>

      <Drawer
        isOpen={entrySeq !== null}
        onClose={() => update({ entry: null }, false)}
        title={entrySeq ? `Ledger entry #${entrySeq}` : 'Ledger entry'}
        subtitle={entry.data ? AUDIT_ACTION_LABELS[entry.data.action] : undefined}
        width="lg"
      >
        {entry.loading ? (
          <div className="space-y-3" role="status" aria-label="Loading entry">
            <Skeleton height={20} />
            <Skeleton height={20} />
            <Skeleton height={60} />
          </div>
        ) : entry.error ? (
          <ErrorState title="Entry not found" message={errorMessage(entry.error)} />
        ) : entry.data ? (
          <EntryDetail entry={entry.data} role={user.role} broken={entry.data.seq === brokenSeq ? lastResult?.reason ?? null : null} />
        ) : null}
      </Drawer>
    </div>
  );
};

const AuditTimeline: React.FC<{
  entries: AuditEntry[];
  loading: boolean;
  brokenSeq: number | null;
  empty: string;
  onOpen: (e: AuditEntry) => void;
}> = ({ entries, loading, brokenSeq, empty, onOpen }) => {
  if (loading)
    return (
      <div className="md:hidden space-y-3" role="status" aria-label="Loading entries">
        <Skeleton height={72} />
        <Skeleton height={72} />
        <Skeleton height={72} />
      </div>
    );
  if (entries.length === 0) return <p className="md:hidden bg-surface border border-border rounded-lg p-6 text-center text-body-md text-text-secondary">{empty}</p>;
  return (
    <ol aria-label="Audit ledger entries, newest first" className="md:hidden relative border-l border-border ml-2 space-y-4">
      {entries.map((e) => (
        <li key={e.seq} className="relative pl-5">
          <span
            aria-hidden="true"
            className={`absolute -left-[5px] top-3 w-2.5 h-2.5 rounded-full ${e.seq === brokenSeq ? 'bg-altered' : 'bg-teal'}`}
          />
          <button
            type="button"
            onClick={() => onOpen(e)}
            className={`w-full text-left bg-surface border rounded-lg p-3 hover:border-teal ${e.seq === brokenSeq ? 'border-altered' : 'border-border'}`}
          >
            <span className="flex items-center justify-between gap-2">
              <span className="font-mono text-code-md text-navy">
                #{e.seq}
                {e.seq === brokenSeq && <span className="text-altered-text"> · chain broken here</span>}
              </span>
              <time dateTime={e.timestamp} className="font-mono text-code-sm text-text-secondary">
                {formatDateTimeIST(e.timestamp)}
              </time>
            </span>
            <span className="mt-1.5 block">
              <ActionBadge entry={e} />
            </span>
            <span className="mt-1.5 block text-body-md text-text">
              {e.actor} <span className="text-text-secondary">· {ROLE_LABELS[e.role]}</span>
            </span>
            <span className="block font-mono text-code-md text-text-secondary">{e.target}</span>
          </button>
        </li>
      ))}
    </ol>
  );
};

const EntryDetail: React.FC<{ entry: AuditEntry; role: Role; broken: string | null }> = ({ entry, role, broken }) => {
  const href = targetHref(entry, role);
  const caseHref = entry.caseId && hasPermission(role, 'cases') ? `/cases/${entry.caseId}` : null;
  const row = (label: string, value: React.ReactNode, mono = false) => (
    <div className="py-2.5 border-b border-border last:border-b-0 grid grid-cols-1 sm:grid-cols-[9rem_1fr] gap-1">
      <dt className="text-label-caps text-text-secondary pt-0.5">{label}</dt>
      <dd className={`text-body-md text-text min-w-0 break-words ${mono ? 'font-mono text-code-md' : ''}`}>{value}</dd>
    </div>
  );
  return (
    <div className="space-y-4">
      {broken && (
        <p role="alert" className="flex items-start gap-2 rounded-md border border-altered/40 bg-altered-bg px-3 py-2 text-body-md text-altered-text">
          <ShieldX className="w-4 h-4 mt-0.5 text-altered shrink-0" aria-hidden="true" />
          The last integrity check failed at this entry: {broken}.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <ActionBadge entry={entry} />
      </div>
      <dl>
        {row('Sequence', `#${entry.seq}`, true)}
        {row('Timestamp', <time dateTime={entry.timestamp}>{entry.timestamp}</time>, true)}
        {row('Actor', entry.actor)}
        {row('Role', ROLE_LABELS[entry.role])}
        {row('Action', <span className="font-mono text-code-md">{entry.action}</span>)}
        {row(
          'Target',
          href ? (
            <Link to={href} className="font-mono text-code-md text-navy underline underline-offset-2 hover:text-teal">
              {entry.target}
            </Link>
          ) : (
            entry.target
          ),
          !href
        )}
        {entry.caseId &&
          row(
            'Case',
            caseHref ? (
              <Link to={caseHref} className="font-mono text-code-md text-navy underline underline-offset-2 hover:text-teal">
                {entry.caseId}
              </Link>
            ) : (
              entry.caseId
            ),
            !caseHref
          )}
        {row('Details', entry.details)}
        {row('Station', entry.station)}
        {row('Device', entry.device)}
      </dl>
      <div className="space-y-3">
        <div>
          <p className="text-label-caps text-text-secondary mb-1">Previous entry hash (prevHash)</p>
          <HashDisplay hash={entry.prevHash} label="Previous entry hash" className="w-full" />
        </div>
        <div>
          <p className="text-label-caps text-text-secondary mb-1">Entry hash</p>
          <HashDisplay hash={entry.entryHash} label="Entry hash" className="w-full" />
        </div>
      </div>
      <p className="text-body-md text-text-secondary bg-canvas border border-border rounded-md p-3">
        <span className="font-mono text-code-md text-text">entryHash = SHA-256(prevHash + canonicalJSON(entry))</span>, where the canonical JSON has sorted keys,
        no whitespace, and excludes <span className="font-mono text-code-md">entryHash</span> itself.
        {entry.seq === 1 && ' This is the first entry, so prevHash is 64 zeros.'}
      </p>
    </div>
  );
};
