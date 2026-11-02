import type { AuditEntry, SealedDocument, Verdict, VerificationRecord } from '../types';
import { istDayKey, toISTIso } from '../lib/format';
import { hasPermission } from '../store/sessionStore';
import { currentUser, getDb, latency } from './client';
import { requirePermission, visibleCases } from './access-control';
import { summarizeCase, type CaseSummary } from './cases';
import type { LedgerStatus } from './audit';

export type VerdictCounts = Record<Verdict, number>;

const emptyCounts = (): VerdictCounts => ({ IDENTICAL: 0, EQUIVALENT: 0, MATERIALLY_ALTERED: 0, INCONCLUSIVE: 0 });

export function countVerdicts(rows: VerificationRecord[]): VerdictCounts {
  const counts = emptyCounts();
  rows.forEach((v) => counts[v.verdict]++);
  return counts;
}

export interface DashboardSummary {
  totalDocuments: number;
  documentsLast7Days: number;
  sealedToday: number;
  verificationsToday: number;
  verdictsToday: VerdictCounts;
  /** Verdict breakdown for the last 30 days (shown when today has few checks). */
  verdictsLast30Days: VerdictCounts;
  alteredUnflagged: number;
  pendingAccessRequests: number;
  latestAltered: { verification: VerificationRecord; document: SealedDocument | null } | null;
  /** Cases visible to the user; empty for roles without case access. */
  assignedCases: CaseSummary[];
  recentActivity: AuditEntry[];
  recentVerifications: VerificationRecord[];
  ledger: LedgerStatus;
}

export async function getDashboardSummary(now: Date = new Date()): Promise<DashboardSummary> {
  await latency();
  const user = currentUser();
  const db = await getDb();
  const today = istDayKey(toISTIso(now));
  const weekAgo = now.getTime() - 7 * 86_400_000;
  const monthAgo = now.getTime() - 30 * 86_400_000;

  const verificationsToday = db.verifications.filter((v) => istDayKey(v.verifiedAt) === today);
  const altered = db.verifications
    .filter((v) => v.verdict === 'MATERIALLY_ALTERED')
    .sort((a, b) => b.verifiedAt.localeCompare(a.verifiedAt));
  const latest = altered[0];
  const head = db.audit[db.audit.length - 1];

  return {
    totalDocuments: db.documents.length,
    documentsLast7Days: db.documents.filter((d) => new Date(d.sealedAt).getTime() >= weekAgo).length,
    sealedToday: db.documents.filter((d) => istDayKey(d.sealedAt) === today).length,
    verificationsToday: verificationsToday.length,
    verdictsToday: countVerdicts(verificationsToday),
    verdictsLast30Days: countVerdicts(db.verifications.filter((v) => new Date(v.verifiedAt).getTime() >= monthAgo)),
    alteredUnflagged: altered.filter((v) => !v.flaggedForInquiry).length,
    pendingAccessRequests: hasPermission(user.role, 'decide_access')
      ? db.accessRequests.filter((r) => r.status === 'PENDING').length
      : db.accessRequests.filter((r) => r.status === 'PENDING' && r.requestedById === user.id).length,
    latestAltered: latest ? { verification: latest, document: db.documents.find((d) => d.id === latest.sealedDocumentId) ?? null } : null,
    assignedCases: visibleCases(db, user)
      .map((c) => summarizeCase(db, c))
      .sort((a, b) => b.lastActivityAt.localeCompare(a.lastActivityAt)),
    recentActivity: [...db.audit].sort((a, b) => b.seq - a.seq).slice(0, 5),
    recentVerifications: [...db.verifications].sort((a, b) => b.verifiedAt.localeCompare(a.verifiedAt)).slice(0, 5),
    ledger: { entryCount: db.audit.length, headHash: head.entryHash, headSeq: head.seq, lastCheck: db.settings.lastIntegrityCheck },
  };
}

export interface ReportsData {
  days: number;
  /** One row per IST calendar day, oldest first. */
  verdictsByDay: Array<{ day: string; counts: VerdictCounts; total: number }>;
  totals: VerdictCounts;
  sealsByStation: Array<{ station: string; count: number }>;
  verifications: VerificationRecord[];
}

export async function getReports(params: { days?: number; now?: Date } = {}): Promise<ReportsData> {
  await latency();
  requirePermission('reports');
  const db = await getDb();
  const days = params.days ?? 30;
  const now = params.now ?? new Date();

  const dayKeys: string[] = [];
  for (let i = days - 1; i >= 0; i--) dayKeys.push(istDayKey(toISTIso(new Date(now.getTime() - i * 86_400_000))));
  const first = dayKeys[0];

  const inRange = db.verifications.filter((v) => istDayKey(v.verifiedAt) >= first);
  const verdictsByDay = dayKeys.map((day) => {
    const counts = countVerdicts(inRange.filter((v) => istDayKey(v.verifiedAt) === day));
    return { day, counts, total: Object.values(counts).reduce((a, b) => a + b, 0) };
  });

  const stationCounts = new Map<string, number>();
  db.documents.forEach((d) => stationCounts.set(d.station, (stationCounts.get(d.station) ?? 0) + 1));

  return {
    days,
    verdictsByDay,
    totals: countVerdicts(inRange),
    sealsByStation: [...stationCounts.entries()].map(([station, count]) => ({ station, count })).sort((a, b) => b.count - a.count),
    verifications: inRange.sort((a, b) => b.verifiedAt.localeCompare(a.verifiedAt)),
  };
}
