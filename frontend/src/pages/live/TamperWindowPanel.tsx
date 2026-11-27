import React, { useState } from 'react';
import { Clock } from 'lucide-react';
import { checkLogProof, getTamperWindow, type LogProofAnswer, type WindowEvent } from '../../api/live';
import { errorMessage, useApi } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { Button } from '../../components/ui/Button';

const CHECK_TEXT: Record<string, string> = {
  staff_verify: 'a copy checked by staff',
  public_verify: 'a copy checked on the public page',
  copy_issue: 'a QR-sealed copy issued',
  download: 'a QR-sealed copy downloaded',
  export: 'an export',
  periodic_recheck: 'a periodic re-check of the stored original',
};

/**
 * The tamper window of a document or of one QR-sealed copy (Phase 24): when a change was found, when it can have
 * happened, who acted then, and every event in between with a button to check its transparency log proof.
 */
export const TamperWindowPanel: React.FC<{ documentId: string; copies: string[] }> = ({ documentId, copies }) => {
  const [copy, setCopy] = useState<string>('');
  const win = useApi(() => getTamperWindow(documentId, copy || undefined), [documentId, copy]);
  const [proofs, setProofs] = useState<Record<number, LogProofAnswer | 'busy'>>({});

  const check = async (e: WindowEvent) => {
    setProofs((p) => ({ ...p, [e.id]: 'busy' }));
    try {
      const out = await checkLogProof(documentId, e.id);
      setProofs((p) => ({ ...p, [e.id]: out }));
    } catch (err) {
      setProofs((p) => ({ ...p, [e.id]: { verified: { ok: false, message: errorMessage(err) } } as LogProofAnswer }));
    }
  };

  const w = win.data;
  return (
    <section aria-labelledby="window-title" className="bg-surface border border-border rounded-lg p-4 mb-6">
      <h2 id="window-title" className="text-headline-md text-navy mb-1 flex items-center gap-2">
        <Clock className="w-5 h-5" aria-hidden="true" /> Tamper window
      </h2>
      <p className="text-body-sm text-text-secondary mb-3">
        If any check found a change, this shows the time between the last check that found nothing changed and the first one that found a change, and who did what in between.
      </p>
      {copies.length > 0 && (
        <div className="mb-3">
          <label htmlFor="window-copy" className="text-body-sm text-text-secondary mr-2">Show the window for</label>
          <select id="window-copy" className="h-9 rounded-md border border-border bg-surface px-2 text-body-md" value={copy} onChange={(e) => setCopy(e.target.value)}>
            <option value="">the whole document</option>
            {copies.map((c) => (
              <option key={c} value={c}>copy {c}</option>
            ))}
          </select>
        </div>
      )}
      {win.error ? (
        <p className="text-body-md text-text-secondary">The window could not be loaded: {errorMessage(win.error)}</p>
      ) : !w ? (
        <p className="text-body-md text-text-secondary">Loading.</p>
      ) : w.status === 'no_tampering_found' || !w.window ? (
        <div>
          <p className="text-body-md text-text">{w.note}</p>
          <ChecksList checks={w.checks} />
        </div>
      ) : (
        <div>
          <p className="text-body-md text-text mb-2" role="status">
            A change was found. It can have happened between{' '}
            <time dateTime={w.window.start} className="font-mono text-code-md">{formatDateTimeIST(w.window.start)}</time> and{' '}
            <time dateTime={w.window.end} className="font-mono text-code-md">{formatDateTimeIST(w.window.end)}</time>.
          </p>
          <ul className="text-body-sm text-text-secondary mb-3 space-y-1">
            <li>
              Start: {w.window.start_check ? `${CHECK_TEXT[w.window.start_check.kind] ?? w.window.start_check.kind}, found unchanged` : 'when the version was sealed'}.
              {w.window.note ? ` ${w.window.note}` : ''}
            </li>
            <li>
              End: {CHECK_TEXT[w.window.end_check.kind] ?? w.window.end_check.kind}, found a change
              {w.window.end_check.copy_id ? ` (copy ${w.window.end_check.copy_id})` : ''}.
            </li>
          </ul>
          <h3 className="text-body-md font-medium text-text mb-1">People in the window</h3>
          <ul className="mb-3 text-body-md" aria-label="People in the window">
            {w.users.length === 0 && <li className="text-text-secondary">No person acted in this time.</li>}
            {w.users.map((u) => (
              <li key={u.user_id}>{u.user_id} ({u.role}): {u.events} {u.events === 1 ? 'event' : 'events'}</li>
            ))}
          </ul>
          <p className="text-body-sm text-text-secondary mb-3">
            Members of the case by then, who could have opened the document without an event showing it:{' '}
            {w.members_with_access.map((m) => `${m.user_id} (${m.role})`).join(', ') || 'none'}.
          </p>
          <h3 className="text-body-md font-medium text-text mb-1">Events in the window</h3>
          <ol className="divide-y divide-border" aria-label="Events in the window">
            {w.events.map((e) => (
              <li key={e.id} className="py-2">
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <span className="text-body-md font-medium text-text">{e.label}</span>
                  <time dateTime={e.occurred_at} className="font-mono text-code-md">{formatDateTimeIST(e.occurred_at)}</time>
                  <span className="text-body-sm text-text-secondary">{e.actor_id} ({e.actor_role})</span>
                  <span className="text-body-sm text-text-secondary font-mono">
                    {e.log.status === 'proof_available' ? `log #${e.log.leaf_index}, tree size ${e.log.tree_size}` : 'not yet in the log'}
                  </span>
                  {e.log.status === 'proof_available' && (
                    <Button size="sm" variant="secondary" disabled={proofs[e.id] === 'busy'} onClick={() => void check(e)}>
                      Check log proof
                    </Button>
                  )}
                </div>
                {proofs[e.id] && proofs[e.id] !== 'busy' && (
                  <p role="status" className={`text-body-sm mt-1 ${(proofs[e.id] as LogProofAnswer).verified.ok ? 'text-identical-text' : 'text-altered-text'}`}>
                    {(proofs[e.id] as LogProofAnswer).verified.message}
                  </p>
                )}
              </li>
            ))}
          </ol>
          {w.events_truncated && <p className="text-body-sm text-text-secondary mt-1">More events happened in this window than are shown.</p>}
          <p className="text-body-sm text-text-secondary mt-2">
            Save a proof and check it without trusting this server with <span className="font-mono">python tools/verify_ledger.py inclusion</span>.
          </p>
        </div>
      )}
    </section>
  );
};

const ChecksList: React.FC<{ checks: { kind: string; result: string; checked_at: string; copy_id: string | null }[] }> = ({ checks }) =>
  checks.length === 0 ? null : (
    <ul className="mt-2 text-body-sm text-text-secondary" aria-label="Checks made">
      {checks.slice(-5).map((c, i) => (
        <li key={`${c.checked_at}-${i}`}>
          <time dateTime={c.checked_at} className="font-mono text-code-md">{formatDateTimeIST(c.checked_at)}</time> {CHECK_TEXT[c.kind] ?? c.kind}
          {c.copy_id ? ` (${c.copy_id})` : ''}: {c.result}
        </li>
      ))}
    </ul>
  );
