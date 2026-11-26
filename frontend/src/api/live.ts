/**
 * Calls to the FastAPI backend (live mode). Shapes follow the API in app/cases/api.py,
 * app/evidence/api.py, app/legalhash/api.py and app/verify/api.py; field maps follow
 * app/legalhash/fields.py and verdict records docs/VERIFY_API.md.
 */
import { http, httpImage } from './http';

export type BackendDocType = 'FIR' | 'STATEMENT' | 'CHARGESHEET';
export type BackendRole = 'IO' | 'SUPERVISOR' | 'CLERK' | 'AUDITOR' | 'ADMIN';

export const DOC_TYPE_LABELS: Record<BackendDocType, string> = {
  FIR: 'First Information Report (FIR)',
  STATEMENT: 'Witness statement',
  CHARGESHEET: 'Charge sheet (final report)',
};

export const ROLE_LABELS: Record<BackendRole, string> = {
  IO: 'Investigating Officer',
  SUPERVISOR: 'Supervisor',
  CLERK: 'Court Clerk',
  AUDITOR: 'Auditor',
  ADMIN: 'Admin',
};

/** Roles that may upload and start OCR (app/access/identity.py UPLOAD_ROLES). */
export const UPLOAD_ROLES: readonly BackendRole[] = ['IO', 'SUPERVISOR'];
/** Roles that may read documents and verify copies (READ_ROLES). */
export const READ_ROLES: readonly BackendRole[] = ['IO', 'SUPERVISOR', 'CLERK'];
/** Roles that may add members (ADD_MEMBER_ROLES). */
export const ADD_MEMBER_ROLES: readonly BackendRole[] = ['IO', 'SUPERVISOR'];

export interface LiveCase {
  id: string;
  case_number: string;
  title: string;
  created_at: string;
  your_role: BackendRole;
}

export interface LiveMember {
  case_id: string;
  user_id: string;
  role: BackendRole;
}

export interface LiveVersion {
  id: string;
  version_no: number;
  sha256: string;
  size_bytes: number;
  media_type: string;
  page_count: number;
  original_name: string;
  reason: string | null;
  uploaded_by: string;
  uploaded_at: string;
  lock_mode: string;
  retain_until: string;
}

export interface LiveDocument {
  id: string;
  case_id: string;
  doc_type: BackendDocType;
  title: string;
  created_by: string;
  created_at: string;
  versions: LiveVersion[];
  /** Phase 21: hold and archive status (absent in older fake responses). */
  legal_hold_active?: boolean;
  legal_hold_id?: string | null;
  legal_hold_since?: string | null;
  archived?: boolean;
  archived_at?: string | null;
}

export interface LiveUpload {
  document_id: string;
  version_id: string;
  version_no: number;
  sha256: string;
  size_bytes: number;
  media_type: string;
  page_count: number;
}

export type JobStatus = 'queued' | 'running' | 'done' | 'failed' | 'low_quality_input';

export interface LiveJob {
  job_id: string;
  document_version_id: string;
  engine: string;
  status: JobStatus;
  attempts: number;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  version_no?: number | null;
  result?: {
    page_count: number;
    word_count: number;
    low_quality_pages: number[];
    field_map: { doc_type: string | null; field_count: number; entity_count: number; flags: string[] } | null;
  } | null;
}

export interface OcrPage {
  page: number;
  width: number;
  height: number;
  quality: string;
  quality_reasons: string[];
}

export interface OcrResult {
  status: string;
  low_quality_pages: number[];
  engine: { name: string; version: string };
  pages: OcrPage[];
}

/** A box is [page, x0, y0, x1, y1] in pixels of the page as OCR saw it. */
export type Box = [number, number, number, number, number];

export interface FieldEntry {
  field: string;
  index: number;
  type: string;
  page: number | null;
  boxes: Box[];
  conf: number | null;
  raw: string;
  value: string;
  parsed: boolean;
  flags: string[];
  fp: string;
}

export interface EntityEntry {
  type: string;
  sentence: number;
  page: number | null;
  boxes: Box[];
  conf: number | null;
  raw: string;
  value: string;
  parsed: boolean;
  flags: string[];
  fp: string;
}

export interface FieldMap {
  doc_type: string | null;
  doc_type_source: string | null;
  key_id: string;
  extractor_version: string;
  rules_version: string;
  fields: FieldEntry[];
  entities: EntityEntry[];
  warnings: string[];
  flags: string[];
}

