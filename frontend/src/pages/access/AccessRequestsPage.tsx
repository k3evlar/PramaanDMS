import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Check, KeyRound, X } from 'lucide-react';
import type { AccessRequest, AccessStatus } from '../../types';
import { createAccessRequest, decideAccessRequest, listAccessRequests, listRequestableCases } from '../../api/access';
import { ROLE_LABELS } from '../../api/audit';
import { useSession } from '../../api/session';
import { errorMessage, useApi } from '../../api/useApi';
import { formatDateTimeIST, formatRelative } from '../../lib/format';
import { hasPermission } from '../../store/sessionStore';
import { PageHeader } from '../../components/domain/PageHeader';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorState } from '../../components/ui/ErrorState';
import { Field } from '../../components/ui/Field';
import { Modal } from '../../components/ui/Modal';
import { Select } from '../../components/ui/Select';
import { Tabs } from '../../components/ui/Tabs';
import { Textarea } from '../../components/ui/Textarea';
import { toast } from '../../components/ui/Toast';

type TabId = AccessStatus | 'ALL';
const TAB_ORDER: TabId[] = ['PENDING', 'APPROVED', 'DENIED', 'ALL'];
const TAB_LABELS: Record<TabId, string> = { PENDING: 'Pending', APPROVED: 'Approved', DENIED: 'Denied', ALL: 'All' };

export const StatusBadge: React.FC<{ status: AccessStatus }> = ({ status }) => {
  if (status === 'APPROVED')
    return (
      <Badge variant="identical" icon={<Check className="w-3 h-3" aria-hidden="true" />}>
        Approved
      </Badge>
    );
  if (status === 'DENIED')
    return (
      <Badge variant="altered" icon={<X className="w-3 h-3" aria-hidden="true" />}>
        Denied
      </Badge>
    );
  return (
    <Badge variant="inconclusive" withDot>
      Pending
    </Badge>
  );
};

const decisionSchema = z.object({ reason: z.string().trim().min(5, 'Record a reason of at least 5 characters.') });
type DecisionForm = z.infer<typeof decisionSchema>;

const requestSchema = z.object({
  caseId: z.string().min(1, 'Choose a case.'),
  reason: z.string().trim().min(10, 'Explain why you need access (at least 10 characters).'),
});
type RequestForm = z.infer<typeof requestSchema>;

export const AccessRequestsPage: React.FC = () => {
  const { user } = useSession();
  const canDecide = hasPermission(user.role, 'decide_access');
  const [tab, setTab] = useState<TabId>('PENDING');
  const [deciding, setDeciding] = useState<{ request: AccessRequest; decision: 'APPROVED' | 'DENIED' } | null>(null);
  const [requestOpen, setRequestOpen] = useState(false);

  const all = useApi(() => listAccessRequests(), []);
  const rows = (all.data ?? []).filter((r) => tab === 'ALL' || r.status === tab);
  const count = (t: TabId) => (all.data ?? []).filter((r) => t === 'ALL' || r.status === t).length;

  const columns: Column<AccessRequest>[] = [
    { key: 'id', header: 'Request', render: (r) => <span className="font-mono text-code-md">{r.id}</span> },
    {
      key: 'requestedBy',
      header: 'Requested by',
      render: (r) => (
        <span className="flex flex-col">
          <span className="font-medium">{r.requestedBy}</span>
          <span className="text-body-sm text-text-secondary">
            {ROLE_LABELS[r.requestorRole]} · {r.requestorStation}
          </span>
        </span>
      ),
    },
    {
      key: 'case',
      header: 'Case',
      render: (r) => (
        <span className="flex flex-col font-mono text-code-md">
          {hasPermission(user.role, 'cases') && canDecide ? (
            <Link to={`/cases/${r.caseId}`} className="text-navy underline underline-offset-2 hover:text-teal">
              {r.caseId}
            </Link>
          ) : (
            <span>{r.caseId}</span>
          )}
          <span className="text-text-secondary">FIR {r.firNumber}</span>
        </span>
      ),
    },
    { key: 'reason', header: 'Reason', className: 'max-w-[22rem]', render: (r) => <span className="block">{r.reason}</span> },
    {
      key: 'requestedAt',
      header: 'Requested',
      render: (r) => (
        <time dateTime={r.requestedAt} title={formatDateTimeIST(r.requestedAt, true)} className="font-mono text-code-md whitespace-nowrap">
          {formatRelative(r.requestedAt)}
        </time>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => (
        <span className="flex flex-col gap-1 items-start">
          <StatusBadge status={r.status} />
          {r.decisionBy && (
            <span className="text-body-sm text-text-secondary">
              {r.decisionBy}
              {r.decisionAt && (
                <>
                  {' '}
                  · <time dateTime={r.decisionAt} className="font-mono">{formatDateTimeIST(r.decisionAt)}</time>
                </>
              )}
              {r.decisionReason && <span className="block text-text">“{r.decisionReason}”</span>}
            </span>
          )}
        </span>
      ),
    },
  ];
  if (canDecide) {
    columns.push({
      key: 'actions',
      header: 'Decision',
      render: (r) =>
        r.status === 'PENDING' ? (
          <span className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => setDeciding({ request: r, decision: 'APPROVED' })} aria-label={`Approve ${r.id} from ${r.requestedBy}`}>
              Approve
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setDeciding({ request: r, decision: 'DENIED' })} aria-label={`Deny ${r.id} from ${r.requestedBy}`}>
              Deny
            </Button>
          </span>
        ) : (
          <span className="text-body-sm text-text-secondary">Decided</span>
        ),
    });
  }

  return (
    <div>
      <PageHeader
        title="Access requests"
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Access requests' }]}
        description={
          canDecide
            ? 'Requests from officers for access to cases they are not assigned to. Every decision is recorded in the audit ledger.'
            : 'Request read access to a case you are not assigned to. The Station House Officer approves or denies each request.'
        }
        actions={
          hasPermission(user.role, 'request_access') && (
            <Button onClick={() => setRequestOpen(true)} leftIcon={<KeyRound className="w-4 h-4" aria-hidden="true" />}>
              Request access
            </Button>
          )
        }
      />

      <Tabs
        aria-label="Filter requests by status"
        activeTab={tab}
        onChange={(id) => setTab(id as TabId)}
        tabs={TAB_ORDER.map((t) => ({
          id: t,
          label: TAB_LABELS[t],
          badge: <span className="font-mono text-code-sm text-text-secondary">{all.data ? count(t) : '...'}</span>,
        }))}
      />

      <div role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="mt-4">
        {all.error ? (
          <ErrorState title="Could not load access requests" message={errorMessage(all.error)} onRetry={all.reload} />
        ) : !all.loading && rows.length === 0 ? (
          <EmptyState
            icon={<KeyRound className="w-6 h-6" aria-hidden="true" />}
            title={tab === 'PENDING' ? 'No pending requests' : `No ${TAB_LABELS[tab].toLowerCase()} requests`}
            description={canDecide ? 'New requests from officers will appear here.' : 'Requests you make will appear here.'}
          />
        ) : (
          <DataTable
            columns={columns}
            data={rows}
            keyField="id"
            caption={`${TAB_LABELS[tab]} access requests`}
            isLoading={all.loading}
            mobileTitle={(r) => (
              <span className="font-mono">
                {r.id} · {r.caseId}
              </span>
            )}
          />
        )}
      </div>

      {deciding && <DecisionModal key={`${deciding.request.id}-${deciding.decision}`} {...deciding} onClose={() => setDeciding(null)} />}
      {requestOpen && <RequestModal onClose={() => setRequestOpen(false)} />}
    </div>
  );
};

