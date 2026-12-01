import React from 'react';
import { ErrorState } from '../../components/ui/ErrorState';
import { Skeleton } from '../../components/ui/Skeleton';
import { errorMessage, type ApiState } from '../../api/useApi';

/** A titled box on a screen. */
export const Panel: React.FC<{ id: string; title: string; hint?: React.ReactNode; actions?: React.ReactNode; children: React.ReactNode; className?: string }> = ({
  id,
  title,
  hint,
  actions,
  children,
  className = '',
}) => (
  <section aria-labelledby={id} className={`bg-surface border border-border rounded-lg p-4 mb-6 min-w-0 ${className}`}>
    <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
      <h2 id={id} className="text-headline-md text-navy">{title}</h2>
      {actions}
    </div>
    {hint && <p className="text-body-sm text-text-secondary mb-3">{hint}</p>}
    {children}
  </section>
);

/** The three states of a loaded list: loading, failed (with retry) and empty, then the content. */
export function Async<T>({ state, empty, children, label, isEmpty }: {
  state: ApiState<T>;
  /** Plain-English line shown when the list is empty. */
  empty: string;
  /** Name for the error box, for example "the cases". */
  label: string;
  /** For data that is an object holding the list: true when there is nothing to show. */
  isEmpty?: (data: NonNullable<T>) => boolean;
  children: (data: NonNullable<T>) => React.ReactNode;
}): React.ReactElement {
  if (state.error) {
    return <ErrorState title={`Could not load ${label}`} message={errorMessage(state.error)} onRetry={state.reload} />;
  }
  if (state.loading && state.data === undefined) {
    return <div aria-busy="true" aria-label={`Loading ${label}`}><Skeleton height={48} /></div>;
  }
  const data = state.data as NonNullable<T> | undefined;
  if (data === undefined || data === null || (Array.isArray(data) && data.length === 0) || (isEmpty?.(data) ?? false)) {
    return <p className="text-body-md text-text-secondary">{empty}</p>;
  }
  return <>{children(data)}</>;
}
