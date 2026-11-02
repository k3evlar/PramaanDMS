import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Search, UploadCloud } from 'lucide-react';
import { CASE_STATUS_LABELS, listCases, type CaseSortKey, type CaseSummary } from '../../api/cases';
import { useSession } from '../../api/session';
import { errorMessage, useApi } from '../../api/useApi';
import { hasPermission } from '../../store/sessionStore';
import { formatCount, formatDateTimeIST, formatRelative } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { Pagination } from '../../components/ui/Pagination';
import { Input } from '../../components/ui/Input';
import { Select } from '../../components/ui/Select';
import { ErrorState } from '../../components/ui/ErrorState';
import { Badge } from '../../components/ui/Badge';
import type { CaseStatus } from '../../types';

const PAGE_SIZE = 10;
const SORT_KEYS: CaseSortKey[] = ['id', 'firNumber', 'station', 'status', 'documentCount', 'lastActivityAt'];
const STATUSES: Array<CaseStatus | 'ALL'> = ['ALL', 'INVESTIGATION', 'CHARGE_SHEET_FILED', 'COURT_TRIAL', 'CLOSED_DISPOSED'];

export const STATUS_BADGE: Record<CaseStatus, 'primary' | 'neutral' | 'outline' | 'equivalent'> = {
  INVESTIGATION: 'equivalent',
  CHARGE_SHEET_FILED: 'neutral',
  COURT_TRIAL: 'primary',
  CLOSED_DISPOSED: 'outline',
};

export const CasesPage: React.FC = () => {
  const { user } = useSession();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();

  const search = params.get('q') ?? '';
  const status = (STATUSES.includes(params.get('status') as CaseStatus) ? params.get('status') : 'ALL') as CaseStatus | 'ALL';
  const sortBy = (SORT_KEYS.includes(params.get('sort') as CaseSortKey) ? params.get('sort') : 'lastActivityAt') as CaseSortKey;
  const sortDir = params.get('dir') === 'asc' ? 'asc' : 'desc';
  const page = Math.max(1, Number(params.get('page')) || 1);

  // Debounce typing into the URL.
  const [draft, setDraft] = useState(search);
  useEffect(() => setDraft(search), [search]);
  useEffect(() => {
    if (draft === search) return;
    const t = setTimeout(() => update({ q: draft || null, page: null }), 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft]);

  const update = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    Object.entries(patch).forEach(([k, v]) => (v === null ? next.delete(k) : next.set(k, v)));
    setParams(next, { replace: true });
  };

  const { data, loading, error, reload } = useApi(
    () => listCases({ search, status, sortBy, sortDir, page, pageSize: PAGE_SIZE }),
    [search, status, sortBy, sortDir, page]
  );

  const onSort = (key: string) => {
    const k = key as CaseSortKey;
    update({ sort: k, dir: sortBy === k && sortDir === 'asc' ? 'desc' : 'asc', page: null });
  };

  const columns: Column<CaseSummary>[] = [
    { key: 'id', header: 'Case', sortable: true, hideOnMobile: true, render: (c) => <span className="font-mono font-medium text-navy whitespace-nowrap">{c.id}</span> },
    { key: 'firNumber', header: 'FIR', sortable: true, render: (c) => <span className="font-mono whitespace-nowrap">{c.firNumber}</span> },
    {
      key: 'title',
      header: 'Matter',
      render: (c) => (
        <span>
          {c.title}
          {c.alteredCount > 0 && (
            <Badge variant="altered" className="ml-2 align-middle">
              {c.alteredCount} altered {c.alteredCount === 1 ? 'copy' : 'copies'}
            </Badge>
          )}
        </span>
      ),
    },
    { key: 'station', header: 'Station', sortable: true },
    { key: 'status', header: 'Status', sortable: true, render: (c) => <Badge variant={STATUS_BADGE[c.status]}>{CASE_STATUS_LABELS[c.status]}</Badge> },
    { key: 'documentCount', header: 'Docs', sortable: true, mono: true, render: (c) => formatCount(c.documentCount) },
    {
      key: 'lastActivityAt',
      header: 'Last activity',
      sortable: true,
      render: (c) => (
        <time dateTime={c.lastActivityAt} title={formatDateTimeIST(c.lastActivityAt)} className="font-mono text-code-md whitespace-nowrap">
          {formatRelative(c.lastActivityAt)}
        </time>
      ),
    },
    { key: 'assignedOfficer', header: 'Officer', hideOnMobile: true },
  ];

  const scope = user.role === 'SHO' ? 'All cases across stations.' : 'Cases assigned to you and cases you have been granted access to.';

  return (
    <>
      <PageHeader
        title="Cases"
        description={scope}
        actions={
          hasPermission(user.role, 'upload') && (
            <Link to="/upload" className="inline-flex items-center gap-2 h-[38px] px-3.5 rounded-md bg-navy text-surface text-body-md font-medium hover:bg-navy-hover">
              <UploadCloud className="w-4 h-4" aria-hidden="true" /> Upload &amp; seal
            </Link>
          )
        }
      />

      <form role="search" aria-label="Filter cases" className="flex flex-col sm:flex-row gap-3 mb-4" onSubmit={(e) => e.preventDefault()}>
        <div className="flex-1">
          <label htmlFor="case-search" className="sr-only">
            Search cases
          </label>
          <Input
            id="case-search"
            type="search"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Search case number, FIR, matter, officer or complainant"
            leftIcon={<Search className="w-4 h-4" aria-hidden="true" />}
          />
        </div>
        <div className="sm:w-64">
          <label htmlFor="case-status" className="sr-only">
            Status
          </label>
          <Select id="case-status" value={status} onChange={(e) => update({ status: e.target.value === 'ALL' ? null : e.target.value, page: null })}>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s === 'ALL' ? 'All statuses' : CASE_STATUS_LABELS[s]}
                {data ? ` (${data.statusCounts[s]})` : ''}
              </option>
            ))}
          </Select>
        </div>
      </form>

      {error ? (
        <ErrorState title="Could not load cases" message={errorMessage(error)} onRetry={reload} />
      ) : (
        <>
          <p className="sr-only" aria-live="polite">
            {data && !loading ? `${data.total} ${data.total === 1 ? 'case' : 'cases'} found` : ''}
          </p>
          <DataTable
            caption="Cases"
            columns={columns}
            data={data?.items ?? []}
            keyField="id"
            isLoading={loading}
            sortColumn={sortBy}
            sortDirection={sortDir}
            onSort={onSort}
            onRowClick={(c) => navigate(`/cases/${c.id}`)}
            rowLabel={(c) => `Open case ${c.id}, FIR ${c.firNumber}`}
            mobileTitle={(c) => <span className="font-mono">{c.id}</span>}
            emptyMessage={search || status !== 'ALL' ? 'No cases match these filters.' : 'You do not have access to any cases yet.'}
          />
          {data && data.total > PAGE_SIZE && (
            <Pagination currentPage={data.page} totalPages={data.pageCount} totalItems={data.total} pageSize={PAGE_SIZE} onPageChange={(p) => update({ page: p === 1 ? null : String(p) })} className="mt-2 border border-border rounded-lg" />
          )}
        </>
      )}
    </>
  );
};
