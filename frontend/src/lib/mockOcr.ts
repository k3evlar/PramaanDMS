import type { DocumentType, SealedField } from '../types';
import { labelForKey } from './parseFields';

/**
 * Stand-in for an OCR service. Produces plausible fields with confidence
 * scores for scanned PDFs and images. Deterministic: the same file hash and
 * document type always yield the same fields, so drafts and tests are stable.
 * At least one field per document type scores below 90%.
 */

interface Template {
  key: string;
  values: string[];
  /** Base confidence; the file hash adds a small, stable jitter. */
  base: number;
}

const TEMPLATES: Record<DocumentType, Template[]> = {
  FIR: [
    { key: 'fir_number', values: ['231/2026', '238/2026', '244/2026', '251/2026'], base: 97 },
    { key: 'police_station', values: ['Central Police Station, Dist. South', 'Sadar Police Station, Dist. South'], base: 95 },
    { key: 'incident_datetime', values: ['03/10/2026 19:45 IST', '11/10/2026 08:20 IST', '17/10/2026 23:05 IST'], base: 84 },
    { key: 'place_of_occurrence', values: ['Near Gate 1, Sector 9 market', 'Bus depot, Ring Road', 'Lane 3, Nehru Nagar'], base: 88 },
    { key: 'complainant', values: ['Rajesh Malhotra', 'Sunita Devi', 'Mohammed Irfan'], base: 93 },
    { key: 'accused', values: ['Unknown persons', 'Unknown person (approx. 1)'], base: 91 },
    { key: 'penal_sections', values: ['BNS 303', 'BNS 303, BNS 317(2)', 'BNS 305'], base: 79 },
  ],
  SEIZURE_MEMO: [
    { key: 'fir_number', values: ['214/2026', '198/2026', '142/2026'], base: 96 },
    { key: 'seizure_datetime', values: ['20/10/2026 16:10 IST', '22/10/2026 11:40 IST'], base: 83 },
    { key: 'place_of_occurrence', values: ['Scrap yard, Transport Nagar', 'Rented room, Nehru Nagar'], base: 90 },
    { key: 'items_seized', values: ['One mobile phone (IMEI partly legible)', 'Two-wheeler key set, one helmet'], base: 76 },
    { key: 'witnesses', values: ['Constable A. Khan, Shri Dinesh Yadav', 'Head Constable P. Singh'], base: 87 },
    { key: 'investigating_officer', values: ['Insp. K. Rao (POL-4491)', 'SI V. Sharma (POL-2217)'], base: 95 },
  ],
  FORENSIC_LAB_REPORT: [
    { key: 'lab_reference', values: ['SFSL/DF/2026/0702', 'SFSL/DF/2026/0715'], base: 94 },
    { key: 'fir_number', values: ['142/2026', '214/2026'], base: 96 },
    { key: 'exhibit_ids', values: ['EX-142-03', 'EX-214-01, EX-214-02'], base: 85 },
    { key: 'findings', values: ['Device image hash matches the seized handset.', 'No latent prints suitable for comparison.'], base: 72 },
    { key: 'analyst', values: ['D. Sen (FOR-5519)'], base: 97 },
  ],
  WITNESS_DEPOSITION: [
    { key: 'fir_number', values: ['214/2026', '142/2026', '198/2026'], base: 95 },
    { key: 'deponent', values: ['Shopkeeper, Sector 4 market', 'Security guard, Civil Lines'], base: 89 },
    { key: 'deposition_datetime', values: ['21/10/2026 12:15 IST', '23/10/2026 15:30 IST'], base: 86 },
    { key: 'statement_summary', values: ['Saw two persons near the gate at the time of the incident.', 'Heard a door break at about 02:00.'], base: 74 },
    { key: 'investigating_officer', values: ['Insp. K. Rao (POL-4491)', 'SI V. Sharma (POL-2217)'], base: 94 },
  ],
  CHARGE_SHEET: [
    { key: 'fir_number', values: ['214/2026', '142/2026'], base: 97 },
    { key: 'court', values: ['Chief Judicial Magistrate, Dist. South'], base: 95 },
    { key: 'filing_date', values: ['24/10/2026', '25/10/2026'], base: 88 },
    { key: 'accused', values: ['Rakesh alias Raju', 'Holder of mobile no. ending 4471'], base: 81 },
    { key: 'penal_sections', values: ['BNS 303, BNS 317(2)', 'BNS 318(4), IT Act 66D'], base: 90 },
    { key: 'investigating_officer', values: ['Insp. K. Rao (POL-4491)'], base: 96 },
  ],
};

/** Byte `i` of a hex digest, wrapping around. */
function hashByte(sha256: string, i: number): number {
  const hex = /^[0-9a-f]{64}$/i.test(sha256) ? sha256 : '0'.repeat(64);
  const j = (i * 2) % 64;
  return parseInt(hex.slice(j, j + 2), 16);
}

export function generateMockOcrFields(documentType: DocumentType, sha256: string): SealedField[] {
  return TEMPLATES[documentType].map((t, i) => {
    const b = hashByte(sha256, i);
    // Jitter in [-3, +2]; capped so high-confidence fields stay below 100.
    const confidence = Math.min(99, Math.max(55, t.base + ((b % 6) - 3)));
    return {
      key: t.key,
      label: labelForKey(t.key),
      value: t.values[b % t.values.length],
      confidence,
      confirmedByUser: false,
    };
  });
}
