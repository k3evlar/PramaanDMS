import React, { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ChevronLeft, ChevronRight, CircleHelp, Equal, FileQuestion, OctagonAlert, RotateCcw, ShieldCheck, ShieldOff, type LucideIcon } from 'lucide-react';
import {
  FIELD_LABELS,
  getChangeValues,
  getCopyPage,
  getDocument,
  getPageImage,
  getVerification,
  READ_ROLES,
  rerunVerification,
  type ChangeItem,
  type ChangeText,
  type LiveVerdict,
  type LiveVerification,
  type PageSize,
  type Severity,
  type VerdictName,
} from '../../api/live';
import { BACKEND_ROLE } from '../../api/http';
import { useSession } from '../../api/session';
import { errorMessage, isForbidden, isNotFound, useApi } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorState } from '../../components/ui/ErrorState';
import { Skeleton } from '../../components/ui/Skeleton';
import { toast } from '../../components/ui/Toast';
import { BoxedPage, type PageBox } from './BoxedPage';
import { ForensicReportButton, ReportRow } from './ReportParts';
import { listDocumentReports } from '../../api/staff';

const POLL_MS = 2000;

interface VerdictLook {
  icon: LucideIcon;
  box: string;
  text: string;
  explain: string;
}

/** How each result looks and what it means. Plain words; no claim beyond what was compared. */
export const VERDICT_LOOK: Record<VerdictName, VerdictLook> = {
  Identical: {
    icon: ShieldCheck,
    box: 'bg-identical-bg border-identical',
    text: 'text-identical-text',
    explain: 'The copy is the same file as the stored original, byte for byte (same SHA-256).',
  },
  Equivalent: {
    icon: Equal,
    box: 'bg-equivalent-bg border-equivalent',
    text: 'text-equivalent-text',
    explain:
      'Every critical field, narrative detail and the page count that were compared match the original. The layout or format may differ. Narrative wording, stamps and signatures are not compared in this version.',
  },
  Tampered: {
    icon: OctagonAlert,
    box: 'bg-altered-bg border-altered',
    text: 'text-altered-text',
    explain: 'At least one difference was read clearly on both sides. Each one is listed below with where it is on the page.',
  },
  Inconclusive: {
    icon: CircleHelp,
    box: 'bg-inconclusive-bg border-inconclusive',
    text: 'text-inconclusive-text',
    explain:
      'No clear change was found, but some parts could not be read well enough to check. They are listed below. A sharper scan or photo of those pages may settle it.',
  },
  'Not supported': {
    icon: ShieldOff,
    box: 'bg-canvas border-border',
    text: 'text-text',
    explain: 'The copy was stored but not compared.',
  },
};

const KIND_TEXT: Record<ChangeItem['kind'], string> = {
  field_changed: 'Value differs',
  field_added: 'Found only on the copy',
  field_removed: 'Not found on the copy',
  order_changed: 'Order differs',
  entity_changed: 'Narrative detail differs',
  entity_added: 'Only in the copy’s narrative',
  entity_removed: 'Missing from the copy’s narrative',
  page_count: 'Page count differs',
  narrative_wording_changed: 'Wording differs in these sentences',
  narrative_sentence_added: 'Sentences only in the copy',
  narrative_sentence_removed: 'Sentences missing from the copy',
  negation_flipped: 'A negation was added or removed',
  narrative_word_swapped: 'A word was replaced',
  narrative_unreadable: 'Narrative not checked',
  visual_removed: 'Missing on the copy',
  visual_changed: 'Differs on the copy',
  visual_added: 'New on the copy',
  visual_unreadable: 'Not checked',
};

/** Equivalent with the full Legal Hash (Phase 15): wording, stamps and signatures were compared too. */
const EQUIVALENT_FULL =
  'Every critical field, narrative detail, the narrative wording, the stamps and signatures and the page count that were compared match the original. The layout or format may differ.';

const COMPARED_RULES = ['fields_v1', 'legal_hash_v1'];

/** Narrative wording and stamp or signature items: the record holds no text for them (no
 * document content), so they are shown by their boxes on the pages. */
