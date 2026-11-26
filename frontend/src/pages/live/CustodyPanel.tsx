import React, { useState } from 'react';
import { Archive, Gavel } from 'lucide-react';
import { askApproval, getCustody, placeLegalHold, UPLOAD_ROLES, type BackendRole, type LiveDocument } from '../../api/live';
import { errorMessage, useApi } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { toast } from '../../components/ui/Toast';

/** Hold and archive badges for a document (list and page). */
export const StatusBadges: React.FC<{ doc: Pick<LiveDocument, 'legal_hold_active' | 'legal_hold_since' | 'archived' | 'archived_at'> }> = ({ doc }) => (
  <>
    {doc.legal_hold_active && (
      <Badge variant="inconclusive" icon={<Gavel className="w-3 h-3" aria-hidden="true" />}>
        Legal hold{doc.legal_hold_since ? ` since ${formatDateTimeIST(doc.legal_hold_since)}` : ''}
      </Badge>
    )}
    {doc.archived && (
      <Badge variant="neutral" icon={<Archive className="w-3 h-3" aria-hidden="true" />}>
        Archived{doc.archived_at ? ` ${formatDateTimeIST(doc.archived_at)}` : ''}
      </Badge>
    )}
  </>
);

/** Custody timeline, the legal hold form and the release and archive requests of one document. */
export const CustodyPanel: React.FC<{ doc: LiveDocument; role: BackendRole; onChanged: () => void }> = ({ doc, role, onChanged }) => {
  const events = useApi(() => getCustody(doc.id), [doc.id]);
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const canAct = UPLOAD_ROLES.includes(role);
  const short = reason.trim().length < 10;

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    try {
      await fn();
      toast.success(ok);
      setReason('');
      onChanged();
      events.reload();
    } catch (err) {
      toast.error(errorMessage(err), 'Not done');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-labelledby="custody-title" className="bg-surface border border-border rounded-lg p-4 mb-6">
      <h2 id="custody-title" className="text-headline-md text-navy mb-2">Custody</h2>
      {canAct && (
        <div className="mb-4">
          <label htmlFor="custody-reason" className="block text-body-sm text-text-secondary mb-1">
            Reason (at least 10 characters)
          </label>
          <input
            id="custody-reason"
            className="h-9 w-full max-w-xl rounded-md border border-border bg-surface px-2 text-body-md"
            value={reason}
            maxLength={500}
            onChange={(e) => setReason(e.target.value)}
          />
          <div className="flex flex-wrap gap-2 mt-2">
            {!doc.legal_hold_active && (
              <Button size="sm" disabled={busy || short} onClick={() => run(() => placeLegalHold(doc.id, reason.trim()), 'Legal hold placed')}>
                Place legal hold
              </Button>
            )}
            {doc.legal_hold_active && doc.legal_hold_id && (
              <Button
                size="sm"
                variant="secondary"
                disabled={busy || short}
                onClick={() => run(() => askApproval('legal_hold.release', doc.legal_hold_id as string, doc.case_id, reason.trim()), 'Release requested. A Supervisor of the case must approve it.')}
              >
                Ask to release the hold
              </Button>
            )}
            {!doc.archived && !doc.legal_hold_active && (
              <Button
                size="sm"
                variant="secondary"
                disabled={busy || short}
                onClick={() => run(() => askApproval('document.archive', doc.id, doc.case_id, reason.trim()), 'Archive requested. A Supervisor of the case must approve it.')}
              >
                Ask to archive
              </Button>
            )}
          </div>
          <p className="text-body-sm text-text-secondary mt-2">
            Releasing a hold and archiving need a second person (a Supervisor of the case). Nothing is deleted, and an archived document cannot be un-archived in this version.
          </p>
        </div>
      )}
      {events.error ? (
        <p className="text-body-md text-text-secondary">The custody timeline could not be loaded: {errorMessage(events.error)}</p>
      ) : !events.data ? (
        <p className="text-body-md text-text-secondary">Loading.</p>
      ) : (
        <ol className="divide-y divide-border" aria-label="Custody timeline">
          {events.data.events.map((e) => (
            <li key={e.id} className="py-2">
              <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="text-body-md text-text font-medium">{e.label}</span>
                <time dateTime={e.occurred_at} className="font-mono text-code-md">{formatDateTimeIST(e.occurred_at)}</time>
                <span className="text-body-sm text-text-secondary">{e.actor_id} ({e.actor_role}){e.client_ip ? ` from ${e.client_ip}` : ''}</span>
                <span className="text-body-sm text-text-secondary font-mono">
                  {e.log_index !== null ? `log #${e.log_index}` : 'not yet in the log'}
                </span>
              </div>
              {e.reason && <p className="text-body-sm text-text-secondary">Reason: {e.reason}</p>}
            </li>
          ))}
          {events.data.more && <li className="py-2 text-body-sm text-text-secondary">Older events are not shown here.</li>}
        </ol>
      )}
    </section>
  );
};
