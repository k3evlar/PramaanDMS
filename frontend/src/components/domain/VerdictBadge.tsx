import React from 'react';
import type { Verdict } from '../../types';
import { VERDICT_META } from './verdictMeta';

export interface VerdictBadgeProps {
  verdict: Verdict;
  className?: string;
}

/** Spec status badge: 6px radius, 4px 8px padding, 12px icon, Inter 12px/600. Icon + text, never colour alone. */
export const VerdictBadge: React.FC<VerdictBadgeProps> = ({ verdict, className = '' }) => {
  const meta = VERDICT_META[verdict];
  const Icon = meta.icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[12px] leading-4 font-semibold whitespace-nowrap ${meta.bg} ${meta.text} ${meta.borderSoft} ${className}`}
    >
      <Icon className={`w-3 h-3 shrink-0 ${meta.solid}`} strokeWidth={2.5} aria-hidden="true" />
      {meta.label}
    </span>
  );
};