const DecisionModal: React.FC<{ request: AccessRequest; decision: 'APPROVED' | 'DENIED'; onClose: () => void }> = ({ request, decision, onClose }) => {
  const [submitError, setSubmitError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<DecisionForm>({ resolver: zodResolver(decisionSchema), defaultValues: { reason: '' } });
  const approve = decision === 'APPROVED';

  const onSubmit = async (values: DecisionForm) => {
    setSubmitError(null);
    try {
      await decideAccessRequest(request.id, decision, values.reason);
      toast.success(`${request.id} ${approve ? 'approved' : 'denied'}. The decision was added to the audit ledger.`, approve ? 'Access approved' : 'Access denied');
      onClose();
    } catch (err) {
      setSubmitError(errorMessage(err));
    }
  };

  return (
    <Modal
      isOpen
      onClose={onClose}
      title={`${approve ? 'Approve' : 'Deny'} access request ${request.id}`}
      subtitle={`${request.requestedBy} is asking for access to ${request.caseId} (FIR ${request.firNumber}).`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="decision-form" variant={approve ? 'primary' : 'destructive'} isLoading={isSubmitting}>
            {approve ? 'Approve access' : 'Deny access'}
          </Button>
        </>
      }
    >
      <form id="decision-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        <div className="rounded-md bg-canvas border border-border p-3 text-body-md">
          <p className="text-label-caps text-text-secondary">Officer’s reason</p>
          <p className="mt-0.5">{request.reason}</p>
        </div>
        <Field label="Reason for decision" required error={errors.reason?.message} helpText="Recorded in the audit ledger and shown to the requesting officer.">
          <Textarea rows={3} {...register('reason')} />
        </Field>
        {submitError && (
          <p role="alert" className="text-body-md text-altered-text">
            {submitError}
          </p>
        )}
      </form>
    </Modal>
  );
};

const RequestModal: React.FC<{ onClose: () => void }> = ({ onClose }) => {
  const cases = useApi(() => listRequestableCases(), []);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RequestForm>({ resolver: zodResolver(requestSchema), defaultValues: { caseId: '', reason: '' } });

  const onSubmit = async (values: RequestForm) => {
    setSubmitError(null);
    try {
      const req = await createAccessRequest(values);
      toast.success(`${req.id} sent to the Station House Officer.`, 'Access requested');
      onClose();
    } catch (err) {
      setSubmitError(errorMessage(err));
    }
  };

  const options = cases.data ?? [];
  const noneAvailable = !cases.loading && options.length === 0;

  return (
    <Modal
      isOpen
      onClose={onClose}
      title="Request access to a case"
      subtitle="The Station House Officer reviews the request. You will see the case under Cases once it is approved."
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" form="request-form" isLoading={isSubmitting} disabled={noneAvailable || cases.loading}>
            Send request
          </Button>
        </>
      }
    >
      <form id="request-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
        {cases.error ? (
          <p role="alert" className="text-body-md text-altered-text">
            {errorMessage(cases.error)}
          </p>
        ) : noneAvailable ? (
          <p className="text-body-md text-text-secondary">You already have access to, or a pending request for, every case.</p>
        ) : (
          <>
            <Field label="Case" required error={errors.caseId?.message}>
              <Select {...register('caseId')} disabled={cases.loading}>
                <option value="">{cases.loading ? 'Loading cases…' : 'Choose a case'}</option>
                {options.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.id} · FIR {c.firNumber} · {c.title}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Reason" required error={errors.reason?.message} helpText="Explain how this case relates to your investigation.">
              <Textarea rows={4} {...register('reason')} />
            </Field>
          </>
        )}
        {submitError && (
          <p role="alert" className="text-body-md text-altered-text">
            {submitError}
          </p>
        )}
      </form>
    </Modal>
  );
};