/** Field names as in docs/CRITICAL_FIELDS.md section 1. */
export const FIELD_LABELS: Record<string, string> = {
  fir_number: 'FIR number',
  police_station: 'Police station',
  district: 'District',
  date_of_report: 'Date of report',
  time_of_report: 'Time of report',
  date_of_incident: 'Date of incident',
  time_of_incident: 'Time of incident',
  place_of_incident: 'Place of incident',
  complainant_name: 'Complainant',
  complainant_relative_name: "Complainant's father or husband",
  accused_names: 'Accused',
  accused_relative_names: "Accused's father or husband",
  accused_ages: 'Age of accused',
  victim_names: 'Victim',
  witness_names: 'Witness',
  law_sections: 'Law sections',
  property_value: 'Property value',
  vehicle_numbers: 'Vehicle number',
  phone_numbers: 'Phone number',
  officer_name: 'Officer name',
  officer_rank: 'Officer rank',
  officer_id: 'Officer ID',
  date_of_statement: 'Date of statement',
  charge_sheet_number: 'Charge sheet number',
  charge_sheet_date: 'Charge sheet date',
  court_name: 'Court',
  complainant_address: 'Complainant address',
  property_items: 'Property item',
  exhibit_ids: 'Exhibit ID',
  seizure_date: 'Date of seizure',
  custody_holders: 'Custody holder',
  custody_dates: 'Custody date',
};

export const FLAG_LABELS: Record<string, string> = {
  homoglyph: 'Look-alike character',
  zero_width_removed: 'Hidden character removed',
  two_digit_year: 'Two-digit year',
  unknown_rank: 'Unknown rank',
};

/** The seal of one version (app/seal/api.py): a signed intake record and a time-stamp. */
export interface SealInfo {
  sealed: boolean;
  /** Set when the version was stored before sealing existed. */
  message?: string;
  record_sha256?: string;
  algorithm?: string;
  key?: { name: string; version: number };
  signature_check?: { ok: boolean; reasons: string[] };
  timestamp?:
    | { status: 'pending'; tsa: string; attempts: number; last_error: string | null }
    | {
        status: 'stamped';
        gen_time: string;
        tsa: string;
        check: { ok: boolean; reasons: string[]; certificate_available?: boolean };
      };
}

export const getSeal = (documentId: string, versionNo: number) =>
  http<SealInfo>(`/documents/${documentId}/versions/${versionNo}/seal`);

export const listCases = () => http<LiveCase[]>('/cases');
export const createCase = (title: string) => http<LiveCase>('/cases', { method: 'POST', json: { title } });
export const listMembers = (caseId: string) => http<LiveMember[]>(`/cases/${caseId}/members`);
export const addMember = (caseId: string, userId: string, role: BackendRole) =>
  http<LiveMember>(`/cases/${caseId}/members`, { method: 'POST', json: { user_id: userId, role } });

export const listDocuments = (caseId: string) => http<LiveDocument[]>(`/cases/${caseId}/documents`);
export const getDocument = (documentId: string) => http<LiveDocument>(`/documents/${documentId}`);

export function uploadDocument(caseId: string, file: File, docType: BackendDocType, title: string): Promise<LiveUpload> {
  const form = new FormData();
  form.append('file', file, file.name);
  form.append('doc_type', docType);
  form.append('title', title);
  return http<LiveUpload>(`/cases/${caseId}/documents`, { method: 'POST', form });
}

// ---- chain of custody, legal hold, archive (Phase 21) -------------------------------------

export interface CustodyItem {
  id: number;
  event_type: string;
  label: string;
  actor_id: string;
  actor_role: string;
  occurred_at: string;
  client_ip: string | null;
  reason: string | null;
  details: Record<string, unknown>;
  log_index: number | null;
  log_status: string;
}

export const getCustody = (documentId: string) =>
  http<{ document_id: string; events: CustodyItem[]; more: boolean }>(`/documents/${documentId}/custody`);
export const placeLegalHold = (documentId: string, reason: string) =>
  http<{ id: string }>(`/documents/${documentId}/legal-hold`, { method: 'POST', json: { reason } });
/** Ask for a release or an archive. A Supervisor of the case decides in the approvals API (screen: Phase 26). */
export const askApproval = (action: 'legal_hold.release' | 'document.archive', target: string, caseId: string, reason: string) =>
  http<{ id: string; status: string }>('/approvals', { method: 'POST', json: { action, target, case_id: caseId, reason } });

export const requestOcr = (documentId: string, versionNo: number) =>
  http<LiveJob>(`/documents/${documentId}/versions/${versionNo}/ocr`, { method: 'POST' });
