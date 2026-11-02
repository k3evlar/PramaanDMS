import React, { useMemo, useState } from 'react';
import { CheckCircle2, Equal, OctagonAlert, Plus, Minus, ShieldAlert, type LucideIcon } from 'lucide-react';
import type { FieldComparison, FieldStatus } from '../../types';
import { inlineSegments } from '../../lib/diff';
import { DataTable, type Column } from '../ui/DataTable';
import { Tabs } from '../ui/Tabs';

const STATUS_META: Record<FieldStatus, { label: string; icon: LucideIcon; cls: string; iconCls: string }> = {
  MATCH: { label: 'Match', icon: CheckCircle2, cls: 'bg-identical-bg text-identical-text border-identical/40', iconCls: 'text-identical' },
  NORMALIZED: { label: 'Normalized', icon: Equal, cls: 'bg-equivalent-bg text-equivalent-text border-equivalent/40', iconCls: 'text-equivalent' },
  CHANGED: { label: 'Changed', icon: OctagonAlert, cls: 'bg-altered-bg text-altered-text border-altered/40', iconCls: 'text-altered' },
  ADDED: { label: 'Added', icon: Plus, cls: 'bg-altered-bg text-altered-text border-altered/40', iconCls: 'text-altered' },
  REMOVED: { label: 'Removed', icon: Minus, cls: 'bg-altered-bg text-altered-text border-altered/40', iconCls: 'text-altered' },
};

export const FieldStatusChip: React.FC<{ status: FieldStatus }> = ({ status }) => {
  const meta = STATUS_META[status];
  const Icon = meta.icon;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[12px] leading-4 font-semibold whitespace-nowrap ${meta.cls}`}>
      <Icon className={`w-3 h-3 shrink-0 ${meta.iconCls}`} strokeWidth={2.5} aria-hidden="true" />
      {meta.label}
    </span>
  );
};

export const isMaterialChange = (f: FieldComparison) => f.status === 'CHANGED' || f.status === 'ADDED' || f.status === 'REMOVED';

/** Original and submitted values with the changed characters marked. */
function ValueCell({ field, side }: { field: FieldComparison; side: 'original' | 'submitted' }) {
  const value = side === 'original' ? field.original : field.submitted;
  if (value === null) return <span className="text-text-secondary italic">Not present</span>;
  if (field.status === 'CHANGED' && field.original !== null && field.submitted !== null) {
    const seg = inlineSegments(field.original, field.submitted);
    const parts = side === 'original' ? seg.left : seg.right;
    return (
      <span className="break-words">
        {parts.map((p, i) =>
          !p.changed ? (
            <React.Fragment key={i}>{p.text}</React.Fragment>
          ) : side === 'original' ? (
            <del key={i} className="bg-altered-bg text-altered-text line-through decoration-altered decoration-2 rounded-sm">
              <span className="sr-only">[removed: </span>
              {p.text}
              <span className="sr-only">]</span>
            </del>
          ) : (
            <ins key={i} className="bg-identical-bg text-identical-text underline decoration-identical decoration-2 underline-offset-2 rounded-sm">
              <span className="sr-only">[added: </span>
              {p.text}
              <span className="sr-only">]</span>
            </ins>
          )
        )}
      </span>
    );
  }
  if (field.status === 'REMOVED' || field.status === 'ADDED') {
    return <span className={field.status === 'ADDED' ? 'bg-identical-bg text-identical-text underline decoration-identical' : 'bg-altered-bg text-altered-text line-through decoration-altered'}>{value}</span>;
  }
  return <span className="break-words">{value}</span>;
}

type Filter = 'all' | 'changed' | 'critical';

export interface FieldMatrixProps {
  fields: FieldComparison[];
  className?: string;
}

/** Field-level verification matrix with "All / Changed only / Critical" filters. */
export const FieldMatrix: React.FC<FieldMatrixProps> = ({ fields, className = '' }) => {
  const [filter, setFilter] = useState<Filter>('all');
  const counts = useMemo(
    () => ({ all: fields.length, changed: fields.filter(isMaterialChange).length, critical: fields.filter((f) => f.critical).length }),
    [fields]
  );
  const shown = filter === 'all' ? fields : filter === 'changed' ? fields.filter(isMaterialChange) : fields.filter((f) => f.critical);

  const columns: Column<FieldComparison>[] = [
    {
      key: 'field',
      header: 'Field',
      render: (f) => (
        <span className="flex flex-col gap-0.5">
          <span className="font-semibold text-text">{f.label}</span>
          <span className="text-code-sm text-text-secondary font-mono">{f.key}</span>
          {f.critical && (
            <span className="inline-flex items-center gap-1 text-body-sm font-semibold text-altered-text">
              <ShieldAlert className="w-3.5 h-3.5 text-altered" aria-hidden="true" /> Critical
            </span>
          )}
        </span>
      ),
    },
    { key: 'original', header: 'Original', className: 'max-w-xs', render: (f) => <ValueCell field={f} side="original" /> },
    { key: 'submitted', header: 'Submitted', className: 'max-w-xs', render: (f) => <ValueCell field={f} side="submitted" /> },
    {
      key: 'delta',
      header: 'Delta',
      render: (f) => <span className={isMaterialChange(f) ? 'font-semibold text-altered-text' : 'text-text-secondary'}>{f.delta}</span>,
    },
    { key: 'status', header: 'Status', render: (f) => <FieldStatusChip status={f.status} /> },
  ];

  const tabs = [
    { id: 'all', label: `All (${counts.all})` },
    { id: 'changed', label: `Changed only (${counts.changed})` },
    { id: 'critical', label: `Critical (${counts.critical})` },
  ];

  return (
    <div className={className}>
      <Tabs tabs={tabs} activeTab={filter} onChange={(id) => setFilter(id as Filter)} aria-label="Filter fields" className="mb-3 no-print" />
      <div role="tabpanel" id={`panel-${filter}`} aria-labelledby={`tab-${filter}`}>
        <DataTable
          columns={columns}
          data={shown}
          keyField="key"
          caption={`Field-level verification: ${tabs.find((t) => t.id === filter)?.label}`}
          mobileTitle={(f) => f.label}
          emptyMessage={filter === 'changed' ? 'No field differs from the sealed original.' : 'No fields in this view.'}
        />
      </div>
    </div>
  );
};
