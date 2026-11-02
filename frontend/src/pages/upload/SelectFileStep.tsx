import React from 'react';
import { Info, TriangleAlert } from 'lucide-react';
import type { SealedDocument } from '../../types';
import { FileDropzone } from '../../components/ui/FileDropzone';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { formatBytes, formatDateTimeIST } from '../../lib/format';
import { ACCEPTED_EXTENSIONS, type SelectedFile } from './wizardSchema';

interface SelectFileStepProps {
  selected: SelectedFile | null;
  progress: number | undefined;
  hashing: boolean;
  error: string | null;
  duplicates: SealedDocument[];
  /** Shown when a non-text draft is waiting for its file to be re-selected. */
  draftFileName: string | null;
  draftMismatch: string | null;
  onSelect: (file: File) => void;
}

export const SelectFileStep: React.FC<SelectFileStepProps> = ({
  selected,
  progress,
  hashing,
  error,
  duplicates,
  draftFileName,
  draftMismatch,
  onSelect,
}) => (
  <div className="space-y-4">
    {draftFileName && (
      <p className="flex items-start gap-2 rounded-md border border-equivalent/40 bg-equivalent-bg px-3 py-2 text-body-md text-text">
        <Info className="w-4 h-4 mt-0.5 shrink-0 text-equivalent" aria-hidden="true" />
        <span>
          File contents are not stored in drafts. Select <span className="font-mono">{draftFileName}</span> again to continue the
          draft. Its SHA-256 must match the one saved with the draft.
        </span>
      </p>
    )}
    {draftMismatch && (
      <p role="alert" className="flex items-start gap-2 rounded-md border border-inconclusive/40 bg-inconclusive-bg px-3 py-2 text-body-md text-inconclusive-text">
        <TriangleAlert className="w-4 h-4 mt-0.5 shrink-0 text-inconclusive" aria-hidden="true" />
        <span>{draftMismatch}</span>
      </p>
    )}

    <FileDropzone
      label={selected ? 'Replace the document' : 'Choose the document to seal'}
      accept={ACCEPTED_EXTENSIONS.join(',')}
      onFileSelect={onSelect}
      progress={progress}
      currentFile={selected ? { name: selected.name, size: selected.size, type: selected.type } : null}
      error={error}
      disabled={hashing}
    />

    {selected && selected.sha256 && !hashing && (
      <dl className="grid grid-cols-1 sm:grid-cols-[10rem_1fr] gap-x-4 gap-y-2 border border-border rounded-lg bg-surface p-4 text-body-md">
        <dt className="text-text-secondary">File name</dt>
        <dd className="font-mono break-all">{selected.name}</dd>
        <dt className="text-text-secondary">Size</dt>
        <dd className="font-mono">
          {formatBytes(selected.size)} ({selected.size.toLocaleString('en-IN')} bytes)
        </dd>
        <dt className="text-text-secondary">Type</dt>
        <dd>{selected.type || 'Unknown'}</dd>
        <dt className="text-text-secondary">SHA-256</dt>
        <dd className="min-w-0">
          <HashDisplay hash={selected.sha256} label="File SHA-256" className="w-full" />
        </dd>
      </dl>
    )}

    {duplicates.length > 0 && (
      <div role="status" className="flex items-start gap-2 rounded-md border border-equivalent/40 bg-equivalent-bg px-3 py-2 text-body-md text-text">
        <Info className="w-4 h-4 mt-0.5 shrink-0 text-equivalent" aria-hidden="true" />
        <div>
          {duplicates.map((d) => (
            <p key={d.id}>
              An identical file is already sealed as <span className="font-mono">{d.id}</span>, ledger entry{' '}
              <span className="font-mono">#{d.ledgerSeq}</span> (case <span className="font-mono">{d.caseId}</span>, sealed{' '}
              <span className="font-mono">{formatDateTimeIST(d.sealedAt)}</span>).
            </p>
          ))}
          <p className="mt-1 text-text-secondary">Sealing again creates a separate record.</p>
        </div>
      </div>
    )}
  </div>
);
