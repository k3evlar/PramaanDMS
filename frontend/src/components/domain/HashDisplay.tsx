import React, { useEffect, useId, useRef, useState } from 'react';
import { Copy, Check } from 'lucide-react';
import { truncateMiddle } from '../../lib/format';

export interface HashDisplayProps {
  hash: string;
  /** Middle-truncate for table cells; the full value shows on hover and when the copy button has focus. */
  compact?: boolean;
  /** Characters kept on each side when compact. */
  keep?: number;
  /** What the hash is, for screen readers, e.g. "Sealed SHA-256". */
  label?: string;
  className?: string;
}

/** Spec: mono code-md, canvas background, 1px border, 4px radius, copy with 1.5 s "Hash copied". */
export const HashDisplay: React.FC<HashDisplayProps> = ({ hash, compact = false, keep = 8, label = 'SHA-256', className = '' }) => {
  const [copied, setCopied] = useState(false);
  const [showFull, setShowFull] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>();
  const tipId = useId();

  useEffect(() => () => clearTimeout(timer.current), []);

  const copy = async (e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await navigator.clipboard.writeText(hash);
    } catch {
      // Clipboard can be blocked (insecure context); the value is still selectable.
      return;
    }
    setCopied(true);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setCopied(false), 1500);
  };

  const truncated = compact && hash.length > keep * 2 + 1;
  const shown = truncated ? truncateMiddle(hash, keep) : hash;

  return (
    <span
      className={`relative inline-flex items-center gap-1 max-w-full bg-canvas border border-border rounded-sm pl-2 pr-1 py-1 text-code-md text-text ${className}`}
      onMouseEnter={() => truncated && setShowFull(true)}
      onMouseLeave={() => setShowFull(false)}
    >
      <span className={`select-all ${truncated ? 'whitespace-nowrap' : 'break-all'}`}>
        <span className="sr-only">{label}: </span>
        {truncated ? <span aria-hidden="true">{shown}</span> : shown}
        {truncated && <span className="sr-only">{hash}</span>}
      </span>
      {truncated && showFull && (
        <span
          id={tipId}
          role="tooltip"
          className="absolute left-0 bottom-full mb-1 z-50 max-w-[min(90vw,36rem)] break-all rounded bg-navy px-2 py-1 text-code-sm text-surface shadow-tier-2"
        >
          {hash}
        </span>
      )}
      <button
        type="button"
        onClick={copy}
        onFocus={() => truncated && setShowFull(true)}
        onBlur={() => setShowFull(false)}
        aria-label={`Copy ${label}`}
        aria-describedby={truncated && showFull ? tipId : undefined}
        className="relative p-1 rounded text-text-secondary hover:text-navy hover:bg-border/50 shrink-0 print:hidden"
      >
        {copied ? <Check className="w-3.5 h-3.5 text-identical" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
        {copied && (
          <span className="absolute right-0 bottom-full mb-1 whitespace-nowrap rounded bg-navy px-2 py-1 text-body-sm font-sans text-surface shadow-tier-2">
            Hash copied
          </span>
        )}
      </button>
      <span className="sr-only" aria-live="polite">
        {copied ? 'Hash copied' : ''}
      </span>
    </span>
  );
};