const PAGE_ONLY_KINDS: ReadonlySet<ChangeItem['kind']> = new Set([
  'narrative_wording_changed', 'narrative_sentence_added', 'narrative_sentence_removed', 'negation_flipped',
  'narrative_word_swapped', 'narrative_unreadable', 'visual_removed', 'visual_changed', 'visual_added', 'visual_unreadable',
]);
const ENTITY_KINDS: ReadonlySet<ChangeItem['kind']> = new Set(['entity_changed', 'entity_added', 'entity_removed']);

const OTHER_LABELS: Record<string, string> = {
  narrative: 'Narrative',
  pages: 'Pages',
  stamp: 'Stamp',
  signature: 'Signature',
  seal: 'Stamp or signature',
  seals: 'Stamps and signatures',
  annotation: 'Pen mark',
};

export const keyLabel = (key: string) => OTHER_LABELS[key] ?? FIELD_LABELS[key] ?? key;

/** Why an item went to "could not verify" (app/verify/rules.py, D114). */
export function whyUnsure(item: ChangeItem, minConf: number): string {
  const all = [...item.original, ...item.candidate];
  const low = all.filter((w) => w.conf === null || w.conf < minConf);
  if (item.detail === 'narrative not found') return 'The narrative was not found on one side.';
  if (item.kind === 'narrative_unreadable' || item.kind === 'visual_unreadable') return `${item.detail ?? 'Not checked'}.`;
  if (low.length > 0) {
    const worst = Math.min(...low.map((w) => w.conf ?? 0));
    return `Read with low confidence (${Math.round(worst * 100)}%, needs ${Math.round(minConf * 100)}%).`;
  }
  if (all.some((w) => !w.parsed)) return 'The text read is not in a known format, so it may be a misread.';
  if (item.kind === 'field_added' || item.kind === 'field_removed') return 'The field label was found on one side only, often a cropped or skewed photo.';
  if (item.key === 'narrative') return 'The reader may have split or joined words, or the page is low quality.';
  return 'Not read clearly enough to call it a change.';
}

const severityText = (s: Severity) => (s === 'None' ? '' : ` (${s})`);

export const LiveVerificationPage: React.FC = () => {
  const { verificationId = '' } = useParams();
  const { user } = useSession();
  const v = useApi(() => getVerification(verificationId), [verificationId]);
  const doc = useApi(() => (v.data ? getDocument(v.data.document_id) : Promise.resolve(null)), [v.data?.document_id]);
  const [rerunning, setRerunning] = useState(false);
  const canRun = READ_ROLES.includes(BACKEND_ROLE[user.role]);

  // Ask again every 2 s while the first run or a re-run is on its way.
  const status = v.data?.status;
  const reload = v.reload;
  useEffect(() => {
    if (status !== 'queued' && status !== 'running') return;
    const t = setTimeout(reload, POLL_MS);
    return () => clearTimeout(t);
  }, [status, v.data, reload]);

  if (v.error) {
    if (isForbidden(v.error) || isNotFound(v.error)) {
      return (
        <EmptyState
          icon={<FileQuestion className="w-6 h-6" aria-hidden="true" />}
          title={isForbidden(v.error) ? 'You cannot open this result' : 'Result not found'}
          description={errorMessage(v.error)}
          action={<Link to="/verify" className="text-navy underline">Verify a copy</Link>}
        />
      );
    }
    return <ErrorState title="Could not load the result" message={errorMessage(v.error)} onRetry={v.reload} />;
  }
  if (!v.data) {
    return (
      <div aria-busy="true" aria-label="Loading result" className="space-y-4">
        <Skeleton height={64} />
        <Skeleton height={240} />
      </div>
    );
  }

  const data = v.data;
  const title = doc.data?.title ?? 'Document';
  const rerun = async () => {
    setRerunning(true);
    try {
      await rerunVerification(data.verification_id);
      v.reload();
    } catch (err) {
      toast.error(errorMessage(err), 'Could not run it again');
    } finally {
      setRerunning(false);
    }
  };

  return (
    <>
      <PageHeader
        title="Verification result"
        documentTitle={`Verification of ${title}`}
        description={
          <>
            Copy of <Link to={`/documents/${data.document_id}`} className="text-navy underline">{title}</Link> (version {data.version_no}),
            sent by {data.created_by} on <time dateTime={data.created_at}>{formatDateTimeIST(data.created_at)}</time>.
          </>
        }
        breadcrumbs={[{ label: 'Verify', to: '/verify' }, { label: 'Result' }]}
        actions={
          canRun && data.verdict ? (
            <Button variant="secondary" onClick={rerun} isLoading={rerunning || status === 'queued' || status === 'running'}
              leftIcon={<RotateCcw className="w-4 h-4" aria-hidden="true" />}>
              Run again
            </Button>
          ) : undefined
        }
      />
      {!data.verdict ? (
        <Pending data={data} />
      ) : (
        <>
          <Result data={data} verdict={data.verdict} />
          {canRun && <ReportBox verificationId={data.verification_id} documentId={data.document_id} />}
        </>
      )}
    </>
  );
};

