import React from 'react';
import { Link } from 'react-router-dom';
import type { AuditEntry, Role } from '../../types';
import { AUDIT_ACTION_LABELS } from '../../api/audit';
import { Badge, type BadgeVariant } from '../../components/ui/Badge';
import { canSeeAccessRequests, hasPermission } from '../../store/sessionStore';

/** Colour supports the text label; the label alone carries the meaning. */
export function actionVariant(entry: AuditEntry): BadgeVariant {
  if (entry.action === 'INQUIRY_FLAGGED') return 'altered';
  if (entry.action === 'VERIFICATION_EXECUTED') {
    if (entry.details.includes('MATERIALLY_ALTERED')) return 'altered';
    if (entry.details.includes('INCONCLUSIVE')) return 'inconclusive';
    if (entry.details.includes('EQUIVALENT')) return 'equivalent';
    return 'identical';
  }
  if (entry.action === 'INTEGRITY_CHECK') return entry.details.includes('FAILED') ? 'altered' : 'identical';
  if (entry.action === 'ACCESS_DENIED') return 'inconclusive';
  return 'neutral';
}

const VERDICT_WORDS: Array<[string, string]> = [
  ['MATERIALLY_ALTERED', 'materially altered'],
  ['INCONCLUSIVE', 'inconclusive'],
  ['EQUIVALENT', 'equivalent'],
  ['IDENTICAL', 'identical'],
];

/** The outcome in words, so colour is never the only signal. */
export function actionOutcome(entry: AuditEntry): string | null {
  if (entry.action === 'VERIFICATION_EXECUTED') return VERDICT_WORDS.find(([k]) => entry.details.includes(k))?.[1] ?? null;
  if (entry.action === 'INTEGRITY_CHECK') return entry.details.includes('FAILED') ? 'failed' : 'passed';
  return null;
}

export const ActionBadge: React.FC<{ entry: AuditEntry }> = ({ entry }) => {
  const outcome = actionOutcome(entry);
  return (
    <Badge variant={actionVariant(entry)} className="whitespace-nowrap">
      {AUDIT_ACTION_LABELS[entry.action]}
      {outcome && `: ${outcome}`}
    </Badge>
  );
};

/** Where an entry's target can be opened, for the current role. Null when there is no page or no access. */
export function targetHref(entry: AuditEntry, role: Role): string | null {
  const t = entry.target;
  if (t.startsWith('VER-') && hasPermission(role, 'view_verifications')) return `/verify/${t}`;
  if (t.startsWith('DOC-') && hasPermission(role, 'verify')) return `/verify?doc=${t}`;
  if (t.startsWith('CR-') && hasPermission(role, 'cases')) return `/cases/${t}`;
  if (t.startsWith('REQ-') && canSeeAccessRequests(role)) return '/access-requests';
  return null;
}

export const TargetCell: React.FC<{ entry: AuditEntry; role: Role }> = ({ entry, role }) => {
  const href = targetHref(entry, role);
  return (
    <span className="flex flex-col">
      {href ? (
        <Link to={href} onClick={(e) => e.stopPropagation()} className="font-mono text-code-md text-navy underline underline-offset-2 hover:text-teal whitespace-nowrap">
          {entry.target}
        </Link>
      ) : (
        <span className="font-mono text-code-md whitespace-nowrap">{entry.target}</span>
      )}
      {entry.caseId && entry.caseId !== entry.target && <span className="font-mono text-code-sm text-text-secondary whitespace-nowrap">{entry.caseId}</span>}
    </span>
  );
};
