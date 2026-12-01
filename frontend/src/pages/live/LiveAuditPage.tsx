import React, { useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import {
  getInclusionProof,
  getLatestHead,
  listAlerts,
  listTreeHeads,
  runLedgerCheck,
  searchCustody,
  type CheckOutcome,
  type CustodyEventRow,
  type CustodyFilters,
  type InclusionProof,
} from '../../api/staff';
import { ApiError } from '../../api/client';
import { errorMessage, useApi } from '../../api/useApi';
import { verifyInclusion, type ProofCheck } from '../../lib/merkle';
import { formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Field } from '../../components/ui/Field';
import { Input } from '../../components/ui/Input';
import { toast } from '../../components/ui/Toast';
import { Async, Panel } from './LivePanel';

const PAGE = 50;

/** The Auditor's screen: custody events with filters, the signed tree heads, the alerts, a log check, and one inclusion proof. */
export const LiveAuditPage: React.FC = () => (
  <>
    <PageHeader
      title="Audit log"
      description="What was done with evidence, who did it, and proof that the log has not been changed. The log holds IDs, hashes and metadata, never document content."
    />
    <LedgerStatus />
    <ProofChecker />
    <Events />
  </>
);

const LedgerStatus: React.FC = () => {
  const head = useApi(() => getLatestHead(), []);
  const heads = useApi(() => listTreeHeads(10), []);
  const alerts = useApi(() => listAlerts(), []);
  const [outcome, setOutcome] = useState<CheckOutcome | null>(null);
  const [busy, setBusy] = useState(false);
  const noHead = head.error instanceof ApiError && head.error.status === 404;

  const check = async () => {
    setBusy(true);
    try {
      setOutcome(await runLedgerCheck());
      alerts.reload();
    } catch (err) {
      toast.error(errorMessage(err), 'The check did not run');
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <Panel
        id="ledger-state"
        title="Transparency log"
        hint="Every custody event becomes an entry in a signed log. The checker reads the whole log and looks for gaps, changed entries and a stalled signer."
        actions={<Button size="sm" onClick={check} isLoading={busy} leftIcon={<ShieldCheck className="w-4 h-4" aria-hidden="true" />}>Run a check</Button>}
      >
        {outcome && (
          <p role="status" className={`mb-3 text-body-md ${outcome.ok ? 'text-identical-text' : 'text-altered-text'}`}>
            {outcome.ok ? 'The check found no problem.' : `The check found ${outcome.problems.length} problem(s).`} It read {outcome.leaves_checked} entries and {outcome.heads_checked} tree heads
            {outcome.new_alerts > 0 ? `, and added ${outcome.new_alerts} new alert(s)` : ''}.
            {!outcome.complete && ` Part of the check could not run: ${outcome.errors.join('; ')}.`}
          </p>
        )}
        {noHead ? (
          <p className="text-body-md text-text-secondary">The log has no signed tree head yet. The worker signs one after the first events.</p>
        ) : (
          <Async state={head} label="the tree head" empty="The log has no signed tree head yet.">
            {(h) => (
              <dl className="grid grid-cols-1 sm:grid-cols-3 gap-x-6 gap-y-2 text-body-md">
                <div><dt className="text-label-caps text-text-secondary">Latest size</dt><dd>{h.tree_head.tree_size} entries</dd></div>
                <div><dt className="text-label-caps text-text-secondary">Signed</dt><dd><time dateTime={h.tree_head.timestamp}>{formatDateTimeIST(h.tree_head.timestamp)}</time></dd></div>
                <div><dt className="text-label-caps text-text-secondary">Key</dt><dd>{h.tree_head.key_name}, version {h.tree_head.key_version}</dd></div>
                <div className="sm:col-span-3 min-w-0"><dt className="text-label-caps text-text-secondary">Root hash</dt><dd className="font-mono text-code-md break-all">{h.tree_head.root_hash}</dd></div>
              </dl>
            )}
          </Async>
        )}
      </Panel>
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-x-6">
        <Panel id="tree-heads" title="Signed tree heads">
          <Async state={heads} label="the tree heads" empty="No tree head has been signed yet." isEmpty={(h) => h.tree_heads.length === 0}>
            {(h) => (
              <ul className="divide-y divide-border">
                {h.tree_heads.map((t) => (
                  <li key={t.tree_size} className="py-2 text-body-md">
                    {t.tree_size} entries <span className="text-body-sm text-text-secondary">signed <time dateTime={t.timestamp}>{formatDateTimeIST(t.timestamp)}</time>, key version {t.key_version}</span>
                  </li>
                ))}
              </ul>
            )}
          </Async>
        </Panel>
        <Panel id="alerts" title="Alerts">
          <Async state={alerts} label="the alerts" empty="The checker has found no problem." isEmpty={(a) => a.alerts.length === 0}>
            {(a) => (
              <ul className="divide-y divide-border">
                {a.alerts.map((x) => (
                  <li key={x.id} className="py-2 text-body-md">
                    <span className="font-medium">{x.kind}</span>{' '}
                    <span className="text-body-sm text-text-secondary">first seen <time dateTime={x.first_seen}>{formatDateTimeIST(x.first_seen)}</time></span>
                  </li>
                ))}
              </ul>
            )}
          </Async>
        </Panel>
      </div>
    </>
  );
};

const ProofResult: React.FC<{ proof: InclusionProof; check: ProofCheck }> = ({ proof, check }) => (
  <div role="status" className="mt-3 text-body-md">
    <p className={check.ok ? 'text-identical-text font-medium' : 'text-altered-text font-medium'}>
      {check.ok
        ? `Entry ${proof.index} is in the log. The proof of ${proof.proof.length} hashes leads to the root of the tree of ${proof.tree_size} entries.`
        : `The proof for entry ${proof.index} did not check: ${check.reason}`}
    </p>
    <p className="text-body-sm text-text-secondary mt-1">
      Root hash <span className="font-mono break-all">{proof.root_hash}</span>. The tree head was signed by {proof.tree_head.key_name}, version {proof.tree_head.key_version}, on <time dateTime={proof.tree_head.timestamp}>{formatDateTimeIST(proof.tree_head.timestamp)}</time>.
      To check that signature too, save the proof and use <span className="font-mono">tools/verify_ledger.py</span> without the server.
    </p>
  </div>
);

const ProofChecker: React.FC = () => {
  const [index, setIndex] = useState('');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ proof: InclusionProof; check: ProofCheck } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const run = async (i: number) => {
    setBusy(true);
    setProblem(null);
    try {
      const proof = await getInclusionProof(i);
      const check = await verifyInclusion(proof.leaf_data, proof.leaf_hash, proof.index, proof.tree_size, proof.proof, proof.root_hash);
      setResult({ proof, check });
    } catch (err) {
      setResult(null);
      setProblem(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel id="proof" title="Check one entry" hint="Ask the server for the proof that one log entry is in the tree, then check the proof here, in your browser.">
      <form
        aria-label="Check one entry"
        className="flex flex-col sm:flex-row sm:items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          const n = Number(index);
          if (!Number.isInteger(n) || n < 0) return setProblem('Enter the entry number, a whole number from 0.');
          void run(n);
        }}
        noValidate
      >
        <Field label="Entry number" error={problem ?? undefined} className="w-full sm:w-56">
          <Input inputMode="numeric" value={index} onChange={(e) => setIndex(e.target.value)} placeholder="0" />
        </Field>
        <Button type="submit" isLoading={busy}>Check the proof</Button>
      </form>
      {result && <ProofResult proof={result.proof} check={result.check} />}
    </Panel>
  );
};

const Events: React.FC = () => {
  const [draft, setDraft] = useState({ event_type: '', actor: '', document_id: '' });
  const [filters, setFilters] = useState<CustodyFilters>({});
  const [offset, setOffset] = useState(0);
  const state = useApi(() => searchCustody({ ...filters, offset, limit: PAGE }), [filters, offset]);
  const [proofOf, setProofOf] = useState<{ row: CustodyEventRow; proof?: InclusionProof; check?: ProofCheck; error?: string } | null>(null);

  const check = async (row: CustodyEventRow) => {
    if (row.log_index === null || row.log_index === undefined) return;
    setProofOf({ row });
    try {
      const proof = await getInclusionProof(row.log_index);
      const c = await verifyInclusion(proof.leaf_data, proof.leaf_hash, proof.index, proof.tree_size, proof.proof, proof.root_hash);
      setProofOf({ row, proof, check: c });
    } catch (err) {
      setProofOf({ row, error: errorMessage(err) });
    }
  };

  return (
    <Panel id="events" title="Custody events">
      <form
        aria-label="Filter the custody events"
        className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-4"
        onSubmit={(e) => {
          e.preventDefault();
          setOffset(0);
          setFilters({ event_type: draft.event_type.trim(), actor: draft.actor.trim(), document_id: draft.document_id.trim() });
        }}
        noValidate
      >
        <Field label="Event type" helpText="For example report. or qr_copy.issued">
          <Input value={draft.event_type} maxLength={48} onChange={(e) => setDraft({ ...draft, event_type: e.target.value })} />
        </Field>
        <Field label="Person">
          <Input value={draft.actor} maxLength={64} onChange={(e) => setDraft({ ...draft, actor: e.target.value })} />
        </Field>
        <Field label="Document ID">
          <Input value={draft.document_id} maxLength={36} onChange={(e) => setDraft({ ...draft, document_id: e.target.value })} />
        </Field>
        <div className="sm:col-span-3"><Button type="submit">Apply filters</Button></div>
      </form>
      <Async state={state} label="the custody events" empty="No event matches." isEmpty={(d) => d.events.length === 0}>
        {(data) => (
          <>
            <ul className="divide-y divide-border">
              {data.events.map((e) => (
                <li key={e.id} className="py-2">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="font-mono text-code-md">#{e.id}</span>
                    <time dateTime={e.occurred_at} className="font-mono text-code-md">{formatDateTimeIST(e.occurred_at, true)}</time>
                    <Badge variant="neutral">{e.event_type}</Badge>
                    <span className="text-body-md">{e.actor_id} ({e.actor_role})</span>
                    {e.log_index !== null && e.log_index !== undefined ? (
                      <Button size="sm" variant="ghost" onClick={() => check(e)}>Check proof of entry {e.log_index}</Button>
                    ) : (
                      <span className="text-body-sm text-text-secondary">not yet in the log</span>
                    )}
                  </div>
                  {e.reason && <p className="text-body-sm text-text-secondary">Reason: {e.reason}</p>}
                  {proofOf?.row.id === e.id && (
                    proofOf.error ? <p role="status" className="text-body-sm text-altered-text mt-1">{proofOf.error}</p>
                      : proofOf.proof && proofOf.check ? <ProofResult proof={proofOf.proof} check={proofOf.check} />
                      : <p role="status" className="text-body-sm mt-1">Checking.</p>
                  )}
                </li>
              ))}
            </ul>
            <div className="flex gap-2 mt-3">
              <Button size="sm" variant="secondary" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Earlier events</Button>
              <Button size="sm" variant="secondary" disabled={!data.more} onClick={() => setOffset(offset + PAGE)}>Later events</Button>
            </div>
          </>
        )}
      </Async>
    </Panel>
  );
};