/** The signed forensic report of this check: make it once, then download it and check its signature. */
const ReportBox: React.FC<{ verificationId: string; documentId: string }> = ({ verificationId, documentId }) => {
  const reports = useApi(() => listDocumentReports(documentId), [documentId]);
  const mine = (reports.data ?? []).find((r) => r.kind === 'forensic' && r.verification_id === verificationId);
  return (
    <section aria-labelledby="report-title" className="bg-surface border border-border rounded-lg p-4 mb-6">
      <h2 id="report-title" className="text-headline-md text-navy mb-1">Forensic report</h2>
      <p className="text-body-sm text-text-secondary mb-2">
        A signed PDF of this result: the verdict, each change, the custody history, hashes, times, tool versions and the known error rates. It holds case content, so it is marked Restricted. It supports officer review and is not a legal finding.
      </p>
      {reports.error ? (
        <p className="text-body-md text-text-secondary">The reports could not be loaded: {errorMessage(reports.error)}</p>
      ) : mine ? (
        <ul><ReportRow report={mine} /></ul>
      ) : (
        <ForensicReportButton verificationId={verificationId} onMade={reports.reload} />
      )}
    </section>
  );
};

const Pending: React.FC<{ data: LiveVerification }> = ({ data }) =>
  data.status === 'failed' ? (
    <ErrorState title="The check failed" message={data.errors[data.errors.length - 1] ?? 'The worker could not finish.'} />
  ) : (
    <p role="status" aria-live="polite" className="bg-surface border border-border rounded-lg p-4 text-body-md text-text">
      {data.status === 'queued' ? 'Waiting for the reader.' : 'Reading the copy and comparing it with the original.'} This takes a few
      seconds per page ({data.page_count} {data.page_count === 1 ? 'page' : 'pages'}).
    </p>
  );

export const VerdictPanel: React.FC<{ verdict: LiveVerdict; message: string | null }> = ({ verdict, message }) => {
  const look = VERDICT_LOOK[verdict.verdict];
  const Icon = look.icon;
  const rec = verdict.record;
  return (
    <section aria-label="Result" className={`border-l-4 rounded-lg p-4 mb-6 ${look.box}`}>
      <div className="flex items-start gap-3">
        <Icon className={`w-7 h-7 shrink-0 ${look.text}`} aria-hidden="true" />
        <div className="min-w-0">
          <h2 className={`text-headline-lg font-semibold ${look.text}`}>{verdict.verdict}{severityText(verdict.severity)}</h2>
          <p className="text-body-md text-text mt-1">
            {message ?? (verdict.verdict === 'Equivalent' && rec.rule === 'legal_hash_v1' ? EQUIVALENT_FULL : look.explain)}
          </p>
          {verdict.verdict === 'Tampered' && (
            <p className="text-body-md text-text mt-1">
              {rec.changes.length} clear {rec.changes.length === 1 ? 'change' : 'changes'}
              {rec.could_not_verify.length > 0 ? `, and ${rec.could_not_verify.length} more that could not be checked` : ''}.
            </p>
          )}
          <p className="text-body-sm text-text-secondary mt-2">An aid to investigation, not a legal ruling. Draft for officer review.</p>
        </div>
      </div>
    </section>
  );
};

