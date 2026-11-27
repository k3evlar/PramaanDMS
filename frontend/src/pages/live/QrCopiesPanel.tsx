import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, QrCode } from 'lucide-react';
import {
  declineQrRequest,
  ISSUE_ROLES,
  issueQrCopy,
  issueQrRequest,
  listQrCopies,
  listQrRequests,
  PUBLIC_OUTCOME_TEXT,
  qrCopyDownloadUrl,
  READ_ROLES,
  REQUEST_ROLES,
  requestQrCopy,
  type BackendRole,
} from '../../api/live';
import { errorMessage, useApi } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { Button } from '../../components/ui/Button';
import { toast } from '../../components/ui/Toast';

/**
 * QR-sealed copies of a document (Phase 23). A Supervisor of the case issues a copy; an IO can ask for one. Case
 * members with a read role download it and see what the public page said about each copy. The public never sees
 * more than one fixed message; the full change list is on the verification screen linked from each check.
 */
export const QrCopiesPanel: React.FC<{ documentId: string; versionNo: number; role: BackendRole }> = ({ documentId, versionNo, role }) => {
  const canRead = READ_ROLES.includes(role);
  const canIssue = ISSUE_ROLES.includes(role);
  const canAsk = REQUEST_ROLES.includes(role);
  const copies = useApi(() => (canRead ? listQrCopies(documentId) : Promise.resolve([])), [documentId, canRead]);
  const requests = useApi(() => (canIssue || canAsk ? listQrRequests(documentId) : Promise.resolve([])), [documentId, canIssue, canAsk]);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  if (!canRead) return null;
  const short = reason.trim().length < 5;

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    try {
      await fn();
      toast.success(ok);
      setReason('');
      copies.reload();
      requests.reload();
    } catch (err) {
      toast.error(errorMessage(err), 'Not done');
    } finally {
      setBusy(false);
    }
  };

  const open = (requests.data ?? []).filter((r) => r.status === 'open');
  return (
    <section aria-labelledby="qr-title" className="bg-surface border border-border rounded-lg p-4 mb-6">
      <h2 id="qr-title" className="text-headline-md text-navy mb-1 flex items-center gap-2">
        <QrCode className="w-5 h-5" aria-hidden="true" /> QR-sealed copies
      </h2>
      <p className="text-body-sm text-text-secondary mb-3">
        A paper or PDF copy with a QR code. Anyone can check it with a phone at <span className="font-mono">/check</span>, without signing in. Only a Supervisor of the case issues a copy.
      </p>

      {(canIssue || canAsk) && (
        <div className="mb-4">
          <label htmlFor="qr-reason" className="block text-body-sm text-text-secondary mb-1">Why this copy is needed (at least 5 characters)</label>
          <input id="qr-reason" className="h-9 w-full max-w-xl rounded-md border border-border bg-surface px-2 text-body-md" value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
          <div className="mt-2">
            {canIssue && (
              <Button size="sm" disabled={busy || short} onClick={() => run(() => issueQrCopy(documentId, versionNo, reason.trim()), 'QR-sealed copy issued')}>
                Issue a QR-sealed copy of version {versionNo}
              </Button>
            )}
            {canAsk && (
              <Button size="sm" variant="secondary" disabled={busy || short} onClick={() => run(() => requestQrCopy(documentId, versionNo, reason.trim()), 'Requested. A Supervisor of the case will issue or decline it.')}>
                Ask a Supervisor for a copy of version {versionNo}
              </Button>
            )}
          </div>
        </div>
      )}

      {(requests.data ?? []).length > 0 && (
        <div className="mb-4">
          <h3 className="text-body-md font-medium text-text mb-1">Requests</h3>
          <ul className="divide-y divide-border">
            {(requests.data ?? []).map((r) => (
              <li key={r.id} className="py-2 flex flex-wrap items-center gap-x-3 gap-y-1">
                <time dateTime={r.requested_at} className="font-mono text-code-md">{formatDateTimeIST(r.requested_at)}</time>
                <span className="text-body-md">v{r.version_no} asked by {r.requested_by}: {r.reason}</span>
                <span className="text-body-sm text-text-secondary">
                  {r.status === 'open' ? 'Waiting' : r.status === 'issued' ? `Issued (${r.copy_id})` : `Declined${r.note ? `: ${r.note}` : ''}`}
                </span>
                {canIssue && r.status === 'open' && (
                  <span className="flex gap-2">
                    <Button size="sm" disabled={busy} onClick={() => run(() => issueQrRequest(r.id), 'QR-sealed copy issued')}>Issue</Button>
                    <Button size="sm" variant="secondary" disabled={busy} onClick={() => run(() => declineQrRequest(r.id, 'Declined by the Supervisor'), 'Request declined')}>Decline</Button>
                  </span>
                )}
              </li>
            ))}
          </ul>
          {canIssue && open.length === 0 && <p className="text-body-sm text-text-secondary mt-1">No request is waiting.</p>}
        </div>
      )}

      {copies.error ? (
        <p className="text-body-md text-text-secondary">The copies could not be loaded: {errorMessage(copies.error)}</p>
      ) : (copies.data ?? []).length === 0 ? (
        <p className="text-body-md text-text-secondary">{copies.loading ? 'Loading.' : 'No QR-sealed copy has been issued yet.'}</p>
      ) : (
        <ul className="divide-y divide-border">
          {(copies.data ?? []).map((c) => (
            <li key={c.copy_id} className="py-2">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="font-mono text-code-md">{c.copy_id}</span>
                <span className="text-body-md">v{c.version_no}, issued by {c.issued_by}</span>
                <time dateTime={c.issued_at} className="font-mono text-code-md">{formatDateTimeIST(c.issued_at)}</time>
                <a href={qrCopyDownloadUrl(c.copy_id)} className="inline-flex items-center gap-1 h-9 px-3 rounded-md border border-border text-body-sm text-navy hover:bg-canvas">
                  <Download className="w-4 h-4" aria-hidden="true" /> Download PDF
                </a>
              </div>
              {c.public_checks.length > 0 && (
                <ul className="mt-1 ml-4 space-y-1" aria-label={`Public checks of ${c.copy_id}`}>
                  {c.public_checks.map((p, i) => (
                    <li key={`${p.checked_at}-${i}`} className="text-body-sm text-text-secondary flex flex-wrap gap-x-3">
                      <time dateTime={p.checked_at} className="font-mono text-code-md">{formatDateTimeIST(p.checked_at)}</time>
                      <span>Public page said: {PUBLIC_OUTCOME_TEXT[p.outcome] ?? p.outcome}</span>
                      {p.verification_id && <Link to={`/verify/${p.verification_id}`} className="text-navy underline">Full change list</Link>}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};
