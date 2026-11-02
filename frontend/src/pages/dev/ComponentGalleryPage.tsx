import React, { useState } from 'react';
import { Plus, Trash2, Settings } from 'lucide-react';
import { PageHeader } from '../../components/domain/PageHeader';
import { Button } from '../../components/ui/Button';
import { IconButton } from '../../components/ui/IconButton';
import { Input } from '../../components/ui/Input';
import { Select } from '../../components/ui/Select';
import { Textarea } from '../../components/ui/Textarea';
import { Checkbox } from '../../components/ui/Checkbox';
import { Field } from '../../components/ui/Field';
import { Badge } from '../../components/ui/Badge';
import { Card } from '../../components/ui/Card';
import { DataTable, type Column } from '../../components/ui/DataTable';
import { Pagination } from '../../components/ui/Pagination';
import { Tabs } from '../../components/ui/Tabs';
import { Drawer } from '../../components/ui/Drawer';
import { Modal } from '../../components/ui/Modal';
import { toast } from '../../components/ui/Toast';
import { Tooltip } from '../../components/ui/Tooltip';
import { Skeleton } from '../../components/ui/Skeleton';
import { EmptyState } from '../../components/ui/EmptyState';
import { ErrorState } from '../../components/ui/ErrorState';
import { FileDropzone } from '../../components/ui/FileDropzone';
import { Avatar } from '../../components/ui/Avatar';
import { VerdictBadge } from '../../components/domain/VerdictBadge';
import { VerdictBanner } from '../../components/domain/VerdictBanner';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { Stepper } from '../../components/domain/Stepper';
import { StatCard } from '../../components/domain/StatCard';
import { LedgerIntegrityWidget } from '../../components/domain/LedgerIntegrityWidget';
import { VERDICT_ORDER } from '../../components/domain/verdictMeta';
import type { Verdict } from '../../types';

// Dev-only sample values; nothing here is shown in production builds.
const SAMPLE_HASH = 'a3f1c2d4e5b60718293a4b5c6d7e8f90112233445566778899aabbccddeeff00';
const SAMPLE_HASH_2 = '0f1e2d3c4b5a69788796a5b4c3d2e1f00ffeeddccbbaa99887766554433221100';
const NOW = new Date().toISOString();

interface Row {
  id: string;
  name: string;
  count: number;
}
const ROWS: Row[] = [
  { id: 'R-1', name: 'Alpha', count: 3 },
  { id: 'R-2', name: 'Bravo', count: 12 },
  { id: 'R-3', name: 'Charlie', count: 7 },
];

const Section: React.FC<{ title: string; children: React.ReactNode }> = ({ title, children }) => (
  <section aria-labelledby={`g-${title}`} className="bg-surface border border-border rounded-lg p-4 sm:p-6 space-y-4">
    <h2 id={`g-${title}`} className="text-headline-md text-navy">
      {title}
    </h2>
    {children}
  </section>
);

const Label: React.FC<{ children: React.ReactNode }> = ({ children }) => <h3 className="text-label-caps text-text-secondary">{children}</h3>;

const BANNER_SAMPLES: Record<Verdict, string> = {
  IDENTICAL: 'SHA-256 digests match. All 545 bytes are identical to the sealed original.',
  EQUIVALENT: 'The files are not byte-identical, but all 10 fields match after normalization.',
  MATERIALLY_ALTERED: '1 field differs from the sealed original, including 1 critical field. Incident date & time: Date shifted +2 days.',
  INCONCLUSIVE: 'The SHA-256 digests differ, but structured fields could not be extracted from the submitted file.',
};

