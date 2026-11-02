import type { AuditEntry, CaseRecord, CaseStatus, SealedDocument, VerificationRecord } from '../types';
import type { DbData } from '../store/dbStore';
import { ApiError, getDb, latency, paginate } from './client';
import { canViewCase, requirePermission, visibleCases } from './access-control';

export const CASE_STATUS_LABELS: Record<CaseStatus, string> = {
  INVESTIGATION: 'Investigation',
  CHARGE_SHEET_FILED: 'Charge sheet filed',
  COURT_TRIAL: 'Court trial',
  CLOSED_DISPOSED: 'Closed (disposed)',
};

export interface CaseSummary extends CaseRecord {
  documentCount: number;
  verificationCount: number;
  alteredCount: number;
  lastActivityAt: string;
}

export function summarizeCase(db: DbData, c: CaseRecord): CaseSummary {
  const verifications = db.verifications.filter((v) => v.caseId === c.id);
  const lastActivityAt = db.audit.reduce(
    (latest, e) => (e.caseId === c.id && e.timestamp > latest ? e.timestamp : latest),
    c.createdAt
  );
  return {
    ...c,
    documentCount: db.documents.filter((d) => d.caseId === c.id).length,
    verificationCount: verifications.length,
    alteredCount: verifications.filter((v) => v.verdict === 'MATERIALLY_ALTERED').length,
    lastActivityAt,
  };
}

export type CaseSortKey = 'id' | 'firNumber' | 'station' | 'status' | 'documentCount' | 'lastActivityAt';

export interface ListCasesParams {
  search?: string;
  status?: CaseStatus | 'ALL';
  sortBy?: CaseSortKey;
  sortDir?: 'asc' | 'desc';
  page?: number;
  pageSize?: number;
}

export interface CaseListResult {
  items: CaseSummary[];
  total: number;
  page: number;
  pageCount: number;
  /** Counts per status among cases matching the search (before the status filter). */
  statusCounts: Record<CaseStatus | 'ALL', number>;
}

export async function listCases(params: ListCasesParams = {}): Promise<CaseListResult> {
  await latency();
  const user = requirePermission('cases');
  const db = await getDb();
  const { search = '', status = 'ALL', sortBy = 'lastActivityAt', sortDir = 'desc', page = 1, pageSize = 10 } = params;

  const q = search.trim().toLowerCase();
  const searched = visibleCases(db, user)
    .map((c) => summarizeCase(db, c))
    .filter((c) =>
      !q ||
      [c.id, c.firNumber, c.title, c.station, c.assignedOfficer, c.complainant].some((v) => v.toLowerCase().includes(q))
    );

  const statusCounts: CaseListResult['statusCounts'] = {
    ALL: searched.length,
    INVESTIGATION: 0,
    CHARGE_SHEET_FILED: 0,
    COURT_TRIAL: 0,
    CLOSED_DISPOSED: 0,
  };
  searched.forEach((c) => statusCounts[c.status]++);

  const filtered = status === 'ALL' ? searched : searched.filter((c) => c.status === status);
  const dir = sortDir === 'asc' ? 1 : -1;
  filtered.sort((a, b) => {
    const av = a[sortBy];
    const bv = b[sortBy];
    if (typeof av === 'number' && typeof bv === 'number') return (av - bv) * dir;
    return String(av).localeCompare(String(bv), 'en', { numeric: true }) * dir;
  });

  return { ...paginate(filtered, page, pageSize), statusCounts };
}

export interface CaseDetail {
  case: CaseSummary;
  documents: SealedDocument[];
  verifications: VerificationRecord[];
  activity: AuditEntry[];
}

export async function getCase(caseId: string): Promise<CaseDetail> {
  await latency();
  const user = requirePermission('cases');
  const db = await getDb();
  const c = db.cases.find((x) => x.id === caseId);
  if (!c) throw new ApiError(`Case ${caseId} was not found.`, 404);
  if (!canViewCase(db, user, c)) throw new ApiError(`You do not have access to case ${caseId}. Request access from the SHO.`, 403);
  return {
    case: summarizeCase(db, c),
    documents: db.documents.filter((d) => d.caseId === caseId).sort((a, b) => b.sealedAt.localeCompare(a.sealedAt)),
    verifications: db.verifications.filter((v) => v.caseId === caseId).sort((a, b) => b.verifiedAt.localeCompare(a.verifiedAt)),
    activity: db.audit.filter((e) => e.caseId === caseId).sort((a, b) => b.seq - a.seq),
  };
}

export interface CaseOption {
  id: string;
  firNumber: string;
  title: string;
}

/** Cases the current user can attach a new document to. */
export async function listUploadTargets(): Promise<CaseOption[]> {
  await latency();
  const user = requirePermission('upload');
  const db = await getDb();
  return visibleCases(db, user)
    .filter((c) => c.status !== 'CLOSED_DISPOSED')
    .map((c) => ({ id: c.id, firNumber: c.firNumber, title: c.title }));
}
