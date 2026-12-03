import React, { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { AlertTriangle, ChevronLeft, ChevronRight, FileQuestion, Fingerprint, Lock, ScanText, Stamp } from 'lucide-react';
import {
  DOC_TYPE_LABELS,
  FIELD_LABELS,
  FLAG_LABELS,
  getDocument,
  getFieldMap,
  getOcrJob,
  getOcrResult,
  getPageImage,
  getSeal,
  isFinished,
  listOcrJobs,
  listQrCopies,
  listVerifications,
  type BackendRole,
  READ_ROLES,
  requestOcr,
  UPLOAD_ROLES,
  type FieldEntry,
  type FieldMap,
  type LiveJob,
  type OcrResult,
} from '../../api/live';
import { backendRoleOf } from '../../api/http';
import { useSession } from '../../api/session';
import { errorMessage, isForbidden, isNotFound, useApi } from '../../api/useApi';
import { formatBytes, formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorState } from '../../components/ui/ErrorState';
import { Skeleton } from '../../components/ui/Skeleton';
import { toast } from '../../components/ui/Toast';
import { BoxedPage, type PageBox } from './BoxedPage';
import { CustodyPanel, StatusBadges } from './CustodyPanel';
import { QrCopiesPanel } from './QrCopiesPanel';
import { ForensicReportButton, ReportRow, Section63Button } from './ReportParts';
import { listDocumentReports, type ReportItem } from '../../api/staff';
import { TamperWindowPanel } from './TamperWindowPanel';
import { BackdatingPanel } from './BackdatingPanel';

/** Fields read with a word confidence below this are marked for a person to check. */
const LOW_CONFIDENCE = 0.9;
const POLL_MS = 2000;

const JOB_TEXT: Record<LiveJob['status'], string> = {
  queued: 'Waiting for the reader',
  running: 'Reading the document',
  done: 'Read',
  low_quality_input: 'Read, but some pages are low quality',
  failed: 'Reading failed',
};

export const LiveDocumentPage: React.FC = () => {
  const { documentId = '' } = useParams();
  const { user } = useSession();
  const doc = useApi(() => getDocument(documentId), [documentId]);
  const jobs = useApi(() => listOcrJobs(documentId), [documentId]);
  const [versionNo, setVersionNo] = useState<number | null>(null);
  const [starting, setStarting] = useState(false);
  const versions = doc.data?.versions ?? [];
  const version = versions.find((v) => v.version_no === versionNo) ?? versions[versions.length - 1];
  const job = jobs.data?.find((j) => j.version_no === version?.version_no);
  const role = backendRoleOf(user);
  const canRun = UPLOAD_ROLES.includes(role);
  const canRead = READ_ROLES.includes(role);
  const reports = useApi(() => (canRead ? listDocumentReports(documentId) : Promise.resolve([] as ReportItem[])), [documentId, canRead]);

  // Ask again every 2 s while the job is waiting or running.
  const reloadJobs = jobs.reload;
  useEffect(() => {
    if (!job || isFinished(job.status)) return;
    const t = setTimeout(reloadJobs, POLL_MS);
    return () => clearTimeout(t);
  }, [job, reloadJobs]);

  if (doc.error) {
    if (isForbidden(doc.error) || isNotFound(doc.error)) {
      return (
        <EmptyState
          icon={<FileQuestion className="w-6 h-6" aria-hidden="true" />}
          title={isForbidden(doc.error) ? 'You cannot open this document' : 'Document not found'}
          description={errorMessage(doc.error)}
          action={<Link to="/cases" className="text-navy underline">Back to cases</Link>}
        />
      );
    }
    return <ErrorState title="Could not load the document" message={errorMessage(doc.error)} onRetry={doc.reload} />;
  }
  if (!doc.data || !version) {
    return (
      <div aria-busy="true" aria-label="Loading document" className="space-y-4">
        <Skeleton height={64} />
        <Skeleton height={320} />
      </div>
    );
  }

  const start = async () => {
    setStarting(true);
    try {
      await requestOcr(doc.data!.id, version.version_no);
      jobs.reload();
    } catch (err) {
      toast.error(errorMessage(err), 'Could not start reading');
    } finally {
      setStarting(false);
    }
  };

  const d = doc.data;
  return (
    <>
      <PageHeader
        title={d.title}
        description={DOC_TYPE_LABELS[d.doc_type]}
        breadcrumbs={[{ label: 'Cases', to: '/cases' }, { label: 'Case', to: `/cases/${d.case_id}` }, { label: d.title }]}
      />

      <div className="flex flex-wrap gap-2 mb-4"><StatusBadges doc={d} /></div>

      <section aria-label="Stored original" className="bg-surface border border-border rounded-lg p-4 mb-6">
        <div className="flex flex-wrap items-center gap-3 mb-3">
          {versions.length > 1 && (
            <>
              <label htmlFor="version" className="text-body-sm text-text-secondary">Version</label>
              <select
                id="version"
                className="h-9 rounded-md border border-border bg-surface px-2 text-body-md"
                value={version.version_no}
                onChange={(e) => setVersionNo(Number(e.target.value))}
              >
                {versions.map((v) => (
                  <option key={v.version_no} value={v.version_no}>v{v.version_no}{v.reason ? `: ${v.reason}` : ''}</option>
                ))}
              </select>
            </>
          )}
          <Badge variant="identical" icon={<Lock className="w-3 h-3" aria-hidden="true" />}>
            Write-once · {version.lock_mode} lock until {formatDateTimeIST(version.retain_until)}
          </Badge>
        </div>
        <dl className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-x-6 gap-y-3">
          <Fact label="SHA-256"><HashDisplay hash={version.sha256} compact keep={8} label="SHA-256 of the stored original" /></Fact>
          <Fact label="File"><span className="font-mono text-code-md break-all">{version.original_name}</span></Fact>
          <Fact label="Size and pages">{formatBytes(version.size_bytes)} · {version.page_count} {version.page_count === 1 ? 'page' : 'pages'}</Fact>
          <Fact label="Uploaded">
            <time dateTime={version.uploaded_at} className="font-mono text-code-md">{formatDateTimeIST(version.uploaded_at)}</time>
            <span className="block text-body-sm text-text-secondary">{version.uploaded_by}</span>
          </Fact>
        </dl>
      </section>

      <CustodyPanel doc={d} role={role} onChanged={doc.reload} />

      <SealStatus documentId={d.id} versionNo={version.version_no} />

      <QrCopiesPanel documentId={d.id} versionNo={version.version_no} role={role} />

      <TamperWindowSection documentId={d.id} role={role} />

      {READ_ROLES.includes(role) && <BackdatingPanel documentId={d.id} versionNo={version.version_no} />}

      <Verifications documentId={d.id} canVerify={canRead} canStart={Boolean(job && isFinished(job.status) && job.status !== 'failed')}
        reports={reports.data ?? []} onReport={reports.reload} />

      {canRead && (
        <ReportsSection documentId={d.id} versionNo={version.version_no} canDraft={UPLOAD_ROLES.includes(role)} reports={reports} />
      )}

      {jobs.error ? (
        <ErrorState title="Could not load the reading status" message={errorMessage(jobs.error)} onRetry={jobs.reload} />
      ) : !job ? (
        <EmptyState
          icon={<ScanText className="w-6 h-6" aria-hidden="true" />}
          title="The text has not been read yet"
          description="Reading finds the words, the critical fields and their places on the page."
          action={canRun ? <Button onClick={start} isLoading={starting}>Read the document</Button> : undefined}
        />
      ) : (
        <Reading documentId={d.id} versionNo={version.version_no} pageCount={version.page_count} job={job} canRetry={canRun} onRetry={start} />
      )}
    </>
  );
};

/** The tamper window: who may read the custody timeline may read it (IO, Supervisor, Clerk members; Auditors do not use this screen). */
const TamperWindowSection: React.FC<{ documentId: string; role: BackendRole }> = ({ documentId, role }) => {
  const copies = useApi(() => (READ_ROLES.includes(role) ? listQrCopies(documentId) : Promise.resolve([])), [documentId, role]);
  if (!READ_ROLES.includes(role)) return null;
  return <TamperWindowPanel documentId={documentId} copies={(copies.data ?? []).map((c) => c.copy_id)} />;
};

/** The signed intake record and the time-stamp of this version (Phase 19). Asks again every 5 s while the time-stamp is pending. */
const SealStatus: React.FC<{ documentId: string; versionNo: number }> = ({ documentId, versionNo }) => {
  const seal = useApi(() => getSeal(documentId, versionNo), [documentId, versionNo]);
  const reload = seal.reload;
  const pending = seal.data?.sealed === true && seal.data.timestamp?.status === 'pending';
  useEffect(() => {
    if (!pending) return;
    const t = setTimeout(reload, 5000);
    return () => clearTimeout(t);
  }, [pending, seal.data, reload]);

  const s = seal.data;
  return (
    <section aria-labelledby="seal-title" className="bg-surface border border-border rounded-lg p-4 mb-6">
      <h2 id="seal-title" className="text-headline-md text-navy mb-2">Seal</h2>
      {seal.error ? (
        <p className="text-body-md text-text-secondary">The seal could not be loaded: {errorMessage(seal.error)}</p>
      ) : !s ? (
        <p className="text-body-md text-text-secondary">Loading.</p>
      ) : !s.sealed ? (
        <p className="text-body-md text-text-secondary">{s.message ?? 'Not sealed (stored before sealing existed)'}</p>
      ) : (
        <ul className="space-y-1 text-body-md text-text">
          <li className="flex flex-wrap items-center gap-2">
            <Badge variant={s.signature_check?.ok ? 'identical' : 'altered'} icon={<Stamp className="w-3 h-3" aria-hidden="true" />}>
              {s.signature_check?.ok ? 'Sealed' : 'Seal check failed'}
            </Badge>
            <span>
              {s.signature_check?.ok
                ? `Signature checked: OK (${s.algorithm}, key version ${s.key?.version}).`
                : `Signature check failed: ${(s.signature_check?.reasons ?? []).join('; ')}`}
            </span>
          </li>
          <li>
            {s.timestamp?.status === 'stamped' ? (
              s.timestamp.check.ok ? (
                <>
                  Time-stamped <time dateTime={s.timestamp.gen_time} className="font-mono text-code-md">{formatDateTimeIST(s.timestamp.gen_time)}</time> by{' '}
                  <span>{s.timestamp.tsa}</span>.
                </>
              ) : s.timestamp.check.certificate_available === false ? (
                <span>Time-stamp not checked: TSA certificate not available. {s.timestamp.check.reasons.join('; ')}</span>
              ) : (
                <span role="alert" className="text-altered-text">Time-stamp check failed: {s.timestamp.check.reasons.join('; ')}</span>
              )
            ) : (
              <>
                Timestamp pending. The time-stamp service has not answered yet ({s.timestamp?.tsa}); it is tried again on its own.
              </>
            )}
          </li>
        </ul>
      )}
    </section>
  );
};

/** Copies checked against this document (Phases 8 and 9), newest first. */
const Verifications: React.FC<{ documentId: string; canVerify: boolean; canStart: boolean; reports: ReportItem[]; onReport: () => void }> = ({ documentId, canVerify, canStart, reports, onReport }) => {
  const rows = useApi(() => (canVerify ? listVerifications(documentId) : Promise.resolve([])), [documentId, canVerify]);
  if (!canVerify) return null;
  return (
    <section aria-labelledby="verifications-title" className="bg-surface border border-border rounded-lg p-4 mb-6">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <h2 id="verifications-title" className="text-headline-md text-navy">Copies checked</h2>
        {canStart ? (
          <Link to={`/verify?document=${documentId}`} className="inline-flex items-center gap-2 h-11 px-4 rounded-md bg-navy text-surface text-body-sm hover:bg-navy-hover">
            <Fingerprint className="w-4 h-4" aria-hidden="true" /> Verify a copy
          </Link>
        ) : (
          <span className="text-body-sm text-text-secondary">A copy can be checked once the original has been read.</span>
        )}
      </div>
      {rows.error ? (
        <ErrorState title="Could not load the checks" message={errorMessage(rows.error)} onRetry={rows.reload} />
      ) : (rows.data ?? []).length === 0 ? (
        <p className="text-body-md text-text-secondary">{rows.loading ? 'Loading.' : 'No copy has been checked yet.'}</p>
      ) : (
        <ul className="divide-y divide-border">
          {(rows.data ?? []).map((r) => (
            <li key={r.verification_id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
              <Link to={`/verify/${r.verification_id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 min-h-11 hover:bg-canvas flex-1 min-w-0">
                <time dateTime={r.created_at} className="font-mono text-code-md">{formatDateTimeIST(r.created_at)}</time>
                <span className="text-body-md text-text">{r.verdict ? `${r.verdict}${r.severity && r.severity !== 'None' ? ` (${r.severity})` : ''}` : 'Not finished'}</span>
                <span className="text-body-sm text-text-secondary">v{r.version_no} · {r.created_by}</span>
              </Link>
              {r.verdict && (
                <ForensicReportButton
                  verificationId={r.verification_id}
                  existing={reports.find((x) => x.kind === 'forensic' && x.verification_id === r.verification_id)}
                  onMade={onReport}
                />
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};

const ReportsSection: React.FC<{ documentId: string; versionNo: number; canDraft: boolean; reports: { data: ReportItem[] | undefined; error: Error | null; loading: boolean; reload: () => void } }> = ({
  documentId,
  versionNo,
  canDraft,
  reports,
}) => {
  const list = reports.data ?? [];
  return (
    <section aria-labelledby="reports-title" className="bg-surface border border-border rounded-lg p-4 mb-6">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
        <h2 id="reports-title" className="text-headline-md text-navy">Reports</h2>
        {canDraft && (
          <Section63Button
            documentId={documentId}
            versionNo={versionNo}
            existing={list.find((r) => r.kind === 'section63' && r.version_no === versionNo)}
            onMade={reports.reload}
          />
        )}
      </div>
      <p className="text-body-sm text-text-secondary mb-2">
        Each report is signed and stored write-once. A report holds case content, so it is marked Restricted. It supports officer review and is not a legal finding.
        {canDraft ? ' The Section 63 draft is a draft for officer review: the declarations and signatures stay blank.' : ''}
      </p>
      {reports.error ? (
        <ErrorState title="Could not load the reports" message={errorMessage(reports.error)} onRetry={reports.reload} />
      ) : list.length === 0 ? (
        <p className="text-body-md text-text-secondary">{reports.loading ? 'Loading.' : 'No report has been made for this document yet. Use "Forensic report" next to a checked copy.'}</p>
      ) : (
        <ul className="divide-y divide-border">
          {list.map((r) => <ReportRow key={r.report_id} report={r} />)}
        </ul>
      )}
    </section>
  );
};

const Fact: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <div className="min-w-0">
    <dt className="text-label-caps text-text-secondary">{label}</dt>
    <dd className="text-body-md text-text mt-0.5">{children}</dd>
  </div>
);

const Reading: React.FC<{ documentId: string; versionNo: number; pageCount: number; job: LiveJob; canRetry: boolean; onRetry: () => void }> = ({
  documentId,
  versionNo,
  pageCount,
  job,
  canRetry,
  onRetry,
}) => {
  const finished = job.status === 'done' || job.status === 'low_quality_input';
  // The job list carries no result summary; the single job does (word count, field map).
  const detail = useApi(() => (finished ? getOcrJob(job.job_id) : Promise.resolve(null)), [job.job_id, finished]);
  const summary = detail.data?.result ?? job.result ?? null;
  const hasMap = Boolean(summary?.field_map);
  const result = useApi(() => (finished ? getOcrResult(job.job_id) : Promise.resolve(null)), [job.job_id, finished]);
  const fields = useApi(() => (finished && hasMap ? getFieldMap(job.job_id) : Promise.resolve(null)), [job.job_id, finished, hasMap]);

  if (job.status === 'failed') {
    return (
      <ErrorState
        title="Reading failed"
        message={job.error ?? 'The reader could not finish.'}
        onRetry={canRetry ? onRetry : undefined}
      />
    );
  }
  if (!finished) {
    return (
      <p role="status" aria-live="polite" className="bg-surface border border-border rounded-lg p-4 text-body-md text-text">
        {JOB_TEXT[job.status]}. This takes a few seconds per page.
      </p>
    );
  }
  return (
    <>
      <p role="status" className="text-body-md text-text-secondary mb-3">
        {JOB_TEXT[job.status]} with {job.engine}
        {summary ? ` · ${summary.word_count} words` : ''}
        {fields.data ? ` · ${fields.data.fields.length} fields and ${fields.data.entities.length} narrative entities fingerprinted` : ''}.
      </p>
      {summary && summary.low_quality_pages.length > 0 && (
        <p role="alert" className="flex gap-2 items-start bg-inconclusive-bg text-inconclusive-text rounded-lg p-3 mb-3 text-body-md">
          <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
          Page {summary.low_quality_pages.join(', ')} could not be straightened. Results there may be incomplete; a better scan helps.
        </p>
      )}
      {detail.data !== undefined && !hasMap && (
        <p className="bg-surface border border-border rounded-lg p-4 mb-3 text-body-md text-text-secondary">
          The text was read, but the field map was not made (the worker has no field key, or the step failed). Ask an administrator.
        </p>
      )}
      {result.error ? (
        <ErrorState title="Could not load the reading" message={errorMessage(result.error)} onRetry={result.reload} />
      ) : (
        <FieldsView documentId={documentId} versionNo={versionNo} pageCount={pageCount} ocr={result.data ?? null} map={fields.data ?? null} />
      )}
    </>
  );
};

const FieldsView: React.FC<{ documentId: string; versionNo: number; pageCount: number; ocr: OcrResult | null; map: FieldMap | null }> = ({
  documentId,
  versionNo,
  pageCount,
  ocr,
  map,
}) => {
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<string | null>(null);
  const ocrPage = ocr?.pages.find((p) => p.page === page);
  const onPage = useMemo(() => (map?.fields ?? []).filter((f) => f.boxes.some((b) => b[0] === page)), [map, page]);

  return (
    <div className="grid grid-cols-1 xl:grid-cols-5 gap-6 items-start">
      <section aria-label="Page preview" className="xl:col-span-3 min-w-0">
        <div className="flex items-center justify-between mb-2">
          <h2 className="text-headline-md text-navy">Page {page} of {pageCount}</h2>
          <div className="flex gap-1">
            <Button variant="secondary" size="sm" onClick={() => setPage((p) => p - 1)} disabled={page <= 1} aria-label="Previous page">
              <ChevronLeft className="w-4 h-4" aria-hidden="true" />
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setPage((p) => p + 1)} disabled={page >= pageCount} aria-label="Next page">
              <ChevronRight className="w-4 h-4" aria-hidden="true" />
            </Button>
          </div>
        </div>
        <PagePreview
          documentId={documentId}
          versionNo={versionNo}
          page={page}
          width={ocrPage?.width}
          height={ocrPage?.height}
          fields={onPage}
          selected={selected}
          onSelect={setSelected}
        />
        <p className="text-body-sm text-text-secondary mt-2">
          Boxes show where each field was read. Amber: low reading confidence, check it on the page. Red: a flag such as a look-alike character.
        </p>
      </section>
      <section aria-labelledby="fields-title" className="xl:col-span-2 min-w-0">
        <h2 id="fields-title" className="text-headline-md text-navy mb-2">Critical fields</h2>
        {!map ? (
          <p className="text-body-md text-text-secondary">No field map.</p>
        ) : (
          <FieldList map={map} page={page} selected={selected} onSelect={(k, p) => { setSelected(k); if (p) setPage(p); }} />
        )}
      </section>
    </div>
  );
};

const keyOf = (f: FieldEntry) => `${f.field}#${f.index}`;
const tone = (f: { conf: number | null; flags: string[] }): 'ok' | 'low' | 'flag' =>
  f.flags.length > 0 ? 'flag' : f.conf !== null && f.conf < LOW_CONFIDENCE ? 'low' : 'ok';

const PagePreview: React.FC<{
  documentId: string;
  versionNo: number;
  page: number;
  width?: number;
  height?: number;
  fields: FieldEntry[];
  selected: string | null;
  onSelect: (key: string) => void;
}> = ({ documentId, versionNo, page, width, height, fields, selected, onSelect }) => {
  const boxes: PageBox[] = fields.flatMap((f) =>
    f.boxes
      .filter((b) => b[0] === page)
      .map((b) => ({ id: keyOf(f), box: b, tone: tone(f), label: `${FIELD_LABELS[f.field] ?? f.field}: ${f.raw}` }))
  );
  return (
    <BoxedPage
      load={() => getPageImage(documentId, versionNo, page)}
      loadKey={`${documentId}/${versionNo}/${page}`}
      alt={`Page ${page} of the stored original`}
      width={width}
      height={height}
      boxes={boxes}
      selected={selected}
      onSelect={onSelect}
    />
  );
};

const FieldList: React.FC<{ map: FieldMap; page: number; selected: string | null; onSelect: (key: string, page: number | null) => void }> = ({
  map,
  page,
  selected,
  onSelect,
}) => (
  <>
    {map.warnings.length > 0 && (
      <ul className="mb-3 text-body-sm text-inconclusive-text">{map.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
    )}
    <ul className="divide-y divide-border border border-border rounded-lg bg-surface">
      {map.fields.map((f) => {
        const t = tone(f);
        const isSel = selected === keyOf(f);
        return (
          <li key={keyOf(f)}>
            <button
              type="button"
              onClick={() => onSelect(keyOf(f), f.page)}
              aria-pressed={isSel}
              className={`w-full text-left px-3 py-2 hover:bg-canvas ${isSel ? 'bg-canvas' : ''} ${f.page === page ? '' : 'opacity-80'}`}
            >
              <span className="flex items-center justify-between gap-2">
                <span className="text-body-sm text-text-secondary">{FIELD_LABELS[f.field] ?? f.field}{f.index > 0 ? ` ${f.index + 1}` : ''}</span>
                <span className="flex gap-1">
                  {t === 'low' && <Badge variant="inconclusive">Check: {Math.round((f.conf ?? 0) * 100)}%</Badge>}
                  {f.flags.map((fl) => <Badge key={fl} variant="altered">{FLAG_LABELS[fl] ?? fl}</Badge>)}
                  {!f.parsed && <Badge variant="outline">Not in a known format</Badge>}
                </span>
              </span>
              <span className="block font-mono text-code-md text-text break-words">{f.raw}</span>
              {f.parsed && f.value !== f.raw.toLowerCase() && (
                <span className="block font-mono text-code-sm text-text-secondary break-words">Compared as {f.value}</span>
              )}
            </button>
          </li>
        );
      })}
    </ul>
    {map.entities.length > 0 && (
      <details className="mt-3">
        <summary className="cursor-pointer text-body-md text-navy">Narrative entities ({map.entities.length})</summary>
        <ul className="mt-2 text-body-sm space-y-1">
          {map.entities.map((e, i) => (
            <li key={i} className="font-mono">
              <span className="text-text-secondary">{e.type}</span> {e.raw}
            </li>
          ))}
        </ul>
      </details>
    )}
    <p className="mt-3 text-body-sm text-text-secondary">
      Each value is fingerprinted with HMAC-SHA-256 (key <span className="font-mono">{map.key_id}</span>, rules v{map.rules_version}). The
      fingerprints, not the values, are used to check copies later.
    </p>
  </>
);
