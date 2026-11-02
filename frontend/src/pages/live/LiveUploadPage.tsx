import React, { useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { UploadCloud } from 'lucide-react';
import { DOC_TYPE_LABELS, listCases, requestOcr, UPLOAD_ROLES, uploadDocument, type BackendDocType } from '../../api/live';
import { errorMessage, useApi } from '../../api/useApi';
import { formatBytes } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { Button } from '../../components/ui/Button';
import { Field } from '../../components/ui/Field';
import { FileDropzone } from '../../components/ui/FileDropzone';
import { Input } from '../../components/ui/Input';
import { Select } from '../../components/ui/Select';
import { ErrorState } from '../../components/ui/ErrorState';
import { toast } from '../../components/ui/Toast';

/** The backend's upload limits (REQUIREMENTS.md NFR-06 and section 4.4). */
const MAX_BYTES = 25 * 1024 * 1024;
const ACCEPT = '.pdf,.png,.jpg,.jpeg,.tif,.tiff,application/pdf,image/png,image/jpeg,image/tiff';
const DOC_TYPES = Object.keys(DOC_TYPE_LABELS) as BackendDocType[];

/**
 * Upload an original. The server checks the file, stores it write-once (COMPLIANCE lock),
 * records its SHA-256 and a custody event; then OCR starts in the background.
 * Signing and timestamping ("sealing") arrive in Phase 19.
 */
export const LiveUploadPage: React.FC = () => {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const cases = useApi(() => listCases(), []);
  const targets = useMemo(() => (cases.data ?? []).filter((c) => UPLOAD_ROLES.includes(c.your_role)), [cases.data]);
  const [caseId, setCaseId] = useState(params.get('case') ?? '');
  const [docType, setDocType] = useState<BackendDocType>('FIR');
  const [title, setTitle] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const chosenCase = caseId || targets[0]?.id || '';

  const pickFile = (f: File) => {
    setProblem(f.size > MAX_BYTES ? `The file is ${formatBytes(f.size)}. The limit is 25 MB.` : null);
    setFile(f);
    if (!title) setTitle(f.name.replace(/\.[^.]+$/, ''));
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return setProblem('Choose a file first.');
    if (!chosenCase) return setProblem('Choose a case.');
    if (!title.trim()) return setProblem('Enter a title.');
    setBusy(true);
    setProblem(null);
    try {
      const up = await uploadDocument(chosenCase, file, docType, title.trim());
      try {
        await requestOcr(up.document_id, up.version_no);
        toast.success('The original is stored write-once. Reading the text has started.', 'Uploaded');
      } catch (err) {
        toast.warning(`The original is stored, but reading the text did not start: ${errorMessage(err)}`, 'Uploaded');
      }
      navigate(`/documents/${up.document_id}`);
    } catch (err) {
      setProblem(errorMessage(err));
      setBusy(false);
    }
  };

  if (cases.error) return <ErrorState title="Could not load your cases" message={errorMessage(cases.error)} onRetry={cases.reload} />;

  return (
    <>
      <PageHeader
        title="Upload a document"
        description="The original is checked, stored write-once and given a SHA-256 fingerprint. It can never be changed or deleted; a correction is a new version."
      />
      <form onSubmit={submit} noValidate aria-label="Upload a document" className="bg-surface border border-border rounded-lg p-4 sm:p-6 space-y-4 max-w-3xl">
        <Field label="Case" required>
          <Select value={chosenCase} onChange={(e) => setCaseId(e.target.value)} disabled={cases.loading || targets.length === 0}>
            {targets.length === 0 && <option value="">{cases.loading ? 'Loading cases' : 'No case where you can upload'}</option>}
            {targets.map((c) => (
              <option key={c.id} value={c.id}>
                {c.case_number} · {c.title}
              </option>
            ))}
          </Select>
        </Field>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field label="Document type" required>
            <Select value={docType} onChange={(e) => setDocType(e.target.value as BackendDocType)}>
              {DOC_TYPES.map((t) => (
                <option key={t} value={t}>{DOC_TYPE_LABELS[t]}</option>
              ))}
            </Select>
          </Field>
          <Field label="Title" required>
            <Input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} placeholder="FIR 142/2026, Hill Road" />
          </Field>
        </div>
        <FileDropzone
          label="Original file"
          accept={ACCEPT}
          hint="PDF, PNG, JPEG or TIFF, up to 25 MB and 30 pages. English documents only."
          maxSizeBytes={MAX_BYTES}
          onFileSelect={pickFile}
          currentFile={file ? { name: file.name, size: file.size, type: file.type } : null}
          disabled={busy}
        />
        {problem && (
          <p role="alert" className="text-body-md text-altered-text">
            {problem}
          </p>
        )}
        <div className="flex justify-end">
          <Button type="submit" isLoading={busy} disabled={!file || targets.length === 0} leftIcon={<UploadCloud className="w-4 h-4" aria-hidden="true" />}>
            Upload and read
          </Button>
        </div>
        <p className="text-body-sm text-text-secondary">The upload, the storage lock and every later view are recorded in the custody log.</p>
      </form>
    </>
  );
};
