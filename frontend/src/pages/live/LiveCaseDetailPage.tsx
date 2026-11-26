import React, { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { FileQuestion, Lock, UploadCloud, UserPlus } from 'lucide-react';
import {
  ADD_MEMBER_ROLES,
  addMember,
  DOC_TYPE_LABELS,
  listCases,
  listDocuments,
  listMembers,
  ROLE_LABELS,
  UPLOAD_ROLES,
  type BackendRole,
  type LiveDocument,
  type LiveMember,
} from '../../api/live';
import { BACKEND_ROLE } from '../../api/http';
import { useSession } from '../../api/session';
import { errorMessage, isForbidden, isNotFound, useApi } from '../../api/useApi';
import { PRESET_USERS } from '../../store/sessionStore';
import { formatBytes, formatDateTimeIST } from '../../lib/format';
import { StatusBadges } from './CustodyPanel';
import { PageHeader } from '../../components/domain/PageHeader';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { Select } from '../../components/ui/Select';
import { Skeleton } from '../../components/ui/Skeleton';
import { ErrorState } from '../../components/ui/ErrorState';
import { EmptyState } from '../../components/ui/EmptyState';
import { toast } from '../../components/ui/Toast';

const linkButton = 'inline-flex items-center gap-2 h-[38px] px-3.5 rounded-md text-body-md font-medium';

export const LiveCaseDetailPage: React.FC = () => {
  const { caseId = '' } = useParams();
  const { user } = useSession();
  const navigate = useNavigate();
  const myRole = BACKEND_ROLE[user.role];
  const cases = useApi(() => listCases(), []);
  const members = useApi(() => listMembers(caseId), [caseId]);
  // Auditors are members but see no document data, so the list is not asked for.
  const readsDocuments = myRole !== 'AUDITOR';
  const docs = useApi(() => (readsDocuments ? listDocuments(caseId) : Promise.resolve([] as LiveDocument[])), [caseId, readsDocuments]);
  const theCase = cases.data?.find((c) => c.id === caseId);

  if (members.error && (isForbidden(members.error) || isNotFound(members.error))) {
    return (
      <>
        <PageHeader title="Case" breadcrumbs={[{ label: 'Cases', to: '/cases' }, { label: 'Case' }]} />
        <EmptyState
          icon={<FileQuestion className="w-6 h-6" aria-hidden="true" />}
          title={isForbidden(members.error) ? 'You are not a member of this case' : 'Case not found'}
          description={errorMessage(members.error)}
          action={<Link to="/cases" className={`${linkButton} border border-border bg-surface hover:bg-canvas`}>Back to cases</Link>}
        />
      </>
    );
  }
  if (cases.error || members.error) {
    return <ErrorState title="Could not load the case" message={errorMessage(cases.error ?? members.error)} onRetry={() => { cases.reload(); members.reload(); }} />;
  }
  if (!theCase || !members.data) {
    return (
      <div aria-busy="true" aria-label="Loading case" className="space-y-4">
        <Skeleton height={64} />
        <Skeleton height={200} />
      </div>
    );
  }

  const canUpload = UPLOAD_ROLES.includes(myRole);
  const docColumns: Column<LiveDocument>[] = [
    {
      key: 'title',
      header: 'Document',
      render: (d) => (
        <span>
          <span className="block font-medium text-navy">{d.title}</span>
          {(d.legal_hold_active || d.archived) && (
            <span className="flex flex-wrap gap-1 my-1"><StatusBadges doc={d} /></span>
          )}
          <span className="block text-body-sm text-text-secondary">{DOC_TYPE_LABELS[d.doc_type]}</span>
        </span>
      ),
    },
    {
      key: 'version',
      header: 'Latest version',
      render: (d) => {
        const v = d.versions[d.versions.length - 1];
        return (
          <span>
            <span className="block font-mono text-code-md break-all">{v.original_name}</span>
            <span className="block text-body-sm text-text-secondary font-mono">
              v{v.version_no} · {formatBytes(v.size_bytes)} · {v.page_count} {v.page_count === 1 ? 'page' : 'pages'}
            </span>
          </span>
        );
      },
    },
    {
      key: 'lock',
      header: 'Storage',
      render: (d) => {
        const v = d.versions[d.versions.length - 1];
        return (
          <span>
            <Badge variant="identical" icon={<Lock className="w-3 h-3" aria-hidden="true" />}>
              Write-once
            </Badge>
            <span className="block text-body-sm text-text-secondary mt-1">
              {v.lock_mode} lock until <time dateTime={v.retain_until} className="font-mono">{formatDateTimeIST(v.retain_until)}</time>
            </span>
          </span>
        );
      },
    },
    {
      key: 'sha256',
      header: 'SHA-256',
      render: (d) => <HashDisplay hash={d.versions[d.versions.length - 1].sha256} compact keep={6} label={`SHA-256 of ${d.title}`} />,
    },
    {
      key: 'uploaded',
      header: 'Uploaded',
      hideOnMobile: true,
      render: (d) => (
        <span>
          <time dateTime={d.created_at} className="block font-mono text-code-md whitespace-nowrap">{formatDateTimeIST(d.created_at)}</time>
          <span className="block text-body-sm text-text-secondary">{d.created_by}</span>
        </span>
      ),
    },
  ];

  return (
    <>
      <PageHeader
        title={<span className="font-mono">{theCase.case_number}</span>}
        documentTitle={theCase.case_number}
        description={theCase.title}
        breadcrumbs={[{ label: 'Cases', to: '/cases' }, { label: theCase.case_number }]}
        actions={
          canUpload && (
            <Link to={`/upload?case=${theCase.id}`} className={`${linkButton} bg-navy text-surface hover:bg-navy-hover`}>
              <UploadCloud className="w-4 h-4" aria-hidden="true" /> Upload a document
            </Link>
          )
        }
      />

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6 items-start">
        <section aria-labelledby="docs-title" className="xl:col-span-2 min-w-0">
          <h2 id="docs-title" className="text-headline-md text-navy mb-2">Documents</h2>
          {!readsDocuments ? (
            <p className="text-body-md text-text-secondary bg-surface border border-border rounded-lg p-4">
              Auditors see who is in a case, but not its documents.
            </p>
          ) : docs.error ? (
            <ErrorState title="Could not load documents" message={errorMessage(docs.error)} onRetry={docs.reload} />
          ) : (
            <DataTable
              caption={`Documents in ${theCase.case_number}`}
              columns={docColumns}
              data={docs.data ?? []}
              keyField="id"
              isLoading={docs.loading}
              onRowClick={(d) => navigate(`/documents/${d.id}`)}
              rowLabel={(d) => `Open document ${d.title}`}
              mobileTitle={(d) => d.title}
              emptyMessage={canUpload ? 'No documents yet. Upload the first one.' : 'No documents yet.'}
            />
          )}
        </section>

        <MembersPanel caseId={theCase.id} members={members.data} canAdd={ADD_MEMBER_ROLES.includes(myRole)} onAdded={members.reload} />
      </div>
    </>
  );
};

const ADDABLE: readonly BackendRole[] = ['IO', 'SUPERVISOR', 'CLERK', 'AUDITOR'];

const MembersPanel: React.FC<{ caseId: string; members: LiveMember[]; canAdd: boolean; onAdded: () => void }> = ({
  caseId,
  members,
  canAdd,
  onAdded,
}) => {
  // The demo users on the sign-in screen, with the backend role they act as.
  const candidates = Object.values(PRESET_USERS)
    .map((u) => ({ user: u, role: BACKEND_ROLE[u.role] }))
    .filter((c) => ADDABLE.includes(c.role) && !members.some((m) => m.user_id === c.user.id));
  const [pick, setPick] = useState('');
  const [busy, setBusy] = useState(false);
  const nameOf = (id: string) => Object.values(PRESET_USERS).find((u) => u.id === id)?.name;

  const add = async () => {
    const c = candidates.find((x) => x.user.id === pick);
    if (!c) return;
    setBusy(true);
    try {
      await addMember(caseId, c.user.id, c.role);
      toast.success(`${c.user.name} was added as ${ROLE_LABELS[c.role]}. The change is recorded.`, 'Member added');
      setPick('');
      onAdded();
    } catch (err) {
      toast.error(errorMessage(err), 'Could not add the member');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-labelledby="members-title" className="bg-surface border border-border rounded-lg min-w-0">
      <h2 id="members-title" className="text-headline-md text-navy px-4 py-3 border-b border-border">Members</h2>
      <ul className="p-4 space-y-2">
        {members.map((m) => (
          <li key={m.user_id} className="flex items-center justify-between gap-2">
            <span>
              <span className="block text-body-md text-text">{nameOf(m.user_id) ?? m.user_id}</span>
              <span className="block font-mono text-code-sm text-text-secondary">{m.user_id}</span>
            </span>
            <Badge variant="outline">{ROLE_LABELS[m.role] ?? m.role}</Badge>
          </li>
        ))}
      </ul>
      {canAdd && candidates.length > 0 && (
        <div className="px-4 pb-4 flex flex-col gap-2">
          <label htmlFor="add-member" className="text-body-sm text-text-secondary">Add a member</label>
          <Select id="add-member" value={pick} onChange={(e) => setPick(e.target.value)}>
            <option value="">Choose a person</option>
            {candidates.map((c) => (
              <option key={c.user.id} value={c.user.id}>
                {c.user.name} ({ROLE_LABELS[c.role]})
              </option>
            ))}
          </Select>
          <Button variant="secondary" onClick={add} disabled={!pick} isLoading={busy} leftIcon={<UserPlus className="w-4 h-4" aria-hidden="true" />}>
            Add to case
          </Button>
        </div>
      )}
    </section>
  );
};
