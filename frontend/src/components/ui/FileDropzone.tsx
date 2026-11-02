import React, { useId, useRef, useState } from 'react';
import { UploadCloud, FileText, AlertCircle } from 'lucide-react';
import { formatBytes } from '../../lib/format';

export interface FileDropzoneProps {
  onFileSelect: (file: File) => void;
  /** Accessible name, e.g. "Choose the document to seal". */
  label: string;
  accept?: string;
  hint?: string;
  maxSizeBytes?: number;
  /** 0–1 while hashing; undefined when idle. */
  progress?: number;
  progressLabel?: string;
  currentFile?: { name: string; size: number; type: string } | null;
  error?: string | null;
  disabled?: boolean;
  className?: string;
}

/** Drag-and-drop or browse. Keyboard: Tab to focus, Enter/Space to open the file picker. */
export const FileDropzone: React.FC<FileDropzoneProps> = ({
  onFileSelect,
  label,
  accept = '.txt,.pdf,.jpg,.jpeg,.png',
  hint = 'Plain text (.txt), PDF, or image (.jpg, .png)',
  maxSizeBytes = 200 * 1024 * 1024,
  progress,
  progressLabel = 'Computing SHA-256',
  currentFile,
  error,
  disabled = false,
  className = '',
}) => {
  const [dragOver, setDragOver] = useState(false);
  const [sizeError, setSizeError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const hintId = useId();
  const errorId = useId();
  const shownError = error ?? sizeError;

  const take = (file: File | undefined) => {
    if (!file || disabled) return;
    if (file.size > maxSizeBytes) {
      setSizeError(`${file.name} is ${formatBytes(file.size)}. The limit is ${formatBytes(maxSizeBytes)}.`);
      return;
    }
    setSizeError(null);
    onFileSelect(file);
  };

  const busy = progress !== undefined && progress < 1;
  const pct = progress === undefined ? 0 : Math.round(progress * 100);

  return (
    <div className={`w-full ${className}`}>
      <button
        type="button"
        disabled={disabled}
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          take(e.dataTransfer.files[0]);
        }}
        aria-describedby={`${hintId}${shownError ? ` ${errorId}` : ''}`}
        className={`w-full flex flex-col items-center justify-center gap-2 p-6 sm:p-8 border-2 border-dashed rounded-lg text-center transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
          shownError ? 'border-altered bg-altered-bg/40' : dragOver ? 'border-teal bg-teal/5' : 'border-border bg-canvas hover:border-teal'
        }`}
      >
        <span className="w-11 h-11 rounded-full bg-surface border border-border flex items-center justify-center">
          {currentFile ? <FileText className="w-5 h-5 text-navy" aria-hidden="true" /> : <UploadCloud className="w-5 h-5 text-teal" aria-hidden="true" />}
        </span>
        <span className="text-body-lg font-semibold text-navy">{label}</span>
        <span id={hintId} className="text-body-md text-text-secondary">
          {currentFile ? (
            <>
              <span className="font-mono text-text break-all">{currentFile.name}</span> · <span className="font-mono">{formatBytes(currentFile.size)}</span>
              {currentFile.type && <> · {currentFile.type}</>}. Choose or drop another file to replace it.
            </>
          ) : (
            <>Drag a file here, or press to browse. {hint}.</>
          )}
        </span>
      </button>
      <input
        ref={inputRef}
        type="file"
        accept={accept}
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => {
          take(e.target.files?.[0]);
          e.target.value = '';
        }}
      />

      {progress !== undefined && (
        <div className="mt-3">
          <div className="flex justify-between text-body-sm text-text-secondary mb-1">
            <span>{busy ? `${progressLabel}…` : 'SHA-256 computed'}</span>
            <span className="font-mono">{pct}%</span>
          </div>
          <div
            role="progressbar"
            aria-label={progressLabel}
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={pct}
            className="h-2 w-full bg-canvas border border-border rounded-full overflow-hidden"
          >
            <div className="h-full bg-teal transition-[width] duration-150" style={{ width: `${pct}%` }} />
          </div>
        </div>
      )}

      {shownError && (
        <p id={errorId} role="alert" className="mt-2 flex items-start gap-1.5 text-body-md text-altered-text">
          <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
          {shownError}
        </p>
      )}
    </div>
  );
};
