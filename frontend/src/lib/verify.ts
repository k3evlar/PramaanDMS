import type { FieldComparison, Verdict } from '../types';
import { isCriticalField, labelForKey, normalizeValue, parseFields, type ParsedField } from './parseFields';

export interface VerifyInput {
  sealed: {
    sha256: string;
    /** Fields captured at sealing time, in their sealed order. */
    fields: { key: string; value: string }[];
    /** Original bytes, when retained (text documents). Needed for the byte offset. */
    bytes: Uint8Array | null;
  };
  submitted: {
    fileName: string;
    mimeType: string;
    bytes: Uint8Array;
    sha256: string;
  };
}

export interface VerifyOutcome {
  verdict: Verdict;
  summary: string;
  firstDiffOffset: number | null;
  fields: FieldComparison[];
  normalizedDifferences: string[];
  submittedText: string | null;
}

/** Index of the first differing byte, or null when the arrays are equal. */
export function firstDiffOffset(a: Uint8Array, b: Uint8Array): number | null {
  const n = Math.min(a.length, b.length);
  for (let i = 0; i < n; i++) {
    if (a[i] !== b[i]) return i;
  }
  return a.length === b.length ? null : n;
}

/**
 * Deterministic verdict for a submitted copy against a sealed original.
 * Pure: the caller supplies both hashes.
 */
export function verifyDocument({ sealed, submitted }: VerifyInput): VerifyOutcome {
  const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

  if (submitted.sha256 === sealed.sha256) {
    return {
      verdict: 'IDENTICAL',
      summary: `SHA-256 digests match. All ${plural(submitted.bytes.length, 'byte')} are identical to the sealed original.`,
      firstDiffOffset: null,
      fields: sealed.fields.map((f) => ({
        key: f.key,
        label: labelForKey(f.key),
        critical: isCriticalField(f.key),
        original: f.value,
        submitted: f.value,
        status: 'MATCH',
        delta: 'Byte-identical',
      })),
      normalizedDifferences: [],
      submittedText: decodeText(submitted.bytes),
    };
  }

  const offset = sealed.bytes ? firstDiffOffset(sealed.bytes, submitted.bytes) : null;
  const parsed = parseFields(submitted.fileName, submitted.mimeType, submitted.bytes);

  if (!parsed.ok) {
    return {
      verdict: 'INCONCLUSIVE',
      summary: `The SHA-256 digests differ, but structured fields could not be extracted from the submitted file. ${parsed.reason} Compare the documents manually.`,
      firstDiffOffset: offset,
      fields: [],
      normalizedDifferences: [],
      submittedText: null,
    };
  }

  const submittedByKey = new Map<string, ParsedField>(parsed.fields.map((f) => [f.key, f]));
  const sealedKeys = new Set(sealed.fields.map((f) => f.key));
  const comparisons: FieldComparison[] = [];
  const normalizedDifferences: string[] = [];

  for (const original of sealed.fields) {
    const sub = submittedByKey.get(original.key);
    const base = {
      key: original.key,
      label: labelForKey(original.key),
      critical: isCriticalField(original.key),
      original: original.value,
    };
    if (!sub) {
      comparisons.push({ ...base, submitted: null, status: 'REMOVED', delta: 'Field missing from submitted copy' });
      continue;
    }
    if (normalizeValue(original.value) === sub.value) {
      const notes: string[] = [];
      if (sub.rawKey !== original.key) notes.push(`key written as "${sub.rawKey}"`);
      if (sub.rawValue !== original.value) notes.push('whitespace differs');
      if (notes.length) normalizedDifferences.push(`${base.label}: ${notes.join(', ')}`);
      comparisons.push({
        ...base,
        submitted: sub.rawValue,
        status: notes.length ? 'NORMALIZED' : 'MATCH',
        delta: notes.length ? `Normalized (${notes.join(', ')})` : 'No change',
      });
    } else {
      comparisons.push({ ...base, submitted: sub.rawValue, status: 'CHANGED', delta: describeDelta(original.value, sub.value) });
    }
  }

  for (const sub of parsed.fields) {
    if (sealedKeys.has(sub.key)) continue;
    comparisons.push({
      key: sub.key,
      label: labelForKey(sub.key),
      critical: isCriticalField(sub.key),
      original: null,
      submitted: sub.rawValue,
      status: 'ADDED',
      delta: 'Field not present in sealed original',
    });
  }

  const sealedOrder = sealed.fields.map((f) => f.key).filter((k) => submittedByKey.has(k));
  const submittedOrder = parsed.fields.map((f) => f.key).filter((k) => sealedKeys.has(k));
  if (sealedOrder.join('|') !== submittedOrder.join('|')) {
    normalizedDifferences.unshift('Line order differs from the sealed original');
  }
  if (sealed.bytes) {
    const sealedText = decodeText(sealed.bytes);
    if (sealedText !== null) {
      if (sealedText.includes('\r\n') !== parsed.text.includes('\r\n')) {
        normalizedDifferences.push('Line endings differ (CRLF vs LF)');
      }
      if (/\n$/.test(sealedText) !== /\n$/.test(parsed.text)) {
        normalizedDifferences.push('Trailing newline differs');
      }
    }
  }

  const material = comparisons.filter((c) => c.status === 'CHANGED' || c.status === 'ADDED' || c.status === 'REMOVED');
  const ordered = orderComparisons(comparisons);

  if (material.length === 0) {
    return {
      verdict: 'EQUIVALENT',
      summary: `The files are not byte-identical, but all ${plural(comparisons.length, 'field')} match after normalization (trimming, whitespace, key case). ${plural(normalizedDifferences.length, 'formatting difference')} normalized away.`,
      firstDiffOffset: offset,
      fields: ordered,
      normalizedDifferences,
      submittedText: parsed.text,
    };
  }

  const critical = material.filter((c) => c.critical);
  const lead = critical[0] ?? material[0];
  return {
    verdict: 'MATERIALLY_ALTERED',
    summary: `${plural(material.length, 'field')} ${material.length === 1 ? 'differs' : 'differ'} from the sealed original${
      critical.length ? `, including ${plural(critical.length, 'critical field')}` : ''
    }. ${lead.label}: ${lead.delta}.`,
    firstDiffOffset: offset,
    fields: ordered,
    normalizedDifferences,
    submittedText: parsed.text,
  };
}

