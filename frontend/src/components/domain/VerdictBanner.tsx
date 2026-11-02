import React from 'react';
import { Info } from 'lucide-react';
import type { Verdict } from '../../types';
import { formatOffsetHex } from '../../lib/format';
import { HashDisplay } from './HashDisplay';
import { VERDICT_META } from './verdictMeta';

export const STATUTORY_NOTICE =
  'This is an automated aid to investigation under BSA §63 (formerly IEA §65B), not a judicial finding.';

export interface VerdictBannerProps {
  verdict: Verdict;
  summary: string;
  sealedFileName: string;
  submittedFileName: string;
  sealedHash: string;
  submittedHash: string;
  ledgerSeq: number;
  firstDiffOffset: number | null;
  /** Heading level for the verdict title; the page h1 sits above it. */
  headingLevel?: 2 | 3;
  className?: string;
}

/**
 * Top-level verdict. Spec: 8px radius, 16px padding, 2px left accent in the
 * verdict colour, icon + title, both hashes, and the statutory notice.
 */
export const VerdictBanner: React.FC<VerdictBannerProps> = ({
  verdict,
  summary,
  sealedFileName,
  submittedFileName,
  sealedHash,
  submittedHash,
  ledgerSeq,
  firstDiffOffset,
  headingLevel = 2,
  className = '',
}) => {
  const meta = VERDICT_META[verdict];
  const Icon = meta.icon;
  const Heading = `h${headingLevel}` as 'h2' | 'h3';
  const hashesMatch = sealedHash === submittedHash;

  return (
    <section aria-labelledby="verdict-title" className={`rounded-lg border border-border border-l-2 ${meta.border} ${meta.bg} p-4 flex flex-col gap-4 ${className}`}>
      <div className="flex items-start gap-3">
        <span className={`mt-0.5 shrink-0 ${meta.solid}`}>
          <Icon className="w-7 h-7" strokeWidth={2.25} aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <p className={`text-label-caps ${meta.text}`}>Verdict: {meta.label}</p>
          <Heading id="verdict-title" className={`text-headline-md ${meta.text}`}>
            {meta.title}
          </Heading>
          <p className="text-body-lg text-text mt-1 max-w-4xl">{summary}</p>
          <dl className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-body-md">
            <div className="flex gap-1.5">
              <dt className="text-text-secondary">Ledger entry</dt>
              <dd className="font-mono text-text">#{ledgerSeq}</dd>
            </div>
            <div className="flex gap-1.5">
              <dt className="text-text-secondary">Hashes</dt>
              <dd className={`font-semibold ${hashesMatch ? 'text-identical-text' : 'text-altered-text'}`}>{hashesMatch ? 'Match' : 'Differ'}</dd>
            </div>
            {firstDiffOffset !== null && (
              <div className="flex gap-1.5">
                <dt className="text-text-secondary">First differing byte</dt>
                <dd className="font-mono text-text">
                  {formatOffsetHex(firstDiffOffset)} <span className="text-text-secondary">(byte {firstDiffOffset.toLocaleString('en-IN')})</span>
                </dd>
              </div>
            )}
          </dl>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        {[
          { title: 'Sealed original', name: sealedFileName, hash: sealedHash, label: 'Sealed SHA-256' },
          { title: 'Submitted copy', name: submittedFileName, hash: submittedHash, label: 'Submitted SHA-256' },
        ].map((side) => (
          <div key={side.title} className="bg-surface border border-border rounded-lg p-3 min-w-0">
            <p className="text-label-caps text-text-secondary">{side.title}</p>
            <p className="text-body-md font-semibold text-navy break-all mt-0.5">{side.name}</p>
            <p className="text-body-sm text-text-secondary mt-2 mb-1">SHA-256</p>
            <HashDisplay hash={side.hash} label={side.label} className="w-full" />
          </div>
        ))}
      </div>

      <p className="flex items-start gap-2 bg-surface border border-border rounded-md px-3 py-2 text-body-md text-text">
        <Info className="w-4 h-4 text-teal shrink-0 mt-0.5" aria-hidden="true" />
        <span>
          <strong className="font-semibold">Statutory notice:</strong> {STATUTORY_NOTICE}
        </span>
      </p>
    </section>
  );
};