export const listOcrJobs = (documentId: string) => http<LiveJob[]>(`/documents/${documentId}/ocr-jobs`);
export const getOcrJob = (jobId: string) => http<LiveJob>(`/ocr-jobs/${jobId}`);
export const getOcrResult = (jobId: string) => http<OcrResult>(`/ocr-jobs/${jobId}/result`);
export const getFieldMap = (jobId: string) => http<FieldMap>(`/ocr-jobs/${jobId}/fields`);
export const getPageImage = (documentId: string, versionNo: number, page: number) =>
  httpImage(`/documents/${documentId}/versions/${versionNo}/pages/${page}`);

/** A job that will not change any more. */
export const isFinished = (status: JobStatus) => status === 'done' || status === 'low_quality_input' || status === 'failed';

// ---- verify (Phases 8 and 9) -------------------------------------------------------------

export type VerdictName = 'Identical' | 'Equivalent' | 'Tampered' | 'Inconclusive' | 'Not supported';
export type Severity = 'Major' | 'Minor' | 'None';
export type VerifyStatus = 'queued' | 'running' | 'done' | 'failed';

/** Where one field or entity of a change was read; never its value. */
export interface Where {
  page: number | null;
  boxes: Box[];
  conf: number | null;
  parsed: boolean;
  flags: string[];
}

export type ChangeKind =
  | 'field_changed'
  | 'field_added'
  | 'field_removed'
  | 'order_changed'
  | 'entity_changed'
  | 'entity_added'
  | 'entity_removed'
  | 'page_count'
  // Phase 15: narrative wording (N) and stamps and signatures (V)
  | 'narrative_wording_changed'
  | 'narrative_sentence_added'
  | 'narrative_sentence_removed'
  | 'negation_flipped'
  | 'narrative_word_swapped'
  | 'narrative_unreadable'
  | 'visual_removed'
  | 'visual_changed'
  | 'visual_added'
  | 'visual_unreadable';

export interface ChangeItem {
  kind: ChangeKind;
  key: string;
  major: boolean;
  detail: string | null;
  original: Where[];
  candidate: Where[];
}

export interface PageSize {
  page: number;
  width: number;
  height: number;
}

export interface VerdictRecord {
  schema_version: string;
  verdict: VerdictName;
  severity: Severity;
  rule: string;
  changes: ChangeItem[];
  could_not_verify: ChangeItem[];
  redaction: { declared: boolean; boxes: Box[] };
  original: { version_no: number; sha256: string; page_count: number; pages?: PageSize[] };
  candidate: { sha256: string; page_count?: number; pages?: PageSize[]; low_quality_pages?: number[] };
  thresholds?: { min_conf: number };
  versions: Record<string, unknown>;
  warnings?: ChangeItem[];
  ms?: number;
}

export interface LiveVerdict {
  verdict_id: string;
  verdict: VerdictName;
  severity: Severity;
  created_at: string;
  created_by: string;
  rerun_of: string | null;
  record: VerdictRecord;
  matches_first?: boolean;
  differs_in?: string[];
}

export interface LiveVerification {
  verification_id: string;
  document_id: string;
  version_no: number;
  status: VerifyStatus;
  candidate_sha256: string;
  page_count: number;
  files: number;
  declared_redacted: boolean;
  created_by: string;
  created_at: string;
  errors: string[];
  message: string | null;
  verdict: LiveVerdict | null;
  reruns: LiveVerdict[];
}

export interface VerificationRow {
  verification_id: string;
  version_no: number;
  created_at: string;
  created_by: string;
  verdict: VerdictName | null;
  severity: Severity | null;
}

/** Text read on each side of a change; null when no entry matches. */
export interface ChangeText {
  original: Array<string | null>;
  candidate: Array<string | null>;
}

export interface ChangeValues {
  verification_id: string;
  available: boolean;
  changes: ChangeText[];
  could_not_verify: ChangeText[];
}

export function sendForVerify(documentId: string, versionNo: number, files: File[], redacted: boolean): Promise<LiveVerification> {
  const form = new FormData();
  for (const f of files) form.append('files', f, f.name);
  form.append('redacted', redacted ? 'true' : 'false');
  return http<LiveVerification>(`/documents/${documentId}/versions/${versionNo}/verify`, { method: 'POST', form });
}
export const getVerification = (id: string) => http<LiveVerification>(`/verifications/${id}`);
export const listVerifications = (documentId: string) => http<VerificationRow[]>(`/documents/${documentId}/verifications`);
export const rerunVerification = (id: string) => http<LiveVerification>(`/verifications/${id}/rerun`, { method: 'POST' });
export const getChangeValues = (id: string) => http<ChangeValues>(`/verifications/${id}/values`);
export const getCopyPage = (id: string, page: number) => httpImage(`/verifications/${id}/pages/${page}`);
