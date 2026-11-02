import React from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { UploadCloud, Lock, ShieldAlert, FileQuestion, Fingerprint } from 'lucide-react';
import { CASE_STATUS_LABELS, getCase } from '../../api/cases';
import { DOCUMENT_TYPE_LABELS } from '../../api/documents';
import { AUDIT_ACTION_LABELS } from '../../api/audit';
import { useSession } from '../../api/session';
import { errorMessage, isForbidden, isNotFound, useApi } from '../../api/useApi';
import { canSeeAccessRequests, hasPermission } from '../../store/sessionStore';
import { formatBytes, formatCount, formatDateTimeIST, formatRelative } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { VerdictBadge } from '../../components/domain/VerdictBadge';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { Badge } from '../../components/ui/Badge';
import { Skeleton } from '../../components/ui/Skeleton';
import { ErrorState } from '../../components/ui/ErrorState';
import { EmptyState } from '../../components/ui/EmptyState';
import type { SealedDocument, VerificationRecord } from '../../types';
import { STATUS_BADGE } from './CasesPage';

const linkButton = 'inline-flex items-center gap-2 h-[38px] px-3.5 rounded-md text-body-md font-medium';

export const CaseDetailPage: React.FC = () => {
  const { caseId = '' } = useParams();
  const { user } = useSession();
  const navigate = useNavigate();
  const { data, loading, error, reload } = useApi(() => getCase(caseId), [caseId]);
  const crumbs = [{ label: 'Cases', to: '/cases' }, { label: caseId }];

  if (error) {
    if (isForbidden(error) || isNotFound(error)) {
      const forbidden = isForbidden(error);
      return (
        <>
          <PageHeader title={forbidden ? 'No access to this case' : 'Case not found'} breadcrumbs={crumbs} />
          <EmptyState
            icon={forbidden ? <ShieldAlert className="w-6 h-6" aria-hidden="true" /> : <FileQuestion className="w-6 h-6" aria-hidden="true" />}
            title={forbidden ? `You cannot open ${caseId}` : `${caseId} does not exist`}
            description={errorMessage(error)}
            action={
              forbidden && canSeeAccessRequests(user.role) ? (
                <Link to="/access-requests" className={`${linkButton} bg-navy text-surface hover:bg-navy-hover`}>
                  Request access
                </Link>
              ) : (
                <Link to="/cases" className={`${linkButton} border border-border bg-surface hover:bg-canvas`}>
                  Back to cases
                </Link>
              )
            }
          />
        </>
      );
    }
    return (
      <>
        <PageHeader title="Case" breadcrumbs={crumbs} />
        <ErrorState title="Could not load the case" message={errorMessage(error)} onRetry={reload} />
      </>
    );
  }

  if (loading || !data) {
    return (
      <div aria-busy="true" aria-label="Loading case" className="space-y-4">
        <Skeleton height={64} />
        <Skeleton height={120} />
        <Skeleton height={240} />
      </div>
    );
  }

  const c = data.case;
  const canUpload = hasPermission(user.role, 'upload') && c.status !== 'CLOSED_DISPOSED';
  const canVerify = hasPermission(user.role, 'verify');

  const docColumns: Column<SealedDocument>[] = [
    {
      key: 'id',
      header: 'Document',
      hideOnMobile: true,
      render: (d) => (
        <span>
          <span className="block font-mono font-medium text-navy whitespace-nowrap">{d.id}</span>
          <span className="block text-body-sm text-text-secondary">{DOCUMENT_TYPE_LABELS[d.documentType]}</span>
        </span>
      ),
    },
    {
      key: 'fileName',
      header: 'File',
      className: 'min-w-[12rem]',
      render: (d) => (
        <span>
          <span className="block font-mono text-code-md break-all">{d.fileName}</span>
          <span className="block text-body-sm text-text-secondary font-mono">{formatBytes(d.fileSize)}</span>
        </span>
      ),
    },
    {
      key: 'seal',
      header: 'Seal',
      render: (d) => (
        <span>
          <Badge variant="identical" icon={<Lock className="w-3 h-3" aria-hidden="true" />}>
            Sealed · entry #{d.ledgerSeq}
          </Badge>
          <time dateTime={d.sealedAt} className="block font-mono text-code-sm text-text-secondary mt-1 whitespace-nowrap">
            {formatDateTimeIST(d.sealedAt)}
          </time>
          <span className="block text-body-sm text-text-secondary">{d.sealedBy}</span>
        </span>
      ),
    },
    { key: 'sha256', header: 'SHA-256', render: (d) => <HashDisplay hash={d.sha256} compact keep={6} label={`SHA-256 of ${d.id}`} /> },
    ...(canVerify
      ? [
          {
            key: 'actions',
            header: 'Action',
            render: (d: SealedDocument) => (
              <Link to={`/verify?doc=${d.id}`} className="inline-flex items-center gap-1.5 text-body-md font-medium text-navy hover:underline whitespace-nowrap">
                <Fingerprint className="w-4 h-4" aria-hidden="true" /> Verify<span className="sr-only"> a copy of {d.id}</span>
              </Link>
            ),
          },
        ]
      : []),
  ];

  const verColumns: Column<VerificationRecord>[] = [
    { key: 'id', header: 'Verification', hideOnMobile: true, render: (v) => <span className="font-mono font-medium text-navy whitespace-nowrap">{v.id}</span> },
    { key: 'verdict', header: 'Verdict', render: (v) => <VerdictBadge verdict={v.verdict} /> },
    {
      key: 'submittedFileName',
      header: 'Submitted copy',
      render: (v) => (
        <span>
          <span className="block font-mono text-code-md break-all">{v.submittedFileName}</span>
          <span className="block text-body-sm text-text-secondary">
            against <span className="font-mono">{v.sealedDocumentId}</span>
            {v.flaggedForInquiry && ' · flagged for inquiry'}
          </span>
        </span>
      ),
    },
    {
      key: 'verifiedAt',
      header: 'Verified',
      render: (v) => (
        <span>
          <time dateTime={v.verifiedAt} className="block font-mono text-code-md whitespace-nowrap">
            {formatDateTimeIST(v.verifiedAt)}
          </time>
          <span className="block text-body-sm text-text-secondary">
            {v.verifiedBy}, {v.verifierStation}
          </span>
        </span>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title={
          <>
            <span className="font-mono">{c.id}</span> · FIR <span className="font-mono">{c.firNumber}</span>
          </>
        }
        documentTitle={`${c.id} · FIR ${c.firNumber}`}
        description={c.title}
        breadcrumbs={crumbs}
        actions={
          canUpload && (
            <Link to={`/upload?case=${c.id}`} className={`${linkButton} bg-navy text-surface hover:bg-navy-hover`}>
              <UploadCloud className="w-4 h-4" aria-hidden="true" /> Upload document to this case
            </Link>
          )
        }
      />

      <section aria-label="Case details" className="bg-surface border border-border rounded-lg p-4 mb-6">
        <dl className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-x-6 gap-y-3">
          {[
            ['Status', <Badge key="s" variant={STATUS_BADGE[c.status]}>{CASE_STATUS_LABELS[c.status]}</Badge>],
            ['Station', `${c.station}, ${c.district}`],
            ['Investigating officer', c.assignedOfficer],
            ['Registered', <time key="t" dateTime={c.createdAt} className="font-mono text-code-md">{formatDateTimeIST(c.createdAt)}</time>],
            ['Complainant', c.complainant],
            ['Accused', c.accused],
            ['Sections', <span key="sec" className="font-mono text-code-md">{c.sections.join(', ')}</span>],
            ['Totals', `${formatCount(c.documentCount)} sealed · ${formatCount(c.verificationCount)} verifications${c.alteredCount ? ` · ${c.alteredCount} altered` : ''}`],
          ].map(([label, value]) => (
            <div key={label as string}>
              <dt className="text-label-caps text-text-secondary">{label}</dt>
              <dd className="text-body-md text-text mt-0.5">{value}</dd>
            </div>
          ))}
        </dl>
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 items-start">
        <div className="xl:col-span-2 space-y-6 min-w-0">
          <section aria-labelledby="docs-title">
            <h2 id="docs-title" className="text-headline-md text-navy mb-2">
              Sealed documents <span className="text-body-md text-text-secondary font-normal">({formatCount(data.documents.length)})</span>
            </h2>
            <DataTable
              caption={`Sealed documents for ${c.id}`}
              columns={docColumns}
              data={data.documents}
              keyField="id"
              mobileTitle={(d) => <span className="font-mono">{d.id}</span>}
              emptyMessage={
                <>
                  No documents sealed yet.
                  {canUpload && (
                    <>
                      {' '}
                      <Link to={`/upload?case=${c.id}`} className="text-navy underline">
                        Upload the first one
                      </Link>
                      .
                    </>
                  )}
                </>
              }
            />
          </section>

          <section aria-labelledby="vers-title">
            <h2 id="vers-title" className="text-headline-md text-navy mb-2">
              Verifications <span className="text-body-md text-text-secondary font-normal">({formatCount(data.verifications.length)})</span>
            </h2>
            <DataTable
              caption={`Verifications for ${c.id}`}
              columns={verColumns}
              data={data.verifications}
              keyField="id"
              onRowClick={(v) => navigate(`/verify/${v.id}`)}
              rowLabel={(v) => `Open verification ${v.id}`}
              mobileTitle={(v) => <span className="font-mono">{v.id}</span>}
              emptyMessage="No copies of this case's documents have been verified yet."
            />
          </section>
        </div>

        <section aria-labelledby="timeline-title" className="bg-surface border border-border rounded-lg min-w-0">
          <h2 id="timeline-title" className="text-headline-md text-navy px-4 py-3 border-b border-border">
            Case activity
          </h2>
          {data.activity.length === 0 ? (
            <p className="p-4 text-body-md text-text-secondary">No ledger entries reference this case.</p>
          ) : (
            <ol className="p-4 space-y-0">
              {data.activity.map((e, i) => (
                <li key={e.seq} className="relative pl-6 pb-4 last:pb-0">
                  {i < data.activity.length - 1 && <span className="absolute left-[5px] top-3 bottom-0 w-px bg-border" aria-hidden="true" />}
                  <span className="absolute left-0 top-1.5 w-[11px] h-[11px] rounded-full border-2 border-navy bg-surface" aria-hidden="true" />
                  <p className="text-body-md font-semibold text-text">
                    {AUDIT_ACTION_LABELS[e.action]} <span className="font-mono font-normal">{e.target}</span>
                  </p>
                  <p className="text-body-md text-text-secondary break-words">{e.details}</p>
                  <p className="text-body-sm text-text-secondary mt-0.5">
                    <span className="font-mono">#{e.seq}</span> · {e.actor} ·{' '}
                    <time dateTime={e.timestamp} title={formatDateTimeIST(e.timestamp, true)} className="font-mono">
                      {formatRelative(e.timestamp)}
                    </time>
                  </p>
                </li>
              ))}
            </ol>
          )}
        </section>
      </div>
    </>
  );
};