/** Critical changes first, then other changes, then unchanged fields in their original order. */
function orderComparisons(rows: FieldComparison[]): FieldComparison[] {
  const rank = (c: FieldComparison) => {
    const changed = c.status === 'CHANGED' || c.status === 'ADDED' || c.status === 'REMOVED';
    if (changed && c.critical) return 0;
    if (changed) return 1;
    return 2;
  };
  return rows.map((row, idx) => ({ row, idx })).sort((a, b) => rank(a.row) - rank(b.row) || a.idx - b.idx).map((x) => x.row);
}

function decodeText(bytes: Uint8Array): string | null {
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    return null;
  }
}

const DATE_TIME = /^(\d{1,2})\/(\d{1,2})\/(\d{4})(?:\s+(\d{1,2}):(\d{2}))?/;

function parseIndianDate(value: string): number | null {
  const m = DATE_TIME.exec(value.trim());
  if (!m) return null;
  const [, d, mo, y, h = '0', mi = '0'] = m;
  const t = Date.UTC(Number(y), Number(mo) - 1, Number(d), Number(h), Number(mi));
  return Number.isNaN(t) ? null : t;
}

function signed(n: number): string {
  return n > 0 ? `+${n}` : String(n);
}

/** Human-readable summary of how a value changed. */
export function describeDelta(original: string, submitted: string): string {
  const a = normalizeValue(original);
  const b = normalizeValue(submitted);

  const ta = parseIndianDate(a);
  const tb = parseIndianDate(b);
  if (ta !== null && tb !== null) {
    const minutes = Math.round((tb - ta) / 60_000);
    if (minutes === 0) return 'Date unchanged; surrounding text differs';
    const days = Math.trunc(minutes / 1440);
    const rest = minutes - days * 1440;
    const unit = (n: number, w: string) => `${signed(n)} ${w}${Math.abs(n) === 1 ? '' : 's'}`;
    if (rest === 0) return `Date shifted ${unit(days, 'day')}`;
    if (days === 0) {
      const h = Math.trunc(rest / 60);
      const m = rest - h * 60;
      return `Time shifted ${m === 0 ? unit(h, 'hour') : `${signed(rest)} min`}`;
    }
    return `Shifted ${unit(days, 'day')} ${Math.abs(rest)} min`;
  }

  if (a.includes(',') || b.includes(',')) {
    const listA = a.split(',').map((s) => s.trim()).filter(Boolean);
    const listB = b.split(',').map((s) => s.trim()).filter(Boolean);
    const added = listB.filter((x) => !listA.includes(x));
    const removed = listA.filter((x) => !listB.includes(x));
    if (added.length || removed.length) {
      const parts: string[] = [];
      if (added.length) parts.push(`added ${added.join(', ')}`);
      if (removed.length) parts.push(`removed ${removed.join(', ')}`);
      const text = parts.join('; ');
      return text.charAt(0).toUpperCase() + text.slice(1);
    }
    return 'Items reordered';
  }

  const na = Number(a);
  const nb = Number(b);
  if (a !== '' && b !== '' && !Number.isNaN(na) && !Number.isNaN(nb)) {
    return `Changed by ${signed(nb - na)}`;
  }

  if (a.toLowerCase() === b.toLowerCase()) return 'Letter case changed';

  let prefix = 0;
  while (prefix < a.length && prefix < b.length && a[prefix] === b[prefix]) prefix++;
  let suffix = 0;
  while (
    suffix < a.length - prefix &&
    suffix < b.length - prefix &&
    a[a.length - 1 - suffix] === b[b.length - 1 - suffix]
  ) {
    suffix++;
  }
  const removed = a.length - prefix - suffix;
  const inserted = b.length - prefix - suffix;
  return `Text edited (${removed} character${removed === 1 ? '' : 's'} replaced by ${inserted})`;
}
