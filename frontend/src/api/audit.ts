import type { AuditAction, AuditEntry, IntegrityCheckResult, Role } from '../types';
import { verifyChain } from '../lib/ledger';
import { toCsv } from '../lib/csv';
import { istDayKey, nowIST } from '../lib/format';
import { ApiError, appendLedger, commit, getDb, latency, paginate } from './client';
import { requirePermission } from './access-control';

export const AUDIT_ACTION_LABELS: Record<AuditAction, string> = {
  LEDGER_INITIALIZED: 'Ledger initialised',
  CASE_CREATED: 'Case created',
  DOCUMENT_SEALED: 'Document sealed',
  VERIFICATION_EXECUTED: 'Verification executed',
  INQUIRY_FLAGGED: 'Flagged for inquiry',
  CERTIFICATE_ISSUED: 'Certificate issued',
  ACCESS_REQUESTED: 'Access requested',
  ACCESS_APPROVED: 'Access approved',
  ACCESS_DENIED: 'Access denied',
  INTEGRITY_CHECK: 'Integrity check',
  AUDIT_EXPORTED: 'Audit exported',
  SETTINGS_UPDATED: 'Settings updated',
};

export const ROLE_LABELS: Record<Role | 'SYSTEM', string> = {
  IO: 'Investigating Officer',
  SHO: 'Station House Officer',
  COURT_CLERK: 'Court Clerk',
  FORENSIC_ANALYST: 'Forensic Analyst',
  AUDITOR: 'Auditor',
  SYSTEM: 'System',
};

export interface AuditFilters {
  search?: string;
  actions?: AuditAction[];
  roles?: Array<Role | 'SYSTEM'>;
  /** Inclusive IST calendar dates, YYYY-MM-DD. */
  from?: string;
  to?: string;
  station?: string;
}

function applyFilters(entries: AuditEntry[], f: AuditFilters): AuditEntry[] {
  const q = f.search?.trim().toLowerCase() ?? '';
  return entries.filter((e) => {
    if (f.actions?.length && !f.actions.includes(e.action)) return false;
    if (f.roles?.length && !f.roles.includes(e.role)) return false;
    if (f.station && e.station !== f.station) return false;
    const day = istDayKey(e.timestamp);
    if (f.from && day < f.from) return false;
    if (f.to && day > f.to) return false;
    if (q) {
      const hay = [String(e.seq), e.actor, e.target, e.details, e.caseId ?? '', e.entryHash, AUDIT_ACTION_LABELS[e.action]]
        .join(' ')
        .toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

export interface AuditListResult {
  items: AuditEntry[];
  total: number;
  page: number;
  pageCount: number;
  /** All stations appearing in the ledger, for the station filter. */
  stations: string[];
}

/** Newest first. */
export async function listAuditEntries(filters: AuditFilters & { page?: number; pageSize?: number } = {}): Promise<AuditListResult> {
  await latency();
  requirePermission('audit');
  const db = await getDb();
  const rows = applyFilters(db.audit, filters).sort((a, b) => b.seq - a.seq);
  return {
    ...paginate(rows, filters.page ?? 1, filters.pageSize ?? 15),
    stations: [...new Set(db.audit.map((e) => e.station))].sort(),
  };
}

export async function getAuditEntry(seq: number): Promise<AuditEntry> {
  await latency();
  requirePermission('audit');
  const db = await getDb();
  const entry = db.audit.find((e) => e.seq === seq);
  if (!entry) throw new ApiError(`Ledger entry #${seq} was not found.`, 404);
  return entry;
}

/** Most recent ledger entries, visible to every signed-in role (dashboard activity). */
export async function listRecentActivity(limit = 5): Promise<AuditEntry[]> {
  await latency();
  const db = await getDb();
  return [...db.audit].sort((a, b) => b.seq - a.seq).slice(0, limit);
}

export interface LedgerStatus {
  entryCount: number;
  headHash: string;
  headSeq: number;
  lastCheck: IntegrityCheckResult | null;
}

export async function getLedgerStatus(): Promise<LedgerStatus> {
  await latency();
  const db = await getDb();
  const head = db.audit[db.audit.length - 1];
  return { entryCount: db.audit.length, headHash: head.entryHash, headSeq: head.seq, lastCheck: db.settings.lastIntegrityCheck };
}

/** Recomputes every entry hash and link, records the result, and logs the check itself. */
export async function runIntegrityCheck(): Promise<IntegrityCheckResult> {
  await latency();
  const user = requirePermission('audit');
  const db = await getDb();
  const outcome = await verifyChain(db.audit);
  const result: IntegrityCheckResult = { ...outcome, checkedAt: nowIST() };

  await appendLedger(
    [
      {
        timestamp: result.checkedAt,
        action: 'INTEGRITY_CHECK',
        target: 'LEDGER',
        details: result.ok
          ? `Chain integrity check passed: ${result.entriesChecked} entries verified.`
          : `Chain integrity check FAILED at entry #${result.brokenAtSeq}: ${result.reason}.`,
        station: user.station,
        caseId: null,
      },
    ],
    (data) => ({ ...data, settings: { ...data.settings, lastIntegrityCheck: result } })
  );
  return result;
}

const CSV_COLUMNS = [
  { header: 'seq', value: (e: AuditEntry) => e.seq },
  { header: 'timestamp', value: (e: AuditEntry) => e.timestamp },
  { header: 'actor', value: (e: AuditEntry) => e.actor },
  { header: 'role', value: (e: AuditEntry) => e.role },
  { header: 'action', value: (e: AuditEntry) => e.action },
  { header: 'target', value: (e: AuditEntry) => e.target },
  { header: 'case_id', value: (e: AuditEntry) => e.caseId },
  { header: 'station', value: (e: AuditEntry) => e.station },
  { header: 'device', value: (e: AuditEntry) => e.device },
  { header: 'details', value: (e: AuditEntry) => e.details },
  { header: 'prev_hash', value: (e: AuditEntry) => e.prevHash },
  { header: 'entry_hash', value: (e: AuditEntry) => e.entryHash },
];

/** Builds a CSV of the filtered entries (oldest first) and logs the export. */
export async function exportAuditCsv(filters: AuditFilters = {}): Promise<{ fileName: string; csv: string; count: number }> {
  await latency();
  const user = requirePermission('export');
  const db = await getDb();
  const rows = applyFilters(db.audit, filters).sort((a, b) => a.seq - b.seq);
  const csv = toCsv(rows, CSV_COLUMNS);
  const active = [
    filters.search && `search "${filters.search}"`,
    filters.actions?.length && `actions ${filters.actions.join('/')}`,
    filters.roles?.length && `roles ${filters.roles.join('/')}`,
    filters.station && `station ${filters.station}`,
    (filters.from || filters.to) && `dates ${filters.from ?? '…'} to ${filters.to ?? '…'}`,
  ].filter(Boolean);
  await appendLedger([
    {
      action: 'AUDIT_EXPORTED',
      target: 'LEDGER',
      details: `Exported ${rows.length} audit entries as CSV (${active.length ? `filtered: ${active.join('; ')}` : 'all entries'}).`,
      station: user.station,
      caseId: null,
    },
  ]);
  return { fileName: `pramaan-audit-${istDayKey(nowIST())}.csv`, csv, count: rows.length };
}

/** Clears the stored integrity result (used after resets). */
export function clearIntegrityResult(): void {
  commit((d) => ({ ...d, settings: { ...d.settings, lastIntegrityCheck: null } }));
}