const Result: React.FC<{ data: LiveVerification; verdict: LiveVerdict }> = ({ data, verdict }) => {
  const rec = verdict.record;
  const compared = COMPARED_RULES.includes(rec.rule);
  const values = useApi(
    () => (compared ? getChangeValues(data.verification_id) : Promise.resolve(null)),
    [data.verification_id, compared]
  );
  return (
    <>
      <VerdictPanel verdict={verdict} message={data.message} />
      {(compared && (rec.changes.length > 0 || rec.could_not_verify.length > 0)) || rec.redaction.boxes.length > 0 ? (
        <ChangeView data={data} verdict={verdict} texts={values.data?.available ? values.data : null} />
      ) : null}
      {(rec.warnings?.length ?? 0) > 0 && (
        <section aria-labelledby="warnings-title" className="border border-border rounded-lg bg-surface p-4 mb-6">
          <h2 id="warnings-title" className="text-headline-md text-navy mb-2">Warnings</h2>
          <p className="text-body-sm text-text-secondary mb-2">
            Possible differences in stamps or signatures on a photo. Photos give more false alarms here, so these do not change the result. Look at the pages.
          </p>
          <ul className="list-disc pl-5 text-body-md text-text">
            {rec.warnings!.map((w, i) => (
              <li key={i}>
                {keyLabel(w.key)}: {KIND_TEXT[w.kind]}
                {w.original[0] ? ` (page ${w.original[0].page})` : w.candidate[0] ? ` (page ${w.candidate[0].page})` : ''}
              </li>
            ))}
          </ul>
        </section>
      )}
      <Reruns reruns={data.reruns} />
      <Details data={data} verdict={verdict} />
    </>
  );
};

interface Item {
  id: string;
  item: ChangeItem;
  text: ChangeText | null;
  unsure: boolean;
}

const firstPage = (where: ChangeItem['original']) => where.find((w) => w.page !== null)?.page ?? null;

