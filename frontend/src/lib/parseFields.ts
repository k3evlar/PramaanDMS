/** Fields whose change makes a copy legally significant; shown first in results. */
export const CRITICAL_FIELDS = [
  'incident_datetime',
  'fir_number',
  'penal_sections',
  'accused',
  'complainant',
] as const;

export const FIELD_LABELS: Record<string, string> = {
  fir_number: 'FIR number',
  police_station: 'Police station',
  incident_datetime: 'Incident date & time',
  place_of_occurrence: 'Place of occurrence',
  complainant: 'Complainant',
  accused: 'Accused',
  penal_sections: 'Penal sections',
  property_details: 'Property details',
  investigating_officer: 'Investigating officer',
  crime_narrative: 'Narrative',
  seizure_datetime: 'Seizure date & time',
  items_seized: 'Items seized',
  witnesses: 'Witnesses',
  lab_reference: 'Lab reference',
  exhibit_ids: 'Exhibit IDs',
  findings: 'Findings',
  analyst: 'Analyst',
  deponent: 'Deponent',
  deposition_datetime: 'Deposition date & time',
  statement_summary: 'Statement summary',
  court: 'Court',
  filing_date: 'Filing date',
};

export function isCriticalField(key: string): boolean {
  return (CRITICAL_FIELDS as readonly string[]).includes(key);
}

export function labelForKey(key: string): string {
  if (FIELD_LABELS[key]) return FIELD_LABELS[key];
  const words = key.replace(/_/g, ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** Case-folds a key and joins words with underscores: "FIR Number " → "fir_number". */
export function normalizeKey(key: string): string {
  return key.trim().toLowerCase().replace(/[\s-]+/g, '_');
}

/** Trims and collapses internal whitespace. Values keep their case. */
export function normalizeValue(value: string): string {
  return value.trim().replace(/\s+/g, ' ');
}

export interface ParsedField {
  key: string; // normalized
  rawKey: string;
  rawValue: string;
  value: string; // normalized
  line: number; // 1-based
}

export type ParseResult =
  | { ok: true; fields: ParsedField[]; text: string }
  | { ok: false; reason: string };

export function isTextFile(fileName: string, mimeType: string): boolean {
  return /\.txt$/i.test(fileName) || mimeType === 'text/plain';
}

const KEY_VALUE_LINE = /^\s*([A-Za-z][A-Za-z0-9 _-]*?)\s*:\s?(.*)$/;

/** Parses `Key: Value` lines from plain text. */
export function parseKeyValueText(text: string): ParsedField[] {
  const fields: ParsedField[] = [];
  const seen = new Set<string>();
  text.split(/\r\n|\n|\r/).forEach((line, idx) => {
    const match = KEY_VALUE_LINE.exec(line);
    if (!match) return;
    const key = normalizeKey(match[1]);
    if (seen.has(key)) return;
    seen.add(key);
    fields.push({ key, rawKey: match[1], rawValue: match[2], value: normalizeValue(match[2]), line: idx + 1 });
  });
  return fields;
}

/**
 * Extracts structured fields from a submitted file. Only `.txt` files are
 * parsed; every other format is reported as unparseable.
 */
export function parseFields(fileName: string, mimeType: string, bytes: Uint8Array): ParseResult {
  if (!isTextFile(fileName, mimeType)) {
    return { ok: false, reason: `Structured fields cannot be extracted from ${describeType(fileName, mimeType)} files.` };
  }
  let text: string;
  try {
    text = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    return { ok: false, reason: 'The file is not valid UTF-8 text.' };
  }
  const fields = parseKeyValueText(text);
  if (fields.length === 0) {
    return { ok: false, reason: 'No "Key: Value" lines were found in the text.' };
  }
  return { ok: true, fields, text };
}

function describeType(fileName: string, mimeType: string): string {
  const ext = /\.([a-z0-9]+)$/i.exec(fileName)?.[1];
  if (ext) return `.${ext.toLowerCase()}`;
  return mimeType || 'binary';
}
