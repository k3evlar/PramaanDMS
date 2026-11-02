import React from 'react';
import { Link } from 'react-router-dom';
import type { LucideIcon } from 'lucide-react';

export interface StatCardProps {
  label: string;
  value: React.ReactNode;
  detail?: React.ReactNode;
  icon?: LucideIcon;
  tone?: 'default' | 'altered' | 'inconclusive';
  /** Makes the whole card a link. */
  to?: string;
  className?: string;
}

export const StatCard: React.FC<StatCardProps> = ({ label, value, detail, icon: Icon, tone = 'default', to, className = '' }) => {
  const accent = tone === 'altered' ? 'text-altered' : tone === 'inconclusive' ? 'text-inconclusive' : 'text-teal';
  const body = (
    <>
      <span className="flex items-center justify-between gap-2">
        <span className="text-label-caps text-text-secondary">{label}</span>
        {Icon && <Icon className={`w-4 h-4 ${accent}`} aria-hidden="true" />}
      </span>
      <span className="block mt-2 text-display text-navy font-mono tabular-nums">{value}</span>
      {detail && <span className="block mt-1 text-body-sm text-text-secondary">{detail}</span>}
    </>
  );
  const base = `block bg-surface border rounded-lg p-4 ${tone === 'altered' ? 'border-altered/40' : 'border-border'} ${className}`;
  return to ? (
    <Link to={to} className={`${base} hover:border-teal`}>
      {body}
    </Link>
  ) : (
    <div className={base}>{body}</div>
  );
};
