import React from 'react';
import type { UserSession } from '../../types';
import type { CaseOption } from '../../api/cases';
import { DOCUMENT_TYPE_LABELS } from '../../api/documents';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { Checkbox } from '../../components/ui/Checkbox';
import { formatBytes } from '../../lib/format';
import type { SelectedFile, WizardValues } from './wizardSchema';

interface ReviewSealStepProps {
  selected: SelectedFile;
  values: WizardValues;
  caseOption: CaseOption | undefined;
  user: UserSession;
  certified: boolean;
  onCertifiedChange: (value: boolean) => void;
  error: string | null;
}

export const ReviewSealStep: React.FC<ReviewSealStepProps> = ({ selected, values, caseOption, user, certified, onCertifiedChange, error }) => (
  <div className="space-y-5">
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      <section aria-labelledby="summary-doc" className="border border-border rounded-lg bg-surface p-4">
        <h3 id="summary-doc" className="text-headline-sm text-navy mb-3">
          Document
        </h3>
        <dl className="grid grid-cols-[9rem_1fr] gap-x-3 gap-y-2 text-body-md">
          <dt className="text-text-secondary">File</dt>
          <dd className="font-mono break-all">{selected.name}</dd>
          <dt className="text-text-secondary">Size</dt>
          <dd className="font-mono">{formatBytes(selected.size)}</dd>
          <dt className="text-text-secondary">Type</dt>
          <dd>{DOCUMENT_TYPE_LABELS[values.documentType]}</dd>
          <dt className="text-text-secondary">Language</dt>
          <dd>{values.language}</dd>
          <dt className="text-text-secondary">Case</dt>
          <dd>
            <span className="font-mono">{values.caseId}</span>
            {caseOption && (
              <>
                {' '}
                · <span className="font-mono">FIR {caseOption.firNumber}</span>
                <span className="block text-text-secondary">{caseOption.title}</span>
              </>
            )}
          </dd>
          <dt className="text-text-secondary">Sealing officer</dt>
          <dd>
            {user.name} · {user.roleTitle} · <span className="font-mono">{user.badgeId}</span>
            <span className="block text-text-secondary">{user.station}</span>
          </dd>
        </dl>
        <p className="text-body-sm text-text-secondary mt-4 mb-1">SHA-256</p>
        <HashDisplay hash={selected.sha256} label="SHA-256 to be sealed" className="w-full" />
      </section>

      <section aria-labelledby="summary-fields" className="border border-border rounded-lg bg-surface p-4">
        <h3 id="summary-fields" className="text-headline-sm text-navy mb-3">
          Fields to seal ({values.fields.length})
        </h3>
        {values.fields.length === 0 ? (
          <p className="text-body-md text-text-secondary">No structured fields. The document is sealed by its hash only.</p>
        ) : (
          <dl className="grid grid-cols-1 sm:grid-cols-[11rem_1fr] gap-x-3 gap-y-2 text-body-md">
            {values.fields.map((f) => (
              <React.Fragment key={f.key}>
                <dt className="text-text-secondary">{f.label}</dt>
                <dd className="break-words">
                  {f.value}
                  {f.confidence !== null && (
                    <span className="block text-body-sm text-text-secondary">
                      OCR <span className="font-mono">{f.confidence}%</span>
                      {f.confirmedByUser ? ' · confirmed by officer' : ''}
                    </span>
                  )}
                </dd>
              </React.Fragment>
            ))}
          </dl>
        )}
      </section>
    </div>

    <div className="border border-border rounded-lg bg-surface p-4">
      <Checkbox
        label="I certify this is the original record, received and uploaded by me, and that its contents have not been altered."
        description="Sealing records the SHA-256 and these fields in the audit ledger under your name. It cannot be undone."
        checked={certified}
        onChange={(e) => onCertifiedChange(e.target.checked)}
      />
    </div>

    {error && (
      <p role="alert" className="rounded-md border border-altered/40 bg-altered-bg px-3 py-2 text-body-md text-altered-text">
        {error}
      </p>
    )}
  </div>
);
