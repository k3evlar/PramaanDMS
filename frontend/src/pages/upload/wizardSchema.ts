import { z } from 'zod';
import type { DocumentType, SealedField } from '../../types';

export const DOCUMENT_TYPES = ['FIR', 'SEIZURE_MEMO', 'FORENSIC_LAB_REPORT', 'WITNESS_DEPOSITION', 'CHARGE_SHEET'] as const satisfies readonly DocumentType[];

export const WIZARD_STEPS = [
  { label: 'Select file', description: 'Choose and hash' },
  { label: 'Review fields', description: 'Check extracted data' },
  { label: 'Review & seal', description: 'Certify and seal' },
  { label: 'Receipt', description: 'Seal receipt' },
];

export const ACCEPTED_EXTENSIONS = ['.txt', '.pdf', '.jpg', '.jpeg', '.png'];

/** The file chosen in step 1. `file` is null when resumed from a text draft. */
export interface SelectedFile {
  file: File | null;
  name: string;
  size: number;
  type: string;
  sha256: string;
  /** Exact text content for .txt files (BOM and line endings preserved). */
  textContent: string | null;
}

export interface WizardValues {
  documentType: DocumentType;
  caseId: string;
  language: string;
  fields: Array<SealedField & { confirmedByUser: boolean }>;
}

export function isLowConfidence(field: Pick<SealedField, 'confidence'>, threshold: number): boolean {
  return field.confidence !== null && field.confidence < threshold;
}

/** Step-2 schema. Low-confidence OCR fields must be confirmed (editing counts) and non-empty. */
export function makeWizardSchema(threshold: number) {
  return z
    .object({
      documentType: z.enum(DOCUMENT_TYPES),
      caseId: z.string().min(1, 'Choose the case this document belongs to.'),
      language: z.string().min(1, 'Choose the document language.'),
      fields: z.array(
        z.object({
          key: z.string(),
          label: z.string(),
          value: z.string(),
          confidence: z.number().nullable(),
          confirmedByUser: z.boolean(),
        })
      ),
    })
    .superRefine((values, ctx) => {
      values.fields.forEach((f, i) => {
        if (f.confidence === null) return;
        if (f.value.trim() === '') {
          ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['fields', i, 'value'], message: `Enter the ${f.label.toLowerCase()} as written on the document.` });
        }
        if (isLowConfidence(f, threshold) && !f.confirmedByUser) {
          ctx.addIssue({ code: z.ZodIssueCode.custom, path: ['fields', i, 'confirmedByUser'], message: 'Check this value against the document, then confirm it.' });
        }
      });
    });
}

/** Best guess of the document type from its file name; the user can change it. */
export function guessDocumentType(fileName: string): DocumentType {
  const n = fileName.toLowerCase();
  if (/seiz/.test(n)) return 'SEIZURE_MEMO';
  if (/charge/.test(n)) return 'CHARGE_SHEET';
  if (/depos|witness|statement/.test(n)) return 'WITNESS_DEPOSITION';
  if (/lab|sfsl|forensic|report/.test(n)) return 'FORENSIC_LAB_REPORT';
  return 'FIR';
}
