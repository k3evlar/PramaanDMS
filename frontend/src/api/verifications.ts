import type { AuditEntry, CaseRecord, SealedDocument, VerificationRecord } from '../types';
import { formatId, nowIST } from '../lib/format';
import { verifyDocument } from '../lib/verify';
import type { DbData } from '../store/dbStore';
import { ApiError, appendLedger, getDb, latency } from './client';
import { requirePermission } from './access-control';

export const VERDICT_LABELS: Record<VerificationRecord['verdict'], string> = {
  IDENTICAL: 'Identical',
  EQUIVALENT: 'Equivalent',
  MATERIALLY_ALTERED: 'Materially altered',
  INCONCLUSIVE: 'Inconclusive',
};

export interface RunVerificationInput {
  documentId: string;
  fileName: string;
  mimeType: string;
  bytes: Uint8Array;
  sha256: string;
}

export async function runVerification(input: RunVerificationInput): Promise<VerificationRecord> {
  await latency();
  const user = requirePermission('verify');
  const db = await getDb();
  const doc = db.documents.find((d) => d.id === input.documentId);
  if (!doc) throw new ApiError(`Sealed document ${input.documentId} was not found.`, 404);

  const outcome = verifyDocument({
    sealed: {
      sha256: doc.sha256,
      fields: doc.fields,
      bytes: doc.textContent !== null ? new TextEncoder().encode(doc.textContent) : null,
    },
    submitted: input,
  });

  const id = formatId('VER', db.verifications.length + 1);
  const verifiedAt = nowIST();
  let record: VerificationRecord | null = null;

  await appendLedger(
    [
      {
        timestamp: verifiedAt,
        action: 'VERIFICATION_EXECUTED',
        target: id,
        details: `Verified ${input.fileName} against ${doc.id}: ${outcome.verdict}.`,
        station: user.station,
        caseId: doc.caseId,
      },
    ],
    (data, [entry]) => {
      record = {
        id,
        sealedDocumentId: doc.id,
        caseId: doc.caseId,
        firNumber: doc.firNumber,
        verdict: outcome.verdict,
        summary: outcome.summary,
        sealedFileName: doc.fileName,
        submittedFileName: input.fileName,
        submittedFileSize: input.bytes.length,
        submittedMimeType: input.mimeType,
        sealedSha256: doc.sha256,
        submittedSha256: input.sha256,
        firstDiffOffset: outcome.firstDiffOffset,
        fields: outcome.fields,
        normalizedDifferences: outcome.normalizedDifferences,
        submittedTextContent: outcome.submittedText,
        verifiedAt,
        verifiedBy: user.name,
        verifiedByRole: user.role,
        verifierStation: user.station,
        ledgerSeq: entry.seq,
        flaggedForInquiry: false,
      };
      return { ...data, verifications: [...data.verifications, record] };
    }
  );

  if (!record) throw new Error('Verification failed');
  return record;
}

export interface VerificationDetail {
  verification: VerificationRecord;
  document: SealedDocument;
  case: CaseRecord | null;
  ledgerEntry: AuditEntry | null;
  /** Ledger entries about this verification (flag, certificate), newest first. */
  followUps: AuditEntry[];
}

export async function getVerification(id: string): Promise<VerificationDetail> {
  await latency();
  requirePermission('view_verifications');
  const db = await getDb();
  const verification = db.verifications.find((v) => v.id === id);
  if (!verification) throw new ApiError(`Verification ${id} was not found.`, 404);
  const document = db.documents.find((d) => d.id === verification.sealedDocumentId);
  if (!document) throw new ApiError(`Sealed document ${verification.sealedDocumentId} is missing.`, 404);
  return {
    verification,
    document,
    case: db.cases.find((c) => c.id === verification.caseId) ?? null,
    ledgerEntry: db.audit.find((e) => e.seq === verification.ledgerSeq) ?? null,
    followUps: db.audit.filter((e) => e.target === id && e.seq !== verification.ledgerSeq).sort((a, b) => b.seq - a.seq),
  };
}

export async function listVerifications(params: { caseId?: string; limit?: number } = {}): Promise<VerificationRecord[]> {
  await latency();
  requirePermission('view_verifications');
  const db = await getDb();
  const rows = db.verifications
    .filter((v) => !params.caseId || v.caseId === params.caseId)
    .sort((a, b) => b.verifiedAt.localeCompare(a.verifiedAt));
  return params.limit ? rows.slice(0, params.limit) : rows;
}

function updateVerification(id: string, patch: Partial<VerificationRecord>) {
  return (data: DbData): DbData => ({
    ...data,
    verifications: data.verifications.map((v) => (v.id === id ? { ...v, ...patch } : v)),
  });
}

export async function flagForInquiry(id: string, note: string): Promise<VerificationRecord> {
  await latency();
  const user = requirePermission('verify');
  const db = await getDb();
  const v = db.verifications.find((x) => x.id === id);
  if (!v) throw new ApiError(`Verification ${id} was not found.`, 404);
  const trimmed = note.trim();
  if (trimmed.length < 10) throw new ApiError('Describe the reason for the inquiry (at least 10 characters).');
  if (v.flaggedForInquiry) throw new ApiError(`${id} is already flagged for inquiry.`, 409);

  await appendLedger(
    [{ action: 'INQUIRY_FLAGGED', target: id, details: `Flagged ${id} (${v.verdict}) for formal inquiry: ${trimmed}`, station: user.station, caseId: v.caseId }],
    updateVerification(id, { flaggedForInquiry: true, inquiryNote: trimmed })
  );
  return { ...v, flaggedForInquiry: true, inquiryNote: trimmed };
}

export async function issueCertificate(id: string): Promise<VerificationRecord> {
  await latency();
  const user = requirePermission('verify');
  const db = await getDb();
  const v = db.verifications.find((x) => x.id === id);
  if (!v) throw new ApiError(`Verification ${id} was not found.`, 404);
  if (v.verdict !== 'IDENTICAL') throw new ApiError('Certificates are only issued for IDENTICAL verifications.', 409);

  if (!v.certificateIssued) {
    await appendLedger(
      [{ action: 'CERTIFICATE_ISSUED', target: id, details: `Verification certificate issued for ${v.sealedDocumentId}.`, station: user.station, caseId: v.caseId }],
      updateVerification(id, { certificateIssued: true })
    );
  }
  return { ...v, certificateIssued: true };
}