/** The change list next to the original's and the copy's pages, with every item boxed. */
export const ChangeView: React.FC<{
  data: LiveVerification;
  verdict: LiveVerdict;
  texts: { changes: ChangeText[]; could_not_verify: ChangeText[] } | null;
}> = ({ data, verdict, texts }) => {
  const rec = verdict.record;
  const minConf = rec.thresholds?.min_conf ?? 0.8;
  const items: Item[] = useMemo(
    () => [
      ...rec.changes.map((item, i) => ({ id: `c${i}`, item, text: texts?.changes[i] ?? null, unsure: false })),
      ...rec.could_not_verify.map((item, i) => ({ id: `u${i}`, item, text: texts?.could_not_verify[i] ?? null, unsure: true })),
    ],
    [rec, texts]
  );
  const [selected, setSelected] = useState<string | null>(items[0]?.id ?? null);
  const o0 = firstPage(items[0]?.item.original ?? []);
  const c0 = firstPage(items[0]?.item.candidate ?? []);
  const [origPage, setOrigPage] = useState(o0 ?? c0 ?? 1);
  const [copyPage, setCopyPage] = useState(c0 ?? rec.redaction.boxes[0]?.[0] ?? o0 ?? 1);
  const origCount = rec.original.page_count;
  const copyCount = rec.candidate.page_count ?? data.page_count;

  const pick = (id: string) => {
    setSelected(id);
    const it = items.find((x) => x.id === id);
    if (!it) return;
    const o = firstPage(it.item.original);
    const c = firstPage(it.item.candidate);
    // A box on one side only (a stamp missing on the copy, a sentence only in the copy): open the
    // other side at the same page, where the change would be.
    if (o ?? c) setOrigPage((o ?? c) as number);
    if (c ?? o) setCopyPage((c ?? o) as number);
  };

  const boxesOn = (side: 'original' | 'candidate', page: number): PageBox[] => {
    const out: PageBox[] = [];
    for (const it of items) {
      for (const w of it.item[side]) {
        for (const b of w.boxes) {
          if (b[0] === page) out.push({ id: it.id, box: b, tone: it.unsure ? 'unsure' : 'changed', label: `${keyLabel(it.item.key)}: ${it.unsure ? 'could not verify' : 'changed'}` });
        }
      }
    }
    if (side === 'candidate') {
      rec.redaction.boxes.filter((b) => b[0] === page).forEach((b, i) => out.push({ id: `r${i}`, box: b, tone: 'redacted', label: 'Redaction box found' }));
    }
    return out;
  };

  const size = (pages: PageSize[] | undefined, page: number) => pages?.find((p) => p.page === page);
  const op = size(rec.original.pages, origPage);
  const cp = size(rec.candidate.pages, copyPage);

  return (
    <div className="grid grid-cols-1 xl:grid-cols-5 gap-6 items-start mb-6">
      {items.length > 0 && (
        <section aria-labelledby="changes-title" className="xl:col-span-2 min-w-0 xl:order-2">
          <h2 id="changes-title" className="text-headline-md text-navy mb-2">What differs</h2>
          {!texts && <p className="text-body-sm text-text-secondary mb-2">The text read on each side is not available for this result.</p>}
          <ul className="divide-y divide-border border border-border rounded-lg bg-surface">
            {items.map((it) => (
              <li key={it.id}>
                <button
                  type="button"
                  onClick={() => pick(it.id)}
                  aria-pressed={selected === it.id}
                  className={`w-full text-left px-3 py-3 min-h-11 hover:bg-canvas ${selected === it.id ? 'bg-canvas' : ''}`}
                >
                  <span className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-body-md font-medium text-text">{keyLabel(it.item.key)}</span>
                    {it.unsure ? (
                      <Badge variant="inconclusive">Could not verify</Badge>
                    ) : (
                      <Badge variant="altered">{it.item.major ? 'Major' : 'Minor'} change</Badge>
                    )}
                  </span>
                  <span className="block text-body-sm text-text-secondary mt-0.5">
                    {it.item.kind === 'page_count' ? it.item.detail : KIND_TEXT[it.item.kind]}
                    {it.item.key === 'narrative' && ENTITY_KINDS.has(it.item.kind) && it.item.detail && it.item.detail !== 'narrative not found' ? ` (${it.item.detail})` : ''}
                  </span>
                  {PAGE_ONLY_KINDS.has(it.item.kind) ? (
                    !it.unsure && <span className="block text-body-sm text-text-secondary mt-1">See the boxes on the pages.</span>
                  ) : (
                    it.text && it.item.kind !== 'page_count' && <Texts text={it.text} />
                  )}
                  {it.unsure && <span className="block text-body-sm text-inconclusive-text mt-1">{whyUnsure(it.item, minConf)}</span>}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section aria-label="Pages" className={`${items.length > 0 ? 'xl:col-span-3' : 'xl:col-span-5'} min-w-0 xl:order-1`}>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="min-w-0">
            <Pager label="Original" page={origPage} count={origCount} onPage={setOrigPage} />
            <BoxedPage
              load={() => getPageImage(data.document_id, data.version_no, origPage)}
              loadKey={`o/${data.document_id}/${data.version_no}/${origPage}`}
              alt={`Page ${origPage} of the stored original`}
              width={op?.width}
              height={op?.height}
              boxes={boxesOn('original', origPage)}
              selected={selected}
              onSelect={pick}
            />
          </div>
          <div className="min-w-0">
            <Pager label="Copy" page={copyPage} count={copyCount} onPage={setCopyPage} />
            <BoxedPage
              load={() => getCopyPage(data.verification_id, copyPage)}
              loadKey={`c/${data.verification_id}/${copyPage}`}
              alt={`Page ${copyPage} of the copy`}
              width={cp?.width}
              height={cp?.height}
              boxes={boxesOn('candidate', copyPage)}
              selected={selected}
              onSelect={pick}
            />
          </div>
        </div>
        <p className="text-body-sm text-text-secondary mt-2">
          Red boxes: a clear change. Amber dashed boxes: could not verify. Tap a box or a row to find it on both pages.
        </p>
      </section>
    </div>
  );
};

const Texts: React.FC<{ text: ChangeText }> = ({ text }) => {
  const show = (xs: Array<string | null>) => (xs.length === 0 ? 'not found' : xs.map((x) => x ?? '(not available)').join('; '));
  return (
    <dl className="mt-1 grid grid-cols-[4.5rem_1fr] gap-x-2 text-body-sm">
      <dt className="text-text-secondary">Original</dt>
      <dd className="font-mono text-code-md text-text break-words">{show(text.original)}</dd>
      <dt className="text-text-secondary">Copy</dt>
      <dd className="font-mono text-code-md text-text break-words">{show(text.candidate)}</dd>
    </dl>
  );
};

const Pager: React.FC<{ label: string; page: number; count: number; onPage: (p: number) => void }> = ({ label, page, count, onPage }) => (
  <div className="flex items-center justify-between mb-2">
    <h3 className="text-body-lg font-semibold text-navy">{label} · page {page} of {count}</h3>
    <div className="flex gap-1">
      <Button variant="secondary" size="sm" onClick={() => onPage(page - 1)} disabled={page <= 1} aria-label={`${label}: previous page`} className="min-h-11 min-w-11 justify-center">
        <ChevronLeft className="w-4 h-4" aria-hidden="true" />
      </Button>
      <Button variant="secondary" size="sm" onClick={() => onPage(page + 1)} disabled={page >= count} aria-label={`${label}: next page`} className="min-h-11 min-w-11 justify-center">
        <ChevronRight className="w-4 h-4" aria-hidden="true" />
      </Button>
    </div>
  </div>
);

const Reruns: React.FC<{ reruns: LiveVerdict[] }> = ({ reruns }) =>
  reruns.length === 0 ? null : (
    <section aria-labelledby="reruns-title" className="mb-6">
      <h2 id="reruns-title" className="text-headline-md text-navy mb-2">Run again</h2>
      <ul className="divide-y divide-border border border-border rounded-lg bg-surface">
        {reruns.map((r) => (
          <li key={r.verdict_id} className="px-3 py-2 text-body-md flex flex-wrap gap-2 items-center">
            <time dateTime={r.created_at} className="font-mono text-code-md">{formatDateTimeIST(r.created_at)}</time>
            <span>{r.verdict}{severityText(r.severity)}</span>
            {r.matches_first ? (
              <Badge variant="identical">Same result as the first run</Badge>
            ) : (
              <Badge variant="altered">Differs from the first run in: {(r.differs_in ?? []).join(', ')}</Badge>
            )}
          </li>
        ))}
      </ul>
    </section>
  );

const Details: React.FC<{ data: LiveVerification; verdict: LiveVerdict }> = ({ data, verdict }) => {
  const rec = verdict.record;
  return (
    <details className="bg-surface border border-border rounded-lg p-4">
      <summary className="cursor-pointer text-body-md text-navy min-h-11 flex items-center">What was compared, and with which versions</summary>
      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3 mt-3">
        <Fact label="SHA-256 of the original"><HashDisplay hash={rec.original.sha256} compact keep={8} label="SHA-256 of the stored original" /></Fact>
        <Fact label="SHA-256 of the copy"><HashDisplay hash={data.candidate_sha256} compact keep={8} label="SHA-256 of the copy" /></Fact>
        <Fact label="Rule">{rec.rule}</Fact>
        <Fact label="Pages">{rec.original.page_count} in the original, {rec.candidate.page_count ?? data.page_count} in the copy</Fact>
        {rec.thresholds && <Fact label="Confidence needed">{Math.round(rec.thresholds.min_conf * 100)}%</Fact>}
        {rec.ms !== undefined && <Fact label="Run time">{(rec.ms / 1000).toFixed(1)} s</Fact>}
      </dl>
      <h3 className="text-body-md font-semibold text-text mt-4 mb-1">Versions</h3>
      <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1 text-body-sm">
        {Object.entries(rec.versions).map(([k, val]) => (
          <div key={k} className="flex gap-2 min-w-0">
            <dt className="text-text-secondary">{k}</dt>
            <dd className="font-mono break-all">{typeof val === 'string' ? val : JSON.stringify(val)}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
};

const Fact: React.FC<{ label: string; children: React.ReactNode }> = ({ label, children }) => (
  <div className="min-w-0">
    <dt className="text-label-caps text-text-secondary">{label}</dt>
    <dd className="text-body-md text-text mt-0.5">{children}</dd>
  </div>
);
