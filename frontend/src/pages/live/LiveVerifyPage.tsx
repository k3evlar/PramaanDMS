import React, { useRef, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Camera, FileUp, Trash2 } from 'lucide-react';
import {
  DOC_TYPE_LABELS,
  getDocument,
  listCases,
  listDocuments,
  sendForVerify,
  type LiveDocument,
} from '../../api/live';
import { errorMessage, useApi } from '../../api/useApi';
import { formatBytes } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { Button } from '../../components/ui/Button';
import { Checkbox } from '../../components/ui/Checkbox';
import { ErrorState } from '../../components/ui/ErrorState';
import { Skeleton } from '../../components/ui/Skeleton';

/** Same limits as the backend (app/verify/service.py); the backend checks them again. */
const MAX_FILES = 30;
const ACCEPT = '.pdf,.tif,.tiff,.png,.jpg,.jpeg,application/pdf,image/tiff,image/png,image/jpeg';
const isImage = (f: File) => /\.(png|jpe?g)$/i.test(f.name) || f.type === 'image/png' || f.type === 'image/jpeg';

/** Why the chosen files cannot be one copy, or null. Mirrors the backend's file rules. */
export function filesProblem(files: File[]): string | null {
  if (files.length === 0) return 'Choose the copy to check, or take a photo of each page.';
  if (files.length > MAX_FILES) return `At most ${MAX_FILES} files.`;
  if (files.length > 1 && !files.every(isImage)) {
    return 'Send one PDF or TIFF on its own, or one photo (PNG or JPEG) per page.';
  }
  return null;
}

/**
 * Verify (live): pick the stored document, send a copy (a file, or photos taken on the phone,
 * one per page), then see the result on its own page. The comparison runs on the server.
 */
export const LiveVerifyPage: React.FC = () => {
  const [params, setParams] = useSearchParams();
  const documentId = params.get('document');
  return (
    <>
      <PageHeader
        title="Verify a copy"
        description="Check a copy (a print, a scan or a phone photo) against the stored original. The result is an aid to investigation, not a legal ruling."
      />
      {documentId ? (
        <CopyForm documentId={documentId} onChangeDocument={() => setParams({})} />
      ) : (
        <DocumentPicker onPick={(id) => setParams({ document: id })} />
      )}
    </>
  );
};

const DocumentPicker: React.FC<{ onPick: (documentId: string) => void }> = ({ onPick }) => {
  const cases = useApi(() => listCases(), []);
  const [caseId, setCaseId] = useState('');
  const docs = useApi(() => (caseId ? listDocuments(caseId) : Promise.resolve([] as LiveDocument[])), [caseId]);

  if (cases.error) return <ErrorState title="Could not load cases" message={errorMessage(cases.error)} onRetry={cases.reload} />;
  return (
    <section aria-labelledby="pick-title" className="bg-surface border border-border rounded-lg p-4 max-w-2xl space-y-4">
      <h2 id="pick-title" className="text-headline-md text-navy">1. Which stored document is this a copy of?</h2>
      <div>
        <label htmlFor="case" className="block text-body-sm text-text-secondary mb-1">Case</label>
        <select
          id="case"
          className="w-full h-11 rounded-md border border-border bg-surface px-2 text-body-md"
          value={caseId}
          onChange={(e) => setCaseId(e.target.value)}
          disabled={cases.loading}
        >
          <option value="">{cases.loading ? 'Loading cases' : 'Choose a case'}</option>
          {(cases.data ?? []).map((c) => (
            <option key={c.id} value={c.id}>{c.case_number}: {c.title}</option>
          ))}
        </select>
      </div>
      {caseId && (
        docs.error ? (
          <ErrorState title="Could not load documents" message={errorMessage(docs.error)} onRetry={docs.reload} />
        ) : docs.loading ? (
          <Skeleton height={44} />
        ) : (docs.data ?? []).length === 0 ? (
          <p className="text-body-md text-text-secondary">This case has no stored documents yet.</p>
        ) : (
          <ul className="divide-y divide-border border border-border rounded-lg" aria-label="Documents in the case">
            {(docs.data ?? []).map((d) => (
              <li key={d.id}>
                <button type="button" onClick={() => onPick(d.id)} className="w-full text-left px-3 py-3 min-h-11 hover:bg-canvas">
                  <span className="block text-body-md text-text font-medium">{d.title}</span>
                  <span className="block text-body-sm text-text-secondary">{DOC_TYPE_LABELS[d.doc_type]} · {d.versions.length} {d.versions.length === 1 ? 'version' : 'versions'}</span>
                </button>
              </li>
            ))}
          </ul>
        )
      )}
    </section>
  );
};

