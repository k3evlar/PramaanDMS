/**
 * Calls to the FastAPI backend for the Phase 26 screens (live mode): reports, the dashboard reads,
 * approvals, accounts, the custody log and the transparency log, and own sessions.
 * Shapes follow app/reports/api.py, app/access/approvals_api.py, app/access/admin_api.py,
 * app/custody/api.py, app/ledger/api.py and app/auth/api.py.
 */
import { http, httpFile } from './http';
import type { BackendRole } from './live';

// ---- reports (Phase 26) -----------------------------------------------------------------

export type ReportKind = 'forensic' | 'section63';

export interface ReportItem {
  report_id: string;
  kind: ReportKind;
  document_id: string;
  version_no: number;
  verification_id: string | null;
  pdf_sha256: string;
  generated_by: string;
  generated_at: string;
  key: { name: string; version: number };
  document_title?: string;
  doc_type?: string;
  case_number?: string;
}

export interface ReportCheck {
  report_id: string;
  ok: boolean;
  pdf_hash_ok: boolean;
  signature_ok: boolean;
  key: { name: string; version: number };
  recomputed_pdf_sha256: string | null;
  reasons: string[];
}

export const KIND_LABELS: Record<ReportKind, string> = {
  forensic: 'Forensic report',
  section63: 'Section 63 draft',
};

export const makeForensicReport = (verificationId: string) =>
  http<ReportItem>(`/verifications/${verificationId}/report`, { method: 'POST' });
export const makeSection63Draft = (documentId: string, versionNo: number) =>
  http<ReportItem>(`/documents/${documentId}/versions/${versionNo}/section-63-draft`, { method: 'POST' });
export const listReports = () => http<ReportItem[]>('/reports');
export const listDocumentReports = (documentId: string) => http<ReportItem[]>(`/documents/${documentId}/reports`);
export const verifyReport = (reportId: string) => http<ReportCheck>(`/reports/${reportId}/verify`);

/** Fetches the PDF and hands it to the browser as a download. */
export async function downloadReport(reportId: string): Promise<string> {
  const { blob, name } = await httpFile(`/reports/${reportId}/download`);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  return name;
}

// ---- dashboard reads (D204): only the caller's own cases --------------------------------

export interface RecentDocument {
  document_id: string;
  case_id: string;
  case_number: string;
  title: string;
  doc_type: string;
  version_no: number;
  uploaded_by: string;
  uploaded_at: string;
}

export interface RecentCheck {
  verification_id: string;
  document_id: string;
  case_id: string;
  case_number: string;
  title: string;
  version_no: number;
  created_by: string;
  created_at: string;
  verdict: string | null;
  severity: string | null;
}

export interface OpenQrRequest {
  id: string;
  document_id: string;
  case_number: string;
  title: string;
  version_no: number;
  requested_by: string;
  reason: string;
  requested_at: string;
  status: 'open';
}

export const listRecentDocuments = (limit = 10) => http<RecentDocument[]>(`/documents?limit=${limit}`);
export const listRecentChecks = (limit = 10, verdict?: string) =>
  http<RecentCheck[]>(`/verifications?limit=${limit}${verdict ? `&verdict=${encodeURIComponent(verdict)}` : ''}`);
export const listOpenQrRequests = () => http<OpenQrRequest[]>('/qr-copy-requests');

// ---- two-person approvals ----------------------------------------------------------------

export type ApprovalStatus = 'pending' | 'approved' | 'rejected' | 'cancelled' | 'done' | 'expired';

export interface ApprovalItem {
  id: string;
  action: string;
  title: string;
  target: string;
  case_id: string | null;
  params: Record<string, string>;
  reason: string;
  status: ApprovalStatus;
  requested_by: string;
  requested_role: string;
  decided_by: string | null;
  decided_role: string | null;
  decision_note: string | null;
  created_at: string;
  expires_at: string;
  decided_at: string | null;
  executed_at: string | null;
  you_asked: boolean;
  you_may_decide: boolean;
}

export interface ApprovalAsk {
  action: string;
  target: string;
  reason: string;
  params?: Record<string, string>;
  case_id?: string;
}

export const listApprovals = (status?: ApprovalStatus) =>
  http<ApprovalItem[]>(`/approvals${status ? `?status=${status}` : ''}`);
export const askApproval = (body: ApprovalAsk) => http<ApprovalItem>('/approvals', { method: 'POST', json: body });
export const approveRequest = (id: string, note = '') =>
  http<Record<string, unknown>>(`/approvals/${id}/approve`, { method: 'POST', json: { note } });
export const rejectRequest = (id: string, note = '') =>
  http<Record<string, unknown>>(`/approvals/${id}/reject`, { method: 'POST', json: { note } });
export const cancelRequest = (id: string) => http<Record<string, unknown>>(`/approvals/${id}/cancel`, { method: 'POST' });
export const executeRequest = (id: string) =>
  http<{ request: ApprovalItem; result: Record<string, unknown> }>(`/approvals/${id}/execute`, { method: 'POST' });

