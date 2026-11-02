import type { DocumentType, SealedDocument, SealedField, UploadDraft } from '../types';
import { formatId, nowIST } from '../lib/format';
import { ApiError, appendLedger, commit, getDb, latency } from './client';
import { canViewCase, requirePermission } from './access-control';

export const DOCUMENT_TYPE_LABELS: Record<DocumentType, string> = {
  FIR: 'First Information Report (FIR)',
  SEIZURE_MEMO: 'Seizure memo',
  FORENSIC_LAB_REPORT: 'Forensic lab report',
  WITNESS_DEPOSITION: 'Witness deposition',
  CHARGE_SHEET: 'Charge sheet',
};

export const LANGUAGES = ['English', 'Hindi', 'Marathi', 'Tamil', 'Telugu', 'Bengali', 'Kannada'] as const;

export interface SealedDocumentHit {
  document: SealedDocument;
  caseTitle: string;
}

/**
 * Sealed documents a verifier can pick from. Matches case ID, FIR number,
 * document ID, file name, or any part of the SHA-256.
 */
export async function searchSealedDocuments(query = ''): Promise<SealedDocumentHit[]> {
  await latency();
  requirePermission('verify');
  const db = await getDb();
  const q = query.trim().toLowerCase();
  return db.documents
    .filter(
      (d) =>
        !q ||
        [d.id, d.caseId, d.firNumber, `fir ${d.firNumber}`, d.fileName, d.sha256].some((v) => v.toLowerCase().includes(q))
    )
    .sort((a, b) => b.sealedAt.localeCompare(a.sealedAt))
    .map((d) => ({ document: d, caseTitle: db.cases.find((c) => c.id === d.caseId)?.title ?? '' }));
}

export async function getSealedDocument(documentId: string): Promise<SealedDocumentHit> {
  await latency();
  requirePermission('view_verifications');
  const db = await getDb();
  const document = db.documents.find((d) => d.id === documentId);
  if (!document) throw new ApiError(`Sealed document ${documentId} was not found.`, 404);
  return { document, caseTitle: db.cases.find((c) => c.id === document.caseId)?.title ?? '' };
}

/** Existing sealed documents with this exact hash (used to warn about duplicates). */
export async function findSealedByHash(sha256: string): Promise<SealedDocument[]> {
  await latency();
  const db = await getDb();
  return db.documents.filter((d) => d.sha256 === sha256);
}

export interface SealInput {
  caseId: string;
  documentType: DocumentType;
  language: string;
  fileName: string;
  fileSize: number;
  mimeType: string;
  sha256: string;
  textContent: string | null;
  fields: SealedField[];
}

export async function sealDocument(input: SealInput): Promise<SealedDocument> {
  await latency();
  const user = requirePermission('upload');
  const db = await getDb();
  const c = db.cases.find((x) => x.id === input.caseId);
  if (!c) throw new ApiError(`Case ${input.caseId} was not found.`, 404);
  if (!canViewCase(db, user, c)) throw new ApiError(`You cannot add documents to ${input.caseId}.`, 403);
  if (!/^[0-9a-f]{64}$/.test(input.sha256)) throw new ApiError('A valid SHA-256 digest is required.');

  const id = formatId('DOC', db.documents.length + 1);
  const sealedAt = nowIST();
  let sealed: SealedDocument | null = null;

  await appendLedger(
    [
      {
        timestamp: sealedAt,
        action: 'DOCUMENT_SEALED',
        target: id,
        details: `Sealed ${input.fileName} (${input.fileSize} bytes), SHA-256 ${input.sha256}.`,
        station: c.station,
        caseId: c.id,
      },
    ],
    (data, [entry]) => {
      sealed = {
        id,
        caseId: c.id,
        firNumber: c.firNumber,
        documentType: input.documentType,
        language: input.language,
        fileName: input.fileName,
        fileSize: input.fileSize,
        mimeType: input.mimeType,
        sha256: input.sha256,
        sealedAt,
        sealedBy: user.name,
        sealedByRole: user.role,
        sealedByBadge: user.badgeId,
        station: c.station,
        ledgerSeq: entry.seq,
        textContent: input.textContent,
        fields: input.fields,
      };
      return { ...data, documents: [...data.documents, sealed], uploadDraft: null };
    }
  );

  if (!sealed) throw new Error('Sealing failed');
  return sealed;
}

export async function getUploadDraft(): Promise<UploadDraft | null> {
  await latency();
  requirePermission('upload');
  return (await getDb()).uploadDraft;
}

export async function saveUploadDraft(draft: Omit<UploadDraft, 'savedAt'>): Promise<UploadDraft> {
  await latency();
  requirePermission('upload');
  await getDb();
  const saved: UploadDraft = { ...draft, savedAt: nowIST() };
  commit((d) => ({ ...d, uploadDraft: saved }));
  return saved;
}

export async function clearUploadDraft(): Promise<void> {
  await latency();
  await getDb();
  commit((d) => ({ ...d, uploadDraft: null }));
}
