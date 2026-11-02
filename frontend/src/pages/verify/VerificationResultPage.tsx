import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Award, Flag, Printer, RotateCcw, FileSearch, ShieldAlert } from 'lucide-react';
import { getVerification, flagForInquiry, issueCertificate, type VerificationDetail } from '../../api/verifications';
import { DOCUMENT_TYPE_LABELS } from '../../api/documents';
import { ROLE_LABELS } from '../../api/audit';
import { useSession } from '../../api/session';
import { errorMessage, isForbidden, isNotFound, useApi } from '../../api/useApi';
import { hasPermission } from '../../store/sessionStore';
import { formatBytes, formatDateTimeIST, nowIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { VerdictBanner, STATUTORY_NOTICE } from '../../components/domain/VerdictBanner';
import { VERDICT_META } from '../../components/domain/verdictMeta';
import { CompareViewer, MetadataComparison } from '../../components/domain/CompareViewer';
import { FieldMatrix } from '../../components/domain/FieldMatrix';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { Button } from '../../components/ui/Button';
import { Modal } from '../../components/ui/Modal';
import { Field } from '../../components/ui/Field';
import { Textarea } from '../../components/ui/Textarea';
import { Skeleton } from '../../components/ui/Skeleton';
import { ErrorState } from '../../components/ui/ErrorState';
import { EmptyState } from '../../components/ui/EmptyState';
import { toast } from '../../components/ui/Toast';

const linkButton =
  'inline-flex items-center justify-center gap-2 h-[38px] px-3.5 rounded-md border border-border bg-surface text-text text-body-sm font-medium hover:bg-canvas';

const flagSchema = z.object({
  note: z.string().trim().min(10, 'Describe the reason for the inquiry (at least 10 characters).').max(1000, 'Keep the note under 1,000 characters.'),
});
type FlagForm = z.infer<typeof flagSchema>;

export const VerificationResultPage: React.FC = () => {
  const { verificationId = '' } = useParams();
  const { user } = useSession();
  const canVerify = hasPermission(user.role, 'verify');
  const { data, error, loading, reload } = useApi(() => getVerification(verificationId), [verificationId]);
  const [announcement, setAnnouncement] = useState('');

  // Announce the verdict once the result is on screen.
  const verdict = data?.verification.verdict;
  useEffect(() => {
    if (!verdict || !data) return;
    setAnnouncement('');
    const t = setTimeout(() => setAnnouncement(`Verdict: ${VERDICT_META[verdict].label}. ${data.verification.summary}`), 150);
    return () => clearTimeout(t);
    // Only re-announce when a different verification loads.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data?.verification.id, verdict]);

  const breadcrumbs = [
    canVerify ? { label: 'Verify document', to: '/verify' } : { label: 'Dashboard', to: '/dashboard' },
    { label: verificationId },
  ];

  const liveRegion = (
    <p role="status" aria-live="polite" className="sr-only">
      {announcement}
    </p>
  );

  if (loading) {
    return (
      <div aria-busy="true">
        <PageHeader title="Verification result" documentTitle={`Verification ${verificationId}`} breadcrumbs={breadcrumbs} />
        <p className="sr-only" role="status">
          Loading verification {verificationId}…
        </p>
        <div className="space-y-4">
          <Skeleton height={220} />
          <Skeleton height={320} />
          <Skeleton height={260} />
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div>
        <PageHeader title="Verification result" documentTitle={`Verification ${verificationId}`} breadcrumbs={breadcrumbs} />
        {isNotFound(error) ? (
          <EmptyState
            icon={<FileSearch className="w-6 h-6" aria-hidden="true" />}
            title={`Verification ${verificationId} was not found`}
            description="Check the ID, or start a new verification."
            action={
              canVerify ? (
                <Link to="/verify" className={linkButton}>
                  Start a verification
                </Link>
              ) : undefined
            }
          />
        ) : isForbidden(error) ? (
          <ErrorState title="You cannot open this verification" message={errorMessage(error)} />
        ) : (
          <ErrorState title="Could not load the verification" message={errorMessage(error)} onRetry={reload} />
        )}
      </div>
    );
  }

  return (
    <>
      {liveRegion}
      <ResultView detail={data} canVerify={canVerify} breadcrumbs={breadcrumbs} />
    </>
  );
};

interface ResultViewProps {
  detail: VerificationDetail;
  canVerify: boolean;
  breadcrumbs: Array<{ label: string; to?: string }>;
}

const ResultView: React.FC<ResultViewProps> = ({ detail, canVerify, breadcrumbs }) => {
  const { verification: v, document: doc, case: caseRecord, ledgerEntry, followUps } = detail;
  const { user } = useSession();
  const canOpenCase = hasPermission(user.role, 'cases');
  const meta = VERDICT_META[v.verdict];
  const [flagOpen, setFlagOpen] = useState(false);
  const [issuing, setIssuing] = useState(false);
  const flagEntry = followUps.find((e) => e.action === 'INQUIRY_FLAGGED');
  const certificateEntry = followUps.find((e) => e.action === 'CERTIFICATE_ISSUED');
  const isText = doc.textContent !== null && v.submittedTextContent !== null;

  const onIssue = async () => {
    setIssuing(true);
    try {
      await issueCertificate(v.id);
      toast.success(`Certificate recorded in the audit ledger for ${v.id}.`, 'Certificate issued');
    } catch (err) {
      toast.error(errorMessage(err), 'Could not issue certificate');
    } finally {
      setIssuing(false);
    }
  };

  const actions = (
    <>
      <Button variant="secondary" leftIcon={<Printer className="w-4 h-4" aria-hidden="true" />} onClick={() => window.print()}>
        Download report
      </Button>
      {canVerify && (
        <Link to={`/verify?doc=${encodeURIComponent(v.sealedDocumentId)}`} className={linkButton}>
          <RotateCcw className="w-4 h-4" aria-hidden="true" />
          Verify another
        </Link>
      )}
      {canVerify &&
        (v.verdict === 'IDENTICAL' ? (
          <Button
            leftIcon={<Award className="w-4 h-4" aria-hidden="true" />}
            onClick={onIssue}
            isLoading={issuing}
            disabled={v.certificateIssued}
          >
            {v.certificateIssued ? 'Certificate issued' : 'Issue verification certificate'}
          </Button>
        ) : (
          <Button
            variant="destructive"
            leftIcon={<Flag className="w-4 h-4" aria-hidden="true" />}
            onClick={() => setFlagOpen(true)}
            disabled={v.flaggedForInquiry}
          >
            {v.flaggedForInquiry ? 'Flagged for inquiry' : 'Flag for formal inquiry'}
          </Button>
        ))}
    </>
  );

  return (
    <div className="space-y-6">
      {/* Print-only report header */}
      <div className="print-only border-b border-border pb-3 mb-4">
        <p className="text-headline-md text-navy">Pramaan DMS · Verification report</p>
        <dl className="mt-2 grid grid-cols-2 gap-x-6 gap-y-1 text-body-md">
          <dt className="text-text-secondary">Verification</dt>
          <dd className="font-mono">{v.id}</dd>
          <dt className="text-text-secondary">Verdict</dt>
          <dd className="font-semibold">{meta.label}</dd>
          <dt className="text-text-secondary">Case / FIR</dt>
          <dd className="font-mono">
            {v.caseId} · FIR {v.firNumber}
          </dd>
          <dt className="text-text-secondary">Sealed document</dt>
          <dd className="font-mono">
            {doc.id} ({doc.fileName})
          </dd>
          <dt className="text-text-secondary">Verified</dt>
          <dd>
            <span className="font-mono">{formatDateTimeIST(v.verifiedAt, true)}</span> by {v.verifiedBy}
          </dd>
          <dt className="text-text-secondary">Printed</dt>
          <dd className="font-mono">{formatDateTimeIST(nowIST(), true)}</dd>
        </dl>
        <p className="mt-2 text-body-md">
          <strong>Statutory notice:</strong> {STATUTORY_NOTICE}
        </p>
      </div>

      <PageHeader
        title={
          <>
            Verification result <span className="font-mono text-headline-md align-middle">{v.id}</span>
          </>
        }
        documentTitle={`Verification ${v.id}`}
        breadcrumbs={breadcrumbs}
        description={
          <>
            Checked against sealed document <span className="font-mono text-text">{v.sealedDocumentId}</span> by {v.verifiedBy} ({ROLE_LABELS[v.verifiedByRole]}) on{' '}
            <time dateTime={v.verifiedAt} className="font-mono">
              {formatDateTimeIST(v.verifiedAt, true)}
            </time>{' '}
            ·{' '}
            {canOpenCase && caseRecord ? (
              <Link to={`/cases/${caseRecord.id}`} className="font-mono text-navy underline underline-offset-2 hover:text-teal">
                {v.caseId}
              </Link>
            ) : (
              <span className="font-mono">{v.caseId}</span>
            )}{' '}
            · <span className="font-mono">FIR {v.firNumber}</span>
          </>
        }
        actions={actions}
      />

      {flagEntry || v.flaggedForInquiry ? (
        <div className="flex items-start gap-3 rounded-lg border border-altered/40 bg-altered-bg p-4 print-break-avoid">
          <ShieldAlert className="w-5 h-5 text-altered shrink-0 mt-0.5" aria-hidden="true" />
          <div className="min-w-0">
            <p className="text-headline-sm text-altered-text">Flagged for formal inquiry</p>
            {flagEntry && (
              <p className="text-body-md text-text-secondary">
                By {flagEntry.actor} on{' '}
                <time dateTime={flagEntry.timestamp} className="font-mono">
                  {formatDateTimeIST(flagEntry.timestamp, true)}
                </time>{' '}
                · Ledger entry <span className="font-mono">#{flagEntry.seq}</span>
              </p>
            )}
            {v.inquiryNote && <p className="mt-1 text-body-md text-text whitespace-pre-wrap break-words">{v.inquiryNote}</p>}
          </div>
        </div>
      ) : null}

      <VerdictBanner
        verdict={v.verdict}
        summary={v.summary}
        sealedFileName={v.sealedFileName}
        submittedFileName={v.submittedFileName}
        sealedHash={v.sealedSha256}
        submittedHash={v.submittedSha256}
        ledgerSeq={v.ledgerSeq}
        firstDiffOffset={v.firstDiffOffset}
      />

      {v.certificateIssued && (
        <section aria-labelledby="certificate-title" className="bg-surface border-2 border-identical rounded-lg p-5 print-break-avoid">
          <div className="flex items-center gap-2">
            <Award className="w-5 h-5 text-identical" aria-hidden="true" />
            <h2 id="certificate-title" className="text-headline-md text-navy">
              Verification certificate
            </h2>
          </div>
          <p className="mt-3 text-body-lg text-text">
            The submitted copy <span className="font-mono break-all">{v.submittedFileName}</span> ({formatBytes(v.submittedFileSize)}) is
            byte-for-byte identical to sealed document <span className="font-mono">{doc.id}</span>, a{' '}
            {DOCUMENT_TYPE_LABELS[doc.documentType].toLowerCase()} in case <span className="font-mono">{v.caseId}</span> (FIR{' '}
            <span className="font-mono">{v.firNumber}</span>), sealed by {doc.sealedBy} on{' '}
            <span className="font-mono">{formatDateTimeIST(doc.sealedAt)}</span>.
          </p>
          <dl className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-2 text-body-md">
            <div>
              <dt className="text-text-secondary">SHA-256 (both files)</dt>
              <dd className="mt-0.5">
                <HashDisplay hash={v.sealedSha256} label="Certified SHA-256" />
              </dd>
            </div>
            <div>
              <dt className="text-text-secondary">Verified</dt>
              <dd className="mt-0.5">
                <span className="font-mono">{formatDateTimeIST(v.verifiedAt, true)}</span> by {v.verifiedBy}, {v.verifierStation}
              </dd>
              <dt className="text-text-secondary mt-2">Ledger entries</dt>
              <dd className="mt-0.5 font-mono">
                Verification #{v.ledgerSeq}
                {certificateEntry && <> · Certificate #{certificateEntry.seq}</>}
              </dd>
            </div>
          </dl>
          <p className="mt-3 text-body-md text-text-secondary">{STATUTORY_NOTICE} Use “Download report” to print this certificate with the full result.</p>
        </section>
      )}

      <section aria-labelledby="compare-title" className="space-y-3">
        <div>
          <h2 id="compare-title" className="text-headline-md text-navy">
            Document comparison
          </h2>
          <p className="text-body-md text-text-secondary">
            {isText
              ? 'Line-by-line comparison of the sealed original and the submitted copy.'
              : 'At least one file is not plain text, so the file metadata is compared instead of the content.'}
          </p>
        </div>
        {isText ? (
          <CompareViewer
            originalText={doc.textContent ?? ''}
            submittedText={v.submittedTextContent ?? ''}
            originalName={v.sealedFileName}
            submittedName={v.submittedFileName}
          />
        ) : (
          <MetadataComparison
            original={{ name: doc.fileName, size: doc.fileSize, type: doc.mimeType, sha256: doc.sha256 }}
            submitted={{ name: v.submittedFileName, size: v.submittedFileSize, type: v.submittedMimeType, sha256: v.submittedSha256 }}
            firstDiffOffset={v.firstDiffOffset}
          />
        )}
      </section>

      <section aria-labelledby="matrix-title" className="space-y-3">
        <div>
          <h2 id="matrix-title" className="text-headline-md text-navy">
            Field-level verification matrix
          </h2>
          <p className="text-body-md text-text-secondary">
            Fields captured when the document was sealed, compared after normalization (trimmed, whitespace collapsed, keys case-folded).
            Critical fields are listed first when they change.
          </p>
        </div>

        {v.verdict === 'INCONCLUSIVE' ? (
          <div className="rounded-lg border border-inconclusive/40 bg-inconclusive-bg p-4 text-body-md text-text">
            <p className="font-semibold text-inconclusive-text">No structured fields could be extracted from the submitted copy.</p>
            <p className="mt-1">
              Only plain-text files with <span className="font-mono">Key: Value</span> lines can be compared field by field. The SHA-256 digests differ, so the
              copy is not byte-identical; compare it with the sealed original manually or obtain a text copy.
            </p>
          </div>
        ) : (
          <FieldMatrix fields={v.fields} />
        )}

        {v.verdict === 'EQUIVALENT' && v.normalizedDifferences.length > 0 && (
          <div className="rounded-lg border border-equivalent/40 bg-equivalent-bg p-4">
            <h3 className="text-headline-sm text-equivalent-text">Differences removed by normalization</h3>
            <ul className="mt-2 list-disc pl-5 space-y-1 text-body-md text-text">
              {v.normalizedDifferences.map((d) => (
                <li key={d}>{d}</li>
              ))}
            </ul>
          </div>
        )}
      </section>

      {ledgerEntry && (
        <section aria-labelledby="ledger-title" className="bg-surface border border-border rounded-lg p-4 print-break-avoid">
          <h2 id="ledger-title" className="text-headline-md text-navy">
            Ledger record
          </h2>
          <dl className="mt-3 grid grid-cols-1 lg:grid-cols-2 gap-x-6 gap-y-3 text-body-md">
            <div>
              <dt className="text-text-secondary">Ledger entry</dt>
              <dd className="font-mono">#{ledgerEntry.seq}</dd>
            </div>
            <div>
              <dt className="text-text-secondary">Recorded</dt>
              <dd>
                <time dateTime={ledgerEntry.timestamp} className="font-mono">
                  {ledgerEntry.timestamp}
                </time>{' '}
                · {ledgerEntry.device}
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="text-text-secondary mb-1">Entry hash</dt>
              <dd>
                <HashDisplay hash={ledgerEntry.entryHash} compact keep={12} label="Entry hash" />
              </dd>
            </div>
            <div className="min-w-0">
              <dt className="text-text-secondary mb-1">Previous entry hash</dt>
              <dd>
                <HashDisplay hash={ledgerEntry.prevHash} compact keep={12} label="Previous entry hash" />
              </dd>
            </div>
          </dl>
          {followUps.length > 0 && (
            <>
              <h3 className="mt-4 text-headline-sm text-navy">Follow-up entries</h3>
              <ul className="mt-2 divide-y divide-border border-t border-border">
                {followUps.map((e) => (
                  <li key={e.seq} className="py-2 flex flex-col sm:flex-row sm:gap-3 text-body-md">
                    <span className="font-mono text-text-secondary shrink-0">#{e.seq}</span>
                    <time dateTime={e.timestamp} className="font-mono text-text-secondary shrink-0">
                      {formatDateTimeIST(e.timestamp, true)}
                    </time>
                    <span className="min-w-0 break-words">
                      {e.actor}: {e.details}
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>
      )}

      {canVerify && <FlagModal open={flagOpen} onClose={() => setFlagOpen(false)} verificationId={v.id} />}
    </div>
  );
};

const FlagModal: React.FC<{ open: boolean; onClose: () => void; verificationId: string }> = ({ open, onClose, verificationId }) => {
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
    setError,
  } = useForm<FlagForm>({ resolver: zodResolver(flagSchema), defaultValues: { note: '' } });

  const close = () => {
    reset();
    onClose();
  };

  const submit = handleSubmit(async ({ note }) => {
    try {
      await flagForInquiry(verificationId, note);
      toast.success(`${verificationId} was flagged and the decision recorded in the audit ledger.`, 'Flagged for inquiry');
      close();
    } catch (err) {
      setError('note', { message: errorMessage(err) });
    }
  });

  return (
    <Modal
      isOpen={open}
      onClose={close}
      title="Flag for formal inquiry"
      subtitle={`The note is recorded permanently in the audit ledger with ${verificationId}.`}
      footer={
        <>
          <Button variant="secondary" onClick={close}>
            Cancel
          </Button>
          <Button variant="destructive" type="submit" form="flag-form" isLoading={isSubmitting}>
            Flag for inquiry
          </Button>
        </>
      }
    >
      <form id="flag-form" onSubmit={submit} noValidate>
        <Field label="Reason for inquiry" required error={errors.note?.message} helpText="At least 10 characters. Say what was found and who should review it.">
          <Textarea rows={5} {...register('note')} />
        </Field>
      </form>
    </Modal>
  );
};