export const ComponentGalleryPage: React.FC = () => {
  const [tab, setTab] = useState('one');
  const [underline, setUnderline] = useState('a');
  const [modal, setModal] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [page, setPage] = useState(2);
  const [sort, setSort] = useState<{ col: string; dir: 'asc' | 'desc' }>({ col: 'name', dir: 'asc' });
  const columns: Column<Row>[] = [
    { key: 'id', header: 'ID', render: (r) => <span className="font-mono">{r.id}</span> },
    { key: 'name', header: 'Name', sortable: true },
    { key: 'count', header: 'Count', sortable: true, mono: true },
  ];
  const sorted = [...ROWS].sort((a, b) => {
    const k = sort.col as keyof Row;
    return (a[k] > b[k] ? 1 : -1) * (sort.dir === 'asc' ? 1 : -1);
  });

  return (
    <>
      <PageHeader title="Component gallery" description="Development build only. Every primitive and domain component in each of its states." />
      <div className="space-y-6">
        <Section title="Buttons">
          <Label>Variants</Label>
          <div className="flex flex-wrap gap-2">
            <Button>Primary</Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="ghost">Ghost</Button>
            <Button variant="destructive">Destructive</Button>
            <Button variant="teal">Teal</Button>
          </div>
          <Label>Sizes, icons, loading, disabled</Label>
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm">Small</Button>
            <Button size="lg">Large</Button>
            <Button leftIcon={<Plus className="w-4 h-4" aria-hidden="true" />}>With icon</Button>
            <Button isLoading>Loading</Button>
            <Button disabled>Disabled</Button>
            <IconButton aria-label="Settings" icon={<Settings className="w-4 h-4" aria-hidden="true" />} />
            <IconButton aria-label="Delete" variant="destructive" icon={<Trash2 className="w-4 h-4" aria-hidden="true" />} />
            <IconButton aria-label="Loading" isLoading icon={<Settings className="w-4 h-4" aria-hidden="true" />} />
          </div>
        </Section>

        <Section title="Form fields">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Field label="Default" helpText="Help text sits under the input.">
              <Input placeholder="Type here" />
            </Field>
            <Field label="With error" error="This field is required." required>
              <Input defaultValue="bad value" />
            </Field>
            <Field label="Disabled">
              <Input disabled defaultValue="Read only" />
            </Field>
            <Field label="Select">
              <Select options={[{ value: 'a', label: 'Option A' }, { value: 'b', label: 'Option B' }]} />
            </Field>
            <Field label="Select with error" error="Choose an option.">
              <Select options={[{ value: '', label: 'Choose…' }]} />
            </Field>
            <Field label="Textarea" helpText="Resizable vertically.">
              <Textarea placeholder="Notes" />
            </Field>
          </div>
          <div className="flex flex-wrap gap-6">
            <Checkbox label="Unchecked" />
            <Checkbox label="Checked" defaultChecked />
            <Checkbox label="With description" description="Secondary explanation." />
            <Checkbox label="Disabled" disabled />
          </div>
        </Section>

        <Section title="Badges and avatars">
          <div className="flex flex-wrap gap-2 items-center">
            {(['neutral', 'primary', 'identical', 'equivalent', 'altered', 'inconclusive', 'outline'] as const).map((v) => (
              <Badge key={v} variant={v} withDot>
                {v}
              </Badge>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            {VERDICT_ORDER.map((v) => (
              <VerdictBadge key={v} verdict={v} />
            ))}
          </div>
          <div className="flex gap-2 items-center">
            <Avatar name="Insp. K. Rao" size="sm" />
            <Avatar name="A. Mehta" />
            <Avatar name="SHO M. Patel" size="lg" />
          </div>
        </Section>

        <Section title="Cards and stat cards">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Card tier={1}>Tier 1: border only</Card>
            <Card tier={2}>Tier 2: border + subtle shadow</Card>
            <Card tier={3}>Tier 3: overlay shadow</Card>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <StatCard label="Default" value="128" detail="Detail line" />
            <StatCard label="Altered tone" value="3" tone="altered" detail="Needs attention" />
            <StatCard label="As link" value="25" to="/dashboard" detail="Opens the dashboard" />
          </div>
        </Section>

        <Section title="Hash display">
          <Label>Full</Label>
          <HashDisplay hash={SAMPLE_HASH} />
          <Label>Compact (hover or focus the copy button for the full value)</Label>
          <HashDisplay hash={SAMPLE_HASH} compact />
        </Section>

        <Section title="Stepper">
          <Stepper steps={[{ label: 'Select file' }, { label: 'Review fields' }, { label: 'Seal' }, { label: 'Receipt' }]} current={0} />
          <Stepper steps={[{ label: 'Select file' }, { label: 'Review fields' }, { label: 'Seal' }, { label: 'Receipt' }]} current={2} />
          <Stepper steps={[{ label: 'Select file' }, { label: 'Review fields' }, { label: 'Seal' }, { label: 'Receipt' }]} current={3} allComplete />
        </Section>

        <Section title="Verdict banners">
          {VERDICT_ORDER.map((v) => (
            <VerdictBanner
              key={v}
              verdict={v}
              headingLevel={3}
              summary={BANNER_SAMPLES[v]}
              sealedFileName="FIR_214_2026_original.txt"
              submittedFileName={v === 'INCONCLUSIVE' ? 'scan.pdf' : 'FIR_214_2026_copy.txt'}
              sealedHash={SAMPLE_HASH}
              submittedHash={v === 'IDENTICAL' ? SAMPLE_HASH : SAMPLE_HASH_2}
              ledgerSeq={42}
              firstDiffOffset={v === 'IDENTICAL' ? null : 71}
            />
          ))}
        </Section>

        <Section title="Ledger integrity widget">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <LedgerIntegrityWidget headingLevel={3} entryCount={53} headHash={SAMPLE_HASH} headSeq={53} lastCheck={null} onRunCheck={() => toast.info('Would run the check')} />
            <LedgerIntegrityWidget headingLevel={3} entryCount={53} headHash={SAMPLE_HASH} headSeq={53} lastCheck={{ ok: true, checkedAt: NOW, entriesChecked: 53, headHash: SAMPLE_HASH, brokenAtSeq: null, reason: null }} />
            <LedgerIntegrityWidget
              headingLevel={3}
              entryCount={53}
              headHash={SAMPLE_HASH}
              headSeq={53}
              checking
              onRunCheck={() => undefined}
              lastCheck={{ ok: false, checkedAt: NOW, entriesChecked: 31, headHash: SAMPLE_HASH, brokenAtSeq: 31, reason: 'Stored entry hash does not match its contents' }}
            />
          </div>
        </Section>

        <Section title="Data table and pagination">
          <DataTable caption="Sample rows" columns={columns} data={sorted} keyField="id" sortColumn={sort.col} sortDirection={sort.dir} onSort={(c) => setSort((s) => ({ col: c, dir: s.col === c && s.dir === 'asc' ? 'desc' : 'asc' }))} onRowClick={(r) => toast.info(`Activated ${r.id}`)} rowLabel={(r) => `Activate ${r.id}`} mobileTitle={(r) => r.name} />
          <DataTable caption="Loading" columns={columns} data={[]} keyField="id" isLoading />
          <DataTable caption="Empty" columns={columns} data={[]} keyField="id" emptyMessage="Nothing here yet." />
          <Pagination currentPage={page} totalPages={8} totalItems={75} pageSize={10} onPageChange={setPage} className="border border-border rounded-lg" />
        </Section>

        <Section title="Tabs">
          <Tabs tabs={[{ id: 'one', label: 'One' }, { id: 'two', label: 'Two', badge: <Badge>4</Badge> }, { id: 'three', label: 'Disabled', disabled: true }]} activeTab={tab} onChange={setTab} />
          <Tabs variant="underline" tabs={[{ id: 'a', label: 'All' }, { id: 'b', label: 'Changed only' }]} activeTab={underline} onChange={setUnderline} />
        </Section>

        <Section title="Overlays and feedback">
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => setModal(true)}>Open modal</Button>
            <Button variant="secondary" onClick={() => setDrawer(true)}>
              Open drawer
            </Button>
            <Button variant="secondary" onClick={() => toast.success('Saved.', 'Success')}>
              Success toast
            </Button>
            <Button variant="secondary" onClick={() => toast.error('Something failed.', 'Error')}>
              Error toast
            </Button>
            <Button variant="secondary" onClick={() => toast.warning('Check this.', 'Warning')}>
              Warning toast
            </Button>
            <Tooltip content="Tooltip on hover and focus">
              <Button variant="ghost">Tooltip trigger</Button>
            </Tooltip>
          </div>
          <Modal isOpen={modal} onClose={() => setModal(false)} title="Modal title" subtitle="Focus is trapped; Esc closes." footer={<Button onClick={() => setModal(false)}>Done</Button>}>
            <Field label="Field inside modal">
              <Input />
            </Field>
          </Modal>
          <Drawer isOpen={drawer} onClose={() => setDrawer(false)} title="Drawer title" subtitle="Right-hand panel">
            <p className="text-body-md">Drawer content.</p>
          </Drawer>
        </Section>

        <Section title="Loading, empty and error states">
          <div className="space-y-2">
            <Skeleton variant="text" width="60%" />
            <Skeleton height={48} />
            <Skeleton variant="circular" width={36} height={36} />
          </div>
          <EmptyState title="No documents" description="Seal a document to see it here." action={<Button size="sm">Upload</Button>} />
          <ErrorState title="Could not load" message="The request failed." onRetry={() => toast.info('Retry')} />
        </Section>

        <Section title="File dropzone">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <FileDropzone label="Idle" onFileSelect={(f) => toast.info(f.name)} />
            <FileDropzone label="Hashing" onFileSelect={() => undefined} progress={0.42} currentFile={{ name: 'big_scan.pdf', size: 31_457_280, type: 'application/pdf' }} />
            <FileDropzone label="Done" onFileSelect={() => undefined} progress={1} currentFile={{ name: 'FIR_214_2026_original.txt', size: 545, type: 'text/plain' }} />
            <FileDropzone label="Error" onFileSelect={() => undefined} error="The file could not be read." />
          </div>
        </Section>
      </div>
    </>
  );
};
