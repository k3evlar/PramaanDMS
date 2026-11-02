import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { FolderPlus } from 'lucide-react';
import { createCase, listCases, ROLE_LABELS, type LiveCase } from '../../api/live';
import { BACKEND_ROLE } from '../../api/http';
import { useSession } from '../../api/session';
import { errorMessage, useApi } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { ErrorState } from '../../components/ui/ErrorState';
import { Button } from '../../components/ui/Button';
import { Field } from '../../components/ui/Field';
import { Input } from '../../components/ui/Input';
import { toast } from '../../components/ui/Toast';

/** Cases from the backend: only those the signed-in user is a member of. */
export const LiveCasesPage: React.FC = () => {
  const { user } = useSession();
  const navigate = useNavigate();
  const { data, loading, error, reload } = useApi(() => listCases(), []);
  const canCreate = BACKEND_ROLE[user.role] === 'IO';

  const columns: Column<LiveCase>[] = [
    {
      key: 'case_number',
      header: 'Case',
      render: (c) => <span className="font-mono font-medium text-navy whitespace-nowrap">{c.case_number}</span>,
    },
    { key: 'title', header: 'Matter' },
    { key: 'your_role', header: 'Your role', render: (c) => ROLE_LABELS[c.your_role] ?? c.your_role },
    {
      key: 'created_at',
      header: 'Created',
      render: (c) => (
        <time dateTime={c.created_at} className="font-mono text-code-md whitespace-nowrap">
          {formatDateTimeIST(c.created_at)}
        </time>
      ),
    },
  ];

  return (
    <>
      <PageHeader title="Cases" description="Cases you are a member of. A case is visible only to its members." />
      {canCreate && <NewCaseForm onCreated={(c) => navigate(`/cases/${c.id}`)} />}
      {error ? (
        <ErrorState title="Could not load cases" message={errorMessage(error)} onRetry={reload} />
      ) : (
        <DataTable
          caption="Your cases"
          columns={columns}
          data={data ?? []}
          keyField="id"
          isLoading={loading}
          onRowClick={(c) => navigate(`/cases/${c.id}`)}
          rowLabel={(c) => `Open case ${c.case_number}`}
          mobileTitle={(c) => <span className="font-mono">{c.case_number}</span>}
          emptyMessage={
            canCreate
              ? 'You are not in any case yet. Create one above.'
              : 'You are not in any case yet. An Investigating Officer can add you to a case.'
          }
        />
      )}
    </>
  );
};

const NewCaseForm: React.FC<{ onCreated: (c: LiveCase) => void }> = ({ onCreated }) => {
  const [title, setTitle] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) {
      setProblem('Enter a short title for the case.');
      return;
    }
    setBusy(true);
    setProblem(null);
    try {
      const c = await createCase(title.trim());
      toast.success(`Case ${c.case_number} created. You are its Investigating Officer.`, 'Case created');
      onCreated(c);
    } catch (err) {
      setProblem(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate aria-label="Create a case" className="bg-surface border border-border rounded-lg p-4 mb-6 flex flex-col sm:flex-row sm:items-end gap-3">
      <Field label="New case title" error={problem ?? undefined} helpText="The case number is made by the server." className="flex-1">
        <Input value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} placeholder="Theft of a mobile phone, Hill Road" />
      </Field>
      <Button type="submit" isLoading={busy} leftIcon={<FolderPlus className="w-4 h-4" aria-hidden="true" />}>
        Create case
      </Button>
    </form>
  );
};
