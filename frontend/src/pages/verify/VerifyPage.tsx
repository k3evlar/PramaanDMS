import React, { useEffect, useId, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Search, Fingerprint, FileText, CheckCircle2, AlertTriangle } from 'lucide-react';
import { searchSealedDocuments, getSealedDocument, DOCUMENT_TYPE_LABELS } from '../../api/documents';
import { runVerification } from '../../api/verifications';
import { errorMessage, useApi } from '../../api/useApi';
import { hashFile } from '../../lib/hash';
import { formatBytes, formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { FileDropzone } from '../../components/ui/FileDropzone';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { Skeleton } from '../../components/ui/Skeleton';
import { ErrorState } from '../../components/ui/ErrorState';

const RESULT_LIMIT = 8;

/** Demo copies of FIR 214/2026 shipped in public/fixtures. */
const DEMO_FILES = [
  { name: 'FIR_214_2026_original.txt', label: 'Original' },
  { name: 'FIR_214_2026_reformatted.txt', label: 'Reformatted copy' },
  { name: 'FIR_214_2026_court_copy_altered.txt', label: 'Altered court copy' },
];

interface Candidate {
  file: File;
  progress: number;
  sha256: string | null;
}

function useDebounced<T>(value: T, ms: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return debounced;
}

export const VerifyPage: React.FC = () => {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const selectedId = params.get('doc');
  const [query, setQuery] = useState('');
  const debouncedQuery = useDebounced(query, 200);
  const searchId = useId();
  const listName = useId();

  const results = useApi(() => searchSealedDocuments(debouncedQuery), [debouncedQuery]);
  const selected = useApi(() => (selectedId ? getSealedDocument(selectedId) : Promise.resolve(null)), [selectedId]);

  const [candidate, setCandidate] = useState<Candidate | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  const select = (id: string) => setParams({ doc: id }, { replace: true });

  const takeFile = async (file: File) => {
    setFileError(null);
    setRunError(null);
    setCandidate({ file, progress: 0, sha256: null });
    try {
      const { sha256 } = await hashFile(file, (p) => setCandidate((c) => (c && c.file === file ? { ...c, progress: p } : c)));
      setCandidate((c) => (c && c.file === file ? { ...c, progress: 1, sha256 } : c));
    } catch (err) {
      setCandidate(null);
      setFileError(`Could not hash ${file.name}: ${errorMessage(err)}`);
    }
  };

  const loadDemo = async (name: string) => {
    try {
      const res = await fetch(`${import.meta.env.BASE_URL}fixtures/${name}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      await takeFile(new File([await res.arrayBuffer()], name, { type: 'text/plain' }));
    } catch (err) {
      setFileError(`Could not load the demo file: ${errorMessage(err)}`);
    }
  };

  const doc = selected.data?.document ?? null;
  const ready = Boolean(doc && candidate?.sha256);

  const run = async () => {
    if (!doc || !candidate?.sha256) return;
    setRunning(true);
    setRunError(null);
    try {
      const bytes = new Uint8Array(await candidate.file.arrayBuffer());
      const record = await runVerification({
        documentId: doc.id,
        fileName: candidate.file.name,
        mimeType: candidate.file.type || 'application/octet-stream',
        bytes,
        sha256: candidate.sha256,
      });
      navigate(`/verify/${record.id}`);
    } catch (err) {
      setRunError(errorMessage(err));
      setRunning(false);
    }
  };

  const hits = results.data ?? [];
  const shown = hits.slice(0, RESULT_LIMIT);

  return (
    <div>
      <PageHeader
        title="Verify a document"
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Verify document' }]}
        description="Check a copy against its sealed original. The SHA-256 of the copy is computed in your browser; the file is not uploaded."
      />

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">
        {/* Step 1 */}
        <section aria-labelledby="step-doc" className="bg-surface border border-border rounded-lg p-4 sm:p-5">
          <h2 id="step-doc" className="text-headline-md text-navy">
            1. Choose the sealed original
          </h2>
          <div className="mt-3">
            <label htmlFor={searchId} className="text-label-caps text-text-secondary">
              Search sealed documents
            </label>
            <div className="mt-1">
              <Input
                id={searchId}
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Case number, FIR, document ID or hash"
                leftIcon={<Search className="w-4 h-4" aria-hidden="true" />}
                aria-describedby={`${searchId}-count`}
              />
            </div>
            <p id={`${searchId}-count`} className="mt-1 text-body-sm text-text-secondary" aria-live="polite">
              {results.loading ? 'Searching…' : `${hits.length} sealed document${hits.length === 1 ? '' : 's'} found${hits.length > RESULT_LIMIT ? `, showing the ${RESULT_LIMIT} most recent` : ''}.`}
            </p>
          </div>

          {results.error ? (
            <ErrorState className="mt-3" title="Could not search sealed documents" message={errorMessage(results.error)} onRetry={results.reload} />
          ) : results.loading && !results.data ? (
            <div className="mt-3 space-y-2">
              {[0, 1, 2].map((i) => (
                <Skeleton key={i} height={64} />
              ))}
            </div>
          ) : (
            <fieldset className="mt-3">
              <legend className="sr-only">Sealed documents</legend>
              {shown.length === 0 ? (
                <p className="p-4 text-center text-body-md text-text-secondary border border-dashed border-border rounded-lg">No sealed document matches “{query}”.</p>
              ) : (
                <ul className="space-y-2">
                  {shown.map(({ document: d, caseTitle }) => {
                    const checked = d.id === selectedId;
                    return (
                      <li key={d.id}>
                        {/* The label's text is nested deeper than the rule inspects; it names the radio. */}
                        {/* eslint-disable-next-line jsx-a11y/label-has-associated-control */}
                        <label
                          className={`flex items-start gap-3 p-3 rounded-lg border cursor-pointer has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-teal/30 ${
                            checked ? 'border-teal bg-teal/5' : 'border-border hover:bg-canvas'
                          }`}
                        >
                          <input type="radio" name={listName} value={d.id} checked={checked} onChange={() => select(d.id)} className="mt-1 accent-navy w-4 h-4 shrink-0" />
                          <span className="min-w-0 flex-1">
                            <span className="font-mono text-code-lg text-navy mr-2">{d.id}</span>
                            <span className="text-body-md text-text break-all">{d.fileName}</span>
                            <span className="block text-body-sm text-text-secondary">
                              {DOCUMENT_TYPE_LABELS[d.documentType]} · <span className="font-mono">{d.caseId}</span> · <span className="font-mono">FIR {d.firNumber}</span>
                              {caseTitle && <> · {caseTitle}</>}
                            </span>
                            <span className="block text-body-sm text-text-secondary">
                              Sealed <span className="font-mono">{formatDateTimeIST(d.sealedAt)}</span> · SHA-256 <span className="font-mono">{d.sha256.slice(0, 12)}…</span>
                            </span>
                          </span>
                        </label>
                      </li>
                    );
                  })}
                </ul>
              )}
            </fieldset>
          )}
        </section>

        <div className="space-y-6">
          {/* Selected document */}
          <section aria-labelledby="selected-doc" className="bg-surface border border-border rounded-lg p-4 sm:p-5">
            <h2 id="selected-doc" className="text-headline-md text-navy">
              Selected original
            </h2>
            {!selectedId ? (
              <p className="mt-2 text-body-md text-text-secondary">No document selected yet. Choose one from the list.</p>
            ) : selected.loading && !selected.data ? (
              <Skeleton className="mt-3" height={120} />
            ) : selected.error ? (
              <ErrorState className="mt-3" title={`Could not load ${selectedId}`} message={errorMessage(selected.error)} />
            ) : doc ? (
              <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-body-md">
                <dt className="text-text-secondary">Document</dt>
                <dd className="min-w-0">
                  <span className="font-mono">{doc.id}</span> · <span className="break-all">{doc.fileName}</span>
                </dd>
                <dt className="text-text-secondary">Type</dt>
                <dd>
                  {DOCUMENT_TYPE_LABELS[doc.documentType]} · <span className="font-mono">{formatBytes(doc.fileSize)}</span>
                </dd>
                <dt className="text-text-secondary">Case</dt>
                <dd>
                  <span className="font-mono">{doc.caseId}</span> · <span className="font-mono">FIR {doc.firNumber}</span>
                  {selected.data?.caseTitle && <> · {selected.data.caseTitle}</>}
                </dd>
                <dt className="text-text-secondary">Sealed</dt>
                <dd>
                  <span className="font-mono">{formatDateTimeIST(doc.sealedAt)}</span> by {doc.sealedBy} · Ledger entry <span className="font-mono">#{doc.ledgerSeq}</span>
                </dd>
                <dt className="text-text-secondary">SHA-256</dt>
                <dd className="min-w-0">
                  <HashDisplay hash={doc.sha256} compact keep={14} label="Sealed SHA-256" />
                </dd>
              </dl>
            ) : null}
          </section>

          {/* Step 2 */}
          <section aria-labelledby="step-file" className="bg-surface border border-border rounded-lg p-4 sm:p-5">
            <h2 id="step-file" className="text-headline-md text-navy">
              2. Add the copy to check
            </h2>
            <FileDropzone
              className="mt-3"
              label="Choose the copy to verify"
              onFileSelect={takeFile}
              progress={candidate ? candidate.progress : undefined}
              currentFile={candidate ? { name: candidate.file.name, size: candidate.file.size, type: candidate.file.type } : null}
              error={fileError}
              disabled={running}
            />
            <div className="mt-3">
              <p className="text-body-sm text-text-secondary">Demo copies of FIR 214/2026:</p>
              <div className="mt-1 flex flex-wrap gap-2">
                {DEMO_FILES.map((f) => (
                  <Button key={f.name} size="sm" variant="secondary" leftIcon={<FileText className="w-3.5 h-3.5" aria-hidden="true" />} onClick={() => loadDemo(f.name)} disabled={running}>
                    {f.label}
                  </Button>
                ))}
              </div>
            </div>

            {candidate?.sha256 && (
              <div className="mt-4">
                <p className="text-body-sm text-text-secondary mb-1">SHA-256 of the copy</p>
                <HashDisplay hash={candidate.sha256} compact keep={14} label="Submitted SHA-256" />
                {doc && (
                  <p className={`mt-2 flex items-center gap-1.5 text-body-md font-semibold ${candidate.sha256 === doc.sha256 ? 'text-identical-text' : 'text-inconclusive-text'}`}>
                    {candidate.sha256 === doc.sha256 ? (
                      <>
                        <CheckCircle2 className="w-4 h-4 text-identical" aria-hidden="true" /> Hash matches the sealed original
                      </>
                    ) : (
                      <>
                        <AlertTriangle className="w-4 h-4 text-inconclusive" aria-hidden="true" /> Hash differs from the sealed original; run the check for a field-level comparison
                      </>
                    )}
                  </p>
                )}
              </div>
            )}

            {runError && (
              <p role="alert" className="mt-3 text-body-md text-altered-text bg-altered-bg border border-altered/30 rounded-md px-3 py-2">
                {runError}
              </p>
            )}

            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button size="lg" onClick={run} disabled={!ready} isLoading={running} leftIcon={<Fingerprint className="w-4 h-4" aria-hidden="true" />}>
                Run verification
              </Button>
              {!ready && !running && (
                <span className="text-body-sm text-text-secondary">
                  {!doc ? 'Choose a sealed original first.' : !candidate ? 'Add the copy to check.' : 'Hashing the copy…'}
                </span>
              )}
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};
