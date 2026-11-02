import React from 'react';
import { Link } from 'react-router-dom';
import { Link2, ShieldCheck, ShieldX, ShieldQuestion } from 'lucide-react';
import type { IntegrityCheckResult } from '../../types';
import { formatDateTimeIST, formatRelative } from '../../lib/format';
import { Button } from '../ui/Button';
import { HashDisplay } from './HashDisplay';

export interface LedgerIntegrityWidgetProps {
  entryCount: number;
  headHash: string;
  headSeq: number;
  lastCheck: IntegrityCheckResult | null;
  /** Shown only for roles that may run the check. */
  onRunCheck?: () => void;
  checking?: boolean;
  /** Link to the audit log, for roles that can open it. */
  auditLink?: string;
  headingLevel?: 2 | 3;
  className?: string;
}

export const LedgerIntegrityWidget: React.FC<LedgerIntegrityWidgetProps> = ({
  entryCount,
  headHash,
  headSeq,
  lastCheck,
  onRunCheck,
  checking = false,
  auditLink,
  headingLevel = 2,
  className = '',
}) => {
  const Heading = `h${headingLevel}` as 'h2' | 'h3';
  const status = !lastCheck
    ? { icon: ShieldQuestion, text: 'Not checked yet', cls: 'text-inconclusive-text', iconCls: 'text-inconclusive' }
    : lastCheck.ok
      ? { icon: ShieldCheck, text: `Passed: ${lastCheck.entriesChecked} entries verified`, cls: 'text-identical-text', iconCls: 'text-identical' }
      : { icon: ShieldX, text: `Failed at entry #${lastCheck.brokenAtSeq}`, cls: 'text-altered-text', iconCls: 'text-altered' };
  const StatusIcon = status.icon;

  return (
    <section aria-labelledby="ledger-widget-title" className={`bg-surface border border-border rounded-lg p-4 ${className}`}>
      <div className="flex items-center gap-2">
        <Link2 className="w-4 h-4 text-teal" aria-hidden="true" />
        <Heading id="ledger-widget-title" className="text-headline-sm text-navy">
          Ledger integrity
        </Heading>
      </div>

      <dl className="mt-3 space-y-3 text-body-md">
        <div className="flex justify-between gap-2">
          <dt className="text-text-secondary">Entries</dt>
          <dd className="font-mono text-text">{entryCount.toLocaleString('en-IN')}</dd>
        </div>
        <div>
          <dt className="text-text-secondary mb-1">
            Head hash <span className="font-mono">(entry #{headSeq})</span>
          </dt>
          <dd>
            <HashDisplay hash={headHash} compact keep={10} label="Ledger head hash" />
          </dd>
        </div>
        <div>
          <dt className="text-text-secondary">Last integrity check</dt>
          <dd className="mt-0.5">
            <span className={`flex items-center gap-1.5 font-semibold ${status.cls}`}>
              <StatusIcon className={`w-4 h-4 ${status.iconCls}`} aria-hidden="true" />
              {status.text}
            </span>
            {lastCheck && (
              <span className="block text-body-sm text-text-secondary mt-0.5">
                <time dateTime={lastCheck.checkedAt} title={formatDateTimeIST(lastCheck.checkedAt, true)} className="font-mono">
                  {formatRelative(lastCheck.checkedAt)}
                </time>
                {!lastCheck.ok && lastCheck.reason && <> · {lastCheck.reason}</>}
              </span>
            )}
          </dd>
        </div>
      </dl>

      {(onRunCheck || auditLink) && (
        <div className="mt-4 flex flex-wrap gap-2">
          {onRunCheck && (
            <Button size="sm" variant="secondary" onClick={onRunCheck} isLoading={checking}>
              Run chain integrity check
            </Button>
          )}
          {auditLink && (
            <Link to={auditLink} className="inline-flex items-center h-8 px-2.5 text-body-sm font-medium text-navy underline underline-offset-2 hover:text-teal">
              Open audit log
            </Link>
          )}
        </div>
      )}
    </section>
  );
};