/** Actions in app/access/approvals.py that a screen offers, with who may ask. */
export const APPROVAL_ACTIONS: Array<{ action: string; label: string; scope: 'account' | 'system'; askers: BackendRole[] }> = [
  { action: 'role.grant', label: 'Grant the Supervisor or Admin role', scope: 'account', askers: ['ADMIN'] },
  { action: 'account.reset', label: 'Reset a password and second factor', scope: 'account', askers: ['ADMIN'] },
  { action: 'key.rotate', label: 'Rotate a key', scope: 'system', askers: ['ADMIN'] },
];

// ---- accounts (Admin) --------------------------------------------------------------------

export interface AdminUser {
  user_id: string;
  display_name: string;
  role: BackendRole;
  disabled: boolean;
  mfa_enrolled: boolean;
  locked_until: string | null;
  created_at: string;
  password_changed_at: string | null;
}

export const listUsers = () => http<AdminUser[]>('/admin/users');
export const disableUser = (username: string) =>
  http<{ sessions_ended: number }>(`/admin/users/${encodeURIComponent(username)}/disable`, { method: 'POST' });
export const enableUser = (username: string) =>
  http<{ enabled: boolean }>(`/admin/users/${encodeURIComponent(username)}/enable`, { method: 'POST' });
export const unlockUser = (username: string) =>
  http<{ unlocked: boolean }>(`/admin/users/${encodeURIComponent(username)}/unlock`, { method: 'POST' });
export const setUserRole = (username: string, role: BackendRole) =>
  http<{ user_id: string; role: string; previous_role: string }>(`/admin/users/${encodeURIComponent(username)}/role`, {
    method: 'POST',
    json: { role },
  });

export interface HealthReport {
  ok: boolean;
  status: string;
  version?: string;
  commit?: string;
  time?: string;
  checks: Record<string, { status: string; latency_ms?: number; error?: string }>;
}

/** Service health for the Admin screen. nginx does not serve /health to browsers, so this is an Admin-only route. */
export const getServiceHealth = () => http<HealthReport>('/admin/health');

// ---- custody log and transparency log (Auditor) ------------------------------------------

export interface CustodyEventRow {
  id: number;
  event_type: string;
  actor_id: string;
  actor_role: string;
  case_id: string | null;
  document_id: string | null;
  version_id: string | null;
  client_ip: string | null;
  reason: string | null;
  details: Record<string, unknown>;
  occurred_at: string;
  log_index?: number | null;
}

export interface CustodyFilters {
  event_type?: string;
  actor?: string;
  document_id?: string;
  case_id?: string;
  since?: string;
  until?: string;
  offset?: number;
  limit?: number;
}

export function searchCustody(f: CustodyFilters): Promise<{ events: CustodyEventRow[]; more: boolean }> {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(f)) if (v !== undefined && v !== '') q.set(k, String(v));
  return http(`/custody/events?${q.toString()}`);
}

export interface TreeHead {
  tree_size: number;
  root_hash: string;
  timestamp: string;
  key_name: string;
  key_version: number;
  algorithm: string;
  signature: string;
}

export interface LatestHead {
  tree_head: TreeHead;
  alerts_total: number;
  leaves: number;
}

export interface LedgerAlertRow {
  id: number;
  kind: string;
  details: Record<string, unknown>;
  first_seen: string;
}

export interface CheckOutcome {
  ok: boolean;
  complete: boolean;
  leaves_checked: number;
  heads_checked: number;
  late_entries: number;
  new_alerts: number;
  alerts_total: number;
  problems: unknown[];
  errors: string[];
}

export interface InclusionProof {
  index: number;
  tree_size: number;
  leaf_data: string;
  leaf_hash: string;
  proof: string[];
  root_hash: string;
  tree_head: TreeHead;
}

export const getLatestHead = () => http<LatestHead>('/ledger/tree-head');
export const listTreeHeads = (limit = 20) => http<{ tree_heads: TreeHead[]; more: boolean }>(`/ledger/tree-heads?limit=${limit}`);
export const listAlerts = () => http<{ total: number; alerts: LedgerAlertRow[] }>('/ledger/alerts');
export const runLedgerCheck = () => http<CheckOutcome>('/ledger/check', { method: 'POST' });
export const getInclusionProof = (index: number) => http<InclusionProof>(`/ledger/proof/inclusion?index=${index}`);
export const getLedgerEntries = (start: number, end: number) =>
  http<{ entries: Array<{ index: number; custody_event_id: number; leaf_hash: string }> }>(`/ledger/entries?start=${start}&end=${end}`);

// ---- own sessions (every role) -----------------------------------------------------------

export interface OwnSession {
  id: string;
  created_at: string;
  last_seen_at: string;
  client_ip: string | null;
  current: boolean;
}

export const listOwnSessions = () => http<OwnSession[]>('/auth/sessions');
export const endOwnSession = (id: string, currentPassword: string) =>
  http<{ ended: boolean }>(`/auth/sessions/${id}/end`, { method: 'POST', json: { current_password: currentPassword } });