const CopyForm: React.FC<{ documentId: string; onChangeDocument: () => void }> = ({ documentId, onChangeDocument }) => {
  const navigate = useNavigate();
  const doc = useApi(() => getDocument(documentId), [documentId]);
  const [versionNo, setVersionNo] = useState<number | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [redacted, setRedacted] = useState(false);
  const [sending, setSending] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const cameraInput = useRef<HTMLInputElement>(null);

  if (doc.error) return <ErrorState title="Could not load the document" message={errorMessage(doc.error)} onRetry={doc.reload} />;
  if (!doc.data) return <Skeleton height={240} aria-label="Loading document" />;
  const d = doc.data;
  const version = d.versions.find((v) => v.version_no === versionNo) ?? d.versions[d.versions.length - 1];

  const add = (list: FileList | null) => {
    if (!list) return;
    // Copy now: the input is cleared right after this call (so the same file can be chosen again),
    // and in Chrome clearing it empties this same FileList before React runs the state update.
    const picked = Array.from(list);
    setFiles((old) => [...old, ...picked]);
    setProblem(null);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    const p = filesProblem(files);
    if (p) {
      setProblem(p);
      return;
    }
    setSending(true);
    setProblem(null);
    try {
      const out = await sendForVerify(d.id, version.version_no, files, redacted);
      navigate(`/verify/${out.verification_id}`);
    } catch (err) {
      setProblem(errorMessage(err));
      setSending(false);
    }
  };

  return (
    <form onSubmit={submit} className="bg-surface border border-border rounded-lg p-4 max-w-2xl space-y-5" aria-label="Copy to check">
      <div>
        <h2 className="text-headline-md text-navy">1. Stored original</h2>
        <p className="text-body-md text-text mt-1">
          <Link to={`/documents/${d.id}`} className="text-navy underline">{d.title}</Link>
          <span className="text-text-secondary"> · {DOC_TYPE_LABELS[d.doc_type]}</span>
        </p>
        {d.versions.length > 1 && (
          <div className="mt-2">
            <label htmlFor="version" className="block text-body-sm text-text-secondary mb-1">Version</label>
            <select
              id="version"
              className="w-full h-11 rounded-md border border-border bg-surface px-2 text-body-md"
              value={version.version_no}
              onChange={(e) => setVersionNo(Number(e.target.value))}
            >
              {d.versions.map((v) => (
                <option key={v.version_no} value={v.version_no}>v{v.version_no}{v.reason ? `: ${v.reason}` : ''}</option>
              ))}
            </select>
          </div>
        )}
        <button type="button" onClick={onChangeDocument} className="mt-2 text-body-sm text-navy underline min-h-11">Choose another document</button>
      </div>

      <div>
        <h2 className="text-headline-md text-navy">2. The copy</h2>
        <p className="text-body-sm text-text-secondary mt-1">
          One PDF or TIFF, or one photo per page in page order. Photograph each page flat, in good light, with all four edges in view.
        </p>
        <div className="flex flex-col sm:flex-row gap-2 mt-3">
          <Button type="button" size="lg" variant="teal" onClick={() => cameraInput.current?.click()} className="w-full sm:w-auto justify-center"
            leftIcon={<Camera className="w-5 h-5" aria-hidden="true" />}>
            Take a photo of a page
          </Button>
          <Button type="button" size="lg" variant="secondary" onClick={() => fileInput.current?.click()} className="w-full sm:w-auto justify-center"
            leftIcon={<FileUp className="w-5 h-5" aria-hidden="true" />}>
            Choose files
          </Button>
        </div>
        {/* On a phone, capture opens the camera; on a laptop it falls back to a file picker. */}
        <input ref={cameraInput} type="file" accept="image/*" capture="environment" className="sr-only" aria-label="Take a photo of a page" tabIndex={-1}
          onChange={(e) => { add(e.target.files); e.target.value = ''; }} />
        <input ref={fileInput} type="file" accept={ACCEPT} multiple className="sr-only" aria-label="Choose files" tabIndex={-1}
          onChange={(e) => { add(e.target.files); e.target.value = ''; }} />
        {files.length > 0 && (
          <ol className="mt-3 divide-y divide-border border border-border rounded-lg" aria-label="Files to send">
            {files.map((f, i) => (
              <li key={`${f.name}-${i}`} className="flex items-center gap-2 px-3 py-2">
                <span className="text-body-sm text-text-secondary w-14 shrink-0">Page {i + 1}</span>
                <span className="font-mono text-code-md break-all flex-1 min-w-0">{f.name}</span>
                <span className="text-body-sm text-text-secondary shrink-0">{formatBytes(f.size)}</span>
                <button type="button" className="p-2 min-h-11 min-w-11 flex items-center justify-center rounded-md hover:bg-canvas"
                  aria-label={`Remove ${f.name}`} onClick={() => setFiles((old) => old.filter((_, j) => j !== i))}>
                  <Trash2 className="w-4 h-4" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ol>
        )}
      </div>

      <Checkbox
        label="This copy has blacked-out (redacted) parts"
        description="Redacted copies are not compared in this version. They are stored and marked Not supported."
        checked={redacted}
        onChange={(e) => setRedacted(e.target.checked)}
      />

      {problem && <p role="alert" className="text-body-md text-altered-text">{problem}</p>}

      <Button type="submit" size="lg" isLoading={sending} className="w-full sm:w-auto justify-center">
        Check the copy
      </Button>
      <p className="text-body-sm text-text-secondary">
        The copy is stored write-once with the case, so the check can be run again on the same bytes. Reading takes a few seconds per page.
      </p>
    </form>
  );
};
