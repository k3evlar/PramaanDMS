export type Role = 'IO' | 'SHO' | 'COURT_CLERK' | 'FORENSIC_ANALYST' | 'AUDITOR';

/** The backend's own roles. The screen roles above have no Admin: an Admin acts as an Auditor on screen. */
export type BackendRoleName = 'IO' | 'SUPERVISOR' | 'CLERK' | 'AUDITOR' | 'ADMIN';

export interface UserSession {
  id: string;
  name: string;
  badgeId: string;
  role: Role;
  /** Live mode: the account's real role, set at sign-in. Absent in demo mode (use BACKEND_ROLE). */
  backendRole?: BackendRoleName;
  roleTitle: string;
  station: string;
  department: string;
}

export type Verdict = 'IDENTICAL' | 'EQUIVALENT' | 'MATERIALLY_ALTERED' | 'INCONCLUSIVE';

export type DocumentType =
  | 'FIR'
  | 'SEIZURE_MEMO'
  | 'FORENSIC_LAB_REPORT'
  | 'WITNESS_DEPOSITION'
  | 'CHARGE_SHEET';

export type CaseStatus = 'INVESTIGATION' | 'CHARGE_SHEET_FILED' | 'COURT_TRIAL' | 'CLOSED_DISPOSED';

/** A single structured field captured when a document is sealed. */
export interface SealedField {
  key: string; // canonical snake_case key, e.g. incident_datetime
  label: string;
  value: string;
  /** OCR confidence 0–100. `null` when parsed deterministically from text. */
  confidence: number | null;
  /** True when a human edited or explicitly confirmed a low-confidence value before sealing. */
  confirmedByUser?: boolean;
}

export interface CaseRecord {
  id: string; // e.g. CR-2026-0891
  firNumber: string; // e.g. 214/2026
  title: string;
  station: string;
  district: string;
  status: CaseStatus;
  assignedOfficer: string;
  assignedOfficerId: string;
  createdAt: string;
  updatedAt: string;
  complainant: string;
  accused: string;
  sections: string[];
}

export interface SealedDocument {
  id: string; // e.g. DOC-0001
  caseId: string;
  firNumber: string;
  documentType: DocumentType;
  language: string;
  fileName: string;
  fileSize: number;
  mimeType: string;
  sha256: string;
  sealedAt: string; // ISO-8601 with IST offset
  sealedBy: string;
  sealedByRole: Role;
  sealedByBadge: string;
  station: string;
  ledgerSeq: number;
  /** Full text content for text files, kept so copies can be diffed. */
  textContent: string | null;
  fields: SealedField[];
}

export type FieldStatus = 'MATCH' | 'NORMALIZED' | 'CHANGED' | 'ADDED' | 'REMOVED';

export interface FieldComparison {
  key: string;
  label: string;
  critical: boolean;
  original: string | null;
  submitted: string | null;
  status: FieldStatus;
  /** Human-readable delta, e.g. "Date shifted +2 days". */
  delta: string;
}

export interface VerificationRecord {
  id: string; // e.g. VER-0001
  sealedDocumentId: string;
  caseId: string;
  firNumber: string;
  verdict: Verdict;
  summary: string;
  sealedFileName: string;
  submittedFileName: string;
  submittedFileSize: number;
  submittedMimeType: string;
  sealedSha256: string;
  submittedSha256: string;
  /** First differing byte (0-based), or null when identical or not computable. */
  firstDiffOffset: number | null;
  fields: FieldComparison[];
  /** Differences that normalization removed (EQUIVALENT verdicts). */
  normalizedDifferences: string[];
  submittedTextContent: string | null;
  verifiedAt: string;
  verifiedBy: string;
  verifiedByRole: Role;
  verifierStation: string;
  ledgerSeq: number;
  flaggedForInquiry: boolean;
  inquiryNote?: string;
  certificateIssued?: boolean;
}

export type AuditAction =
  | 'LEDGER_INITIALIZED'
  | 'CASE_CREATED'
  | 'DOCUMENT_SEALED'
  | 'VERIFICATION_EXECUTED'
  | 'INQUIRY_FLAGGED'
  | 'CERTIFICATE_ISSUED'
  | 'ACCESS_REQUESTED'
  | 'ACCESS_APPROVED'
  | 'ACCESS_DENIED'
  | 'INTEGRITY_CHECK'
  | 'AUDIT_EXPORTED'
  | 'SETTINGS_UPDATED';

/** The hashed portion of a ledger entry. */
export interface AuditEntryBody {
  seq: number;
  timestamp: string; // ISO-8601 with IST offset, e.g. "2026-10-14T10:42:18+05:30"
  actor: string;
  role: Role | 'SYSTEM';
  action: AuditAction;
  target: string;
  details: string;
  device: string;
  station: string;
  caseId: string | null;
  prevHash: string;
}

export interface AuditEntry extends AuditEntryBody {
  entryHash: string;
}

export type AccessStatus = 'PENDING' | 'APPROVED' | 'DENIED';

export interface AccessRequest {
  id: string; // e.g. REQ-0001
  requestedBy: string;
  requestedById: string;
  requestorRole: Role;
  requestorStation: string;
  caseId: string;
  firNumber: string;
  requestedAt: string;
  reason: string;
  status: AccessStatus;
  decisionBy?: string;
  decisionAt?: string;
  decisionReason?: string;
}

export interface AppSettings {
  ocrConfidenceThreshold: number; // 0–100
  lastIntegrityCheck: IntegrityCheckResult | null;
}

export interface IntegrityCheckResult {
  ok: boolean;
  checkedAt: string;
  entriesChecked: number;
  headHash: string;
  /** First seq whose hash or link does not verify. */
  brokenAtSeq: number | null;
  reason: string | null;
}

/** Upload & Seal wizard state saved with "Save draft". File bytes are not persisted. */
export interface UploadDraft {
  savedAt: string;
  step: 1 | 2 | 3;
  fileName: string;
  fileSize: number;
  mimeType: string;
  sha256: string;
  /** Kept for .txt files so the draft can be resumed without re-selecting the file. */
  textContent: string | null;
  documentType: DocumentType;
  caseId: string;
  language: string;
  fields: SealedField[];
}
