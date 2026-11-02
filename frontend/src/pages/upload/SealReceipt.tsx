import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import QRCode from 'qrcode';
import { CheckCircle2, Fingerprint, FolderOpen, Printer } from 'lucide-react';
import type { SealedDocument } from '../../types';
import { DOCUMENT_TYPE_LABELS } from '../../api/documents';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { Button } from '../../components/ui/Button';
import { formatBytes, formatDateTimeIST } from '../../lib/format';

const linkButton =
  'inline-flex items-center justify-center gap-2 h-[38px] px-3.5 rounded-md text-body-sm font-medium border border-border bg-surface text-text hover:bg-canvas';

export const SealReceipt: React.FC<{ document: SealedDocument; caseTitle?: string }> = ({ document: doc, caseTitle }) => {
  const [qr, setQr] = useState<string | null>(null);
  const verifyUrl = `${window.location.origin}/verify?doc=${encodeURIComponent(doc.id)}`;

  useEffect(() => {
    let cancelled = false;
    QRCode.toDataURL(verifyUrl, { margin: 1, width: 176, errorCorrectionLevel: 'M', color: { dark: '#0B2545', light: '#FFFFFF' } })
      .then((data) => !cancelled && setQr(data))
      .catch(() => !cancelled && setQr(null));
    return () => {
      cancelled = true;
    };
  }, [verifyUrl]);

  return (
    <div className="space-y-4">
      <section aria-labelledby="receipt-title" className="seal-receipt border border-border border-l-2 border-l-identical rounded-lg bg-surface p-4 sm:p-6 print-break-avoid">
        <p className="print-only text-body-sm text-text-secondary mb-2">Pramaan DMS · Seal receipt</p>
        <div className="flex items-start gap-3">
          <CheckCircle2 className="w-7 h-7 text-identical shrink-0" aria-hidden="true" />
          <div className="min-w-0">
            <h3 id="receipt-title" className="text-headline-md text-identical-text">
              Document sealed
            </h3>
            <p className="text-body-lg text-text mt-0.5">
              <span className="font-mono">{doc.id}</span> is recorded in the audit ledger as entry{' '}
              <span className="font-mono">#{doc.ledgerSeq}</span>.
            </p>
          </div>
        </div>

        <div className="mt-5 flex flex-col-reverse md:flex-row gap-6">
          <dl className="flex-1 min-w-0 grid grid-cols-1 sm:grid-cols-[10rem_1fr] gap-x-4 gap-y-2 text-body-md">
            <dt className="text-text-secondary">Document ID</dt>
            <dd className="font-mono">{doc.id}</dd>
            <dt className="text-text-secondary">Ledger entry</dt>
            <dd className="font-mono">#{doc.ledgerSeq}</dd>
            <dt className="text-text-secondary">Sealed at</dt>
            <dd>
              <time dateTime={doc.sealedAt} className="font-mono">
                {formatDateTimeIST(doc.sealedAt, true)}
              </time>
            </dd>
            <dt className="text-text-secondary">Case</dt>
            <dd>
              <span className="font-mono">{doc.caseId}</span> · <span className="font-mono">FIR {doc.firNumber}</span>
              {caseTitle && <span className="block text-text-secondary">{caseTitle}</span>}
            </dd>
            <dt className="text-text-secondary">Document</dt>
            <dd>
              {DOCUMENT_TYPE_LABELS[doc.documentType]} · <span className="font-mono break-all">{doc.fileName}</span> ·{' '}
              <span className="font-mono">{formatBytes(doc.fileSize)}</span>
            </dd>
            <dt className="text-text-secondary">Sealed by</dt>
            <dd>
              {doc.sealedBy} · <span className="font-mono">{doc.sealedByBadge}</span> · {doc.station}
            </dd>
            <dt className="text-text-secondary">SHA-256</dt>
            <dd className="min-w-0">
              <HashDisplay hash={doc.sha256} label="Sealed SHA-256" className="w-full" />
            </dd>
          </dl>

          <figure className="shrink-0 flex flex-col items-center gap-2 self-center md:self-start">
            {qr ? (
              <img
                src={qr}
                width={176}
                height={176}
                alt={`QR code linking to the verification page for ${doc.id}`}
                className="border border-border rounded-md"
              />
            ) : (
              <div className="w-44 h-44 border border-border rounded-md bg-canvas" aria-hidden="true" />
            )}
            <figcaption className="text-body-sm text-text-secondary text-center max-w-44">
              Scan to verify a copy against this seal
            </figcaption>
          </figure>
        </div>

        <p className="mt-5 text-body-sm text-text-secondary">
          Verification link: <span className="font-mono break-all">{verifyUrl}</span>
        </p>
      </section>

      <div className="flex flex-wrap gap-2 no-print">
        <Button variant="primary" leftIcon={<Printer className="w-4 h-4" aria-hidden="true" />} onClick={() => window.print()}>
          Download receipt
        </Button>
        <Link to={`/verify?doc=${encodeURIComponent(doc.id)}`} className={linkButton}>
          <Fingerprint className="w-4 h-4" aria-hidden="true" />
          Verify a copy
        </Link>
        <Link to={`/cases/${encodeURIComponent(doc.caseId)}`} className={linkButton}>
          <FolderOpen className="w-4 h-4" aria-hidden="true" />
          Back to case
        </Link>
      </div>
    </div>
  );
};
