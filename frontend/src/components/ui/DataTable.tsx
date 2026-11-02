import React from 'react';
import { ChevronUp, ChevronDown, ChevronsUpDown, Loader2 } from 'lucide-react';

export interface Column<T> {
  key: string;
  header: string;
  sortable?: boolean;
  align?: 'left' | 'center' | 'right';
  /** Mono, right-aligned numeric/ID cell per spec. */
  mono?: boolean;
  className?: string;
  /** Omit from the stacked mobile card. */
  hideOnMobile?: boolean;
  render?: (row: T, index: number) => React.ReactNode;
}

export type SortDirection = 'asc' | 'desc' | null;

export interface DataTableProps<T> {
  columns: Column<T>[];
  data: T[];
  keyField: keyof T | ((item: T) => string);
  /** Required: tables are announced by their caption (visually hidden). */
  caption: string;
  isLoading?: boolean;
  emptyMessage?: React.ReactNode;
  /** Makes rows activatable by click, Enter or Space. */
  onRowClick?: (row: T) => void;
  /** Accessible name for an activatable row, e.g. "Open case CR-2026-0891". */
  rowLabel?: (row: T) => string;
  sortColumn?: string;
  sortDirection?: SortDirection;
  onSort?: (columnKey: string) => void;
  /** Title line of the stacked card on screens below 768px. */
  mobileTitle?: (row: T) => React.ReactNode;
  /** Extra classes for a row (and its mobile card), e.g. to highlight a broken ledger entry. */
  rowClassName?: (row: T) => string | undefined;
  className?: string;
}

/**
 * Spec table: canvas header with label-caps, 48px rows, hover canvas, 1px
 * dividers. Below 768px each row becomes a stacked card.
 */
export function DataTable<T>({
  columns,
  data,
  keyField,
  caption,
  isLoading = false,
  emptyMessage = 'No records found.',
  onRowClick,
  rowLabel,
  sortColumn,
  sortDirection,
  onSort,
  mobileTitle,
  rowClassName,
  className = '',
}: DataTableProps<T>) {
  const getKey = (item: T, idx: number): string => {
    if (typeof keyField === 'function') return keyField(item);
    return String(item[keyField] ?? idx);
  };
  const cellValue = (col: Column<T>, row: T, index: number): React.ReactNode =>
    col.render ? col.render(row, index) : String((row as Record<string, unknown>)[col.key] ?? '');
  const alignClass = (col: Column<T>) =>
    col.align === 'right' || col.mono ? 'text-right' : col.align === 'center' ? 'text-center' : 'text-left';

  const activate = (row: T) => (e: React.KeyboardEvent) => {
    if (e.target !== e.currentTarget) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onRowClick?.(row);
    }
  };

  const status = isLoading ? (
    <div className="py-12 flex flex-col items-center gap-2 text-text-secondary" role="status">
      <Loader2 className="w-6 h-6 animate-spin text-teal" aria-hidden="true" />
      <span className="text-body-md">Loading…</span>
    </div>
  ) : data.length === 0 ? (
    <div className="py-12 px-4 text-center text-body-md text-text-secondary">{emptyMessage}</div>
  ) : null;

  return (
    <div className={`w-full bg-surface border border-border rounded-lg ${className}`}>
      {/* ≥768px: table */}
      <div className="hidden md:block overflow-x-auto">
        <table className="w-full border-collapse">
          <caption className="sr-only">{caption}</caption>
          <thead>
            <tr className="bg-canvas border-b border-border">
              {columns.map((col) => {
                const sorted = sortColumn === col.key && sortDirection;
                const ariaSort = !col.sortable ? undefined : sorted ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none';
                return (
                  <th key={col.key} scope="col" aria-sort={ariaSort} className={`h-10 px-4 text-label-caps text-text-secondary whitespace-nowrap ${alignClass(col)} ${col.className ?? ''}`}>
                    {col.sortable ? (
                      <button type="button" onClick={() => onSort?.(col.key)} className="inline-flex items-center gap-1 uppercase hover:text-navy rounded">
                        {col.header}
                        {sorted ? (
                          sortDirection === 'asc' ? (
                            <ChevronUp className="w-3.5 h-3.5 text-teal" aria-hidden="true" />
                          ) : (
                            <ChevronDown className="w-3.5 h-3.5 text-teal" aria-hidden="true" />
                          )
                        ) : (
                          <ChevronsUpDown className="w-3.5 h-3.5 text-text-secondary" aria-hidden="true" />
                        )}
                      </button>
                    ) : (
                      col.header
                    )}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {status ? (
              <tr>
                <td colSpan={columns.length}>{status}</td>
              </tr>
            ) : (
              data.map((row, index) => (
                <tr
                  key={getKey(row, index)}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  onKeyDown={onRowClick ? activate(row) : undefined}
                  tabIndex={onRowClick ? 0 : undefined}
                  aria-label={onRowClick && rowLabel ? rowLabel(row) : undefined}
                  className={`h-12 border-b border-border last:border-b-0 hover:bg-canvas ${onRowClick ? 'cursor-pointer focus:bg-canvas focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-teal' : ''} ${rowClassName?.(row) ?? ''}`}
                >
                  {columns.map((col) => (
                    <td key={col.key} className={`px-4 py-2 text-body-md text-text ${col.mono ? 'font-mono text-code-md' : ''} ${alignClass(col)} ${col.className ?? ''}`}>
                      {cellValue(col, row, index)}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* <768px: stacked cards */}
      <div className="md:hidden">
        <p className="sr-only">{caption}</p>
        {status ?? (
          <ul className="divide-y divide-border">
            {data.map((row, index) => {
              const fields = columns.filter((c) => !c.hideOnMobile);
              const body = (
                <>
                  {mobileTitle && <div className="text-body-md font-semibold text-navy mb-2">{mobileTitle(row)}</div>}
                  <dl className="grid grid-cols-[minmax(0,40%)_1fr] gap-x-3 gap-y-1.5">
                    {fields.map((col) => (
                      <React.Fragment key={col.key}>
                        <dt className="text-label-caps text-text-secondary pt-0.5">{col.header}</dt>
                        <dd className={`text-body-md text-text min-w-0 break-words ${col.mono ? 'font-mono text-code-md' : ''}`}>{cellValue(col, row, index)}</dd>
                      </React.Fragment>
                    ))}
                  </dl>
                </>
              );
              return (
                <li key={getKey(row, index)} className={rowClassName?.(row)}>
                  {onRowClick ? (
                    <div
                      role="button"
                      tabIndex={0}
                      aria-label={rowLabel?.(row)}
                      onClick={() => onRowClick(row)}
                      onKeyDown={activate(row)}
                      className="p-4 hover:bg-canvas cursor-pointer"
                    >
                      {body}
                    </div>
                  ) : (
                    <div className="p-4">{body}</div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
