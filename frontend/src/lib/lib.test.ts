// @vitest-environment node
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { AuditEntry } from '../types';
import { sha256Hex } from './hash';
import { appendEntries, canonicalJSON, GENESIS_PREV_HASH, verifyChain, type NewEntry } from './ledger';
import { parseFields, parseKeyValueText } from './parseFields';
import { describeDelta, firstDiffOffset, verifyDocument } from './verify';
import { diffLines } from './diff';
import { escapeCsvCell, toCsv } from './csv';

const fixture = (name: string) => new Uint8Array(readFileSync(resolve(__dirname, '../../public/fixtures', name)));

const original = fixture('FIR_214_2026_original.txt');
const reformatted = fixture('FIR_214_2026_reformatted.txt');
const altered = fixture('FIR_214_2026_court_copy_altered.txt');

async function sealedFrom(bytes: Uint8Array) {
  const text = new TextDecoder().decode(bytes);
  return {
    sha256: await sha256Hex(bytes),
    fields: parseKeyValueText(text).map((f) => ({ key: f.key, value: f.value })),
    bytes,
  };
}

async function submit(fileName: string, bytes: Uint8Array, mimeType = 'text/plain') {
  return { fileName, mimeType, bytes, sha256: await sha256Hex(bytes) };
}

describe('sha256Hex', () => {
  it('matches the known digest of "abc"', async () => {
    expect(await sha256Hex('abc')).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
  });
});

describe('verifyDocument', () => {
  it('reports the original fixture as IDENTICAL to itself', async () => {
    const result = verifyDocument({ sealed: await sealedFrom(original), submitted: await submit('FIR_214_2026_original.txt', original) });
    expect(result.verdict).toBe('IDENTICAL');
    expect(result.firstDiffOffset).toBeNull();
    expect(result.fields.every((f) => f.status === 'MATCH')).toBe(true);
  });

  it('reports the reformatted fixture as EQUIVALENT and lists what was normalized', async () => {
    const result = verifyDocument({ sealed: await sealedFrom(original), submitted: await submit('FIR_214_2026_reformatted.txt', reformatted) });
    expect(result.verdict).toBe('EQUIVALENT');
    expect(result.fields.some((f) => f.status === 'CHANGED')).toBe(false);
    expect(result.normalizedDifferences).toContain('Line order differs from the sealed original');
    expect(result.normalizedDifferences.some((d) => d.includes('key written as "FIR_NUMBER"'))).toBe(true);
    expect(result.firstDiffOffset).toBe(0);
  });

  it('reports the altered court copy as MATERIALLY_ALTERED with a +2 days date delta', async () => {
    const result = verifyDocument({
      sealed: await sealedFrom(original),
      submitted: await submit('FIR_214_2026_court_copy_altered.txt', altered),
    });
    expect(result.verdict).toBe('MATERIALLY_ALTERED');
    const changed = result.fields.filter((f) => f.status === 'CHANGED');
    expect(changed).toHaveLength(1);
    expect(changed[0].key).toBe('incident_datetime');
    expect(changed[0].critical).toBe(true);
    expect(changed[0].delta).toBe('Date shifted +2 days');
    // Critical changes are listed first.
    expect(result.fields[0].key).toBe('incident_datetime');

    // The offset is the real first differing byte: the day digit "2" → "4".
    const expected = new TextDecoder().decode(original).indexOf('12/08/2026') + 1;
    expect(result.firstDiffOffset).toBe(expected);
    expect(original[expected]).toBe('2'.charCodeAt(0));
    expect(altered[expected]).toBe('4'.charCodeAt(0));
  });

  it('reports a binary file as INCONCLUSIVE', async () => {
    const binary = new Uint8Array([0x25, 0x50, 0x44, 0x46, 0x2d, 0x31, 0x2e, 0x37, 0x0a, 0xff, 0x00]);
    const result = verifyDocument({ sealed: await sealedFrom(original), submitted: await submit('scan.pdf', binary, 'application/pdf') });
    expect(result.verdict).toBe('INCONCLUSIVE');
    expect(result.fields).toHaveLength(0);
    expect(result.summary).toMatch(/could not be extracted/);
  });

  it('treats a missing field as a material change', async () => {
    const text = new TextDecoder().decode(original).replace(/^accused:.*\n/m, '');
    const bytes = new TextEncoder().encode(text);
    const result = verifyDocument({ sealed: await sealedFrom(original), submitted: await submit('x.txt', bytes) });
    expect(result.verdict).toBe('MATERIALLY_ALTERED');
    expect(result.fields.find((f) => f.key === 'accused')?.status).toBe('REMOVED');
  });
});

describe('describeDelta', () => {
  it('describes date, time, list and text changes', () => {
    expect(describeDelta('12/08/2026 21:30 IST', '10/08/2026 21:30 IST')).toBe('Date shifted -2 days');
    expect(describeDelta('12/08/2026 21:30 IST', '12/08/2026 23:30 IST')).toBe('Time shifted +2 hours');
    expect(describeDelta('BNS 303, BNS 317(2)', 'BNS 303')).toBe('Removed BNS 317(2)');
    expect(describeDelta('Suresh Kumar Verma', 'Suresh Kumar Varma')).toBe('Text edited (1 character replaced by 1)');
  });
});

describe('firstDiffOffset', () => {
  it('handles equal, differing and prefix arrays', () => {
    expect(firstDiffOffset(new Uint8Array([1, 2, 3]), new Uint8Array([1, 2, 3]))).toBeNull();
    expect(firstDiffOffset(new Uint8Array([1, 2, 3]), new Uint8Array([1, 9, 3]))).toBe(1);
    expect(firstDiffOffset(new Uint8Array([1, 2]), new Uint8Array([1, 2, 3]))).toBe(2);
  });
});

describe('parseFields', () => {
  it('parses Key: Value lines and case-folds keys', () => {
    const result = parseFields('FIR_214_2026_reformatted.txt', 'text/plain', reformatted);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.fields.map((f) => f.key)).toContain('incident_datetime');
      expect(result.fields.find((f) => f.key === 'accused')?.value).toBe('Unknown persons (approx. 2)');
    }
  });

  it('rejects non-text files', () => {
    expect(parseFields('photo.png', 'image/png', new Uint8Array([0x89, 0x50])).ok).toBe(false);
  });
});

describe('ledger', () => {
  const inputs: NewEntry[] = Array.from({ length: 5 }, (_, i) => ({
    timestamp: `2026-10-0${i + 1}T10:00:00+05:30`,
    actor: 'Insp. K. Rao',
    role: 'IO',
    action: 'DOCUMENT_SEALED',
    target: `DOC-000${i + 1}`,
    details: `Sealed document ${i + 1}`,
    device: 'Test runner',
    station: 'Central Police Station',
    caseId: 'CR-2026-0891',
  }));

  it('canonicalises JSON with sorted keys', () => {
    expect(canonicalJSON({ b: 1, a: { d: 2, c: [3, { f: 4, e: 5 }] } })).toBe('{"a":{"c":[3,{"e":5,"f":4}],"d":2},"b":1}');
  });

  it('builds a valid chain starting from 64 zeros', async () => {
    const chain = await appendEntries([], inputs);
    expect(chain[0].prevHash).toBe(GENESIS_PREV_HASH);
    expect(chain[1].prevHash).toBe(chain[0].entryHash);
    const result = await verifyChain(chain);
    expect(result).toMatchObject({ ok: true, entriesChecked: 5, headHash: chain[4].entryHash, brokenAtSeq: null });
  });

  it('detects a tampered entry at the right sequence number', async () => {
    const chain: AuditEntry[] = await appendEntries([], inputs);
    chain[2] = { ...chain[2], details: 'Edited after the fact' };
    const result = await verifyChain(chain);
    expect(result.ok).toBe(false);
    expect(result.brokenAtSeq).toBe(3);
    expect(result.entriesChecked).toBe(3);
  });

  it('detects a re-hashed entry through the broken link that follows it', async () => {
    const chain: AuditEntry[] = await appendEntries([], inputs);
    const forged = await appendEntries(chain.slice(0, 1), [{ ...inputs[1], details: 'Forged' }]);
    chain[1] = forged[1];
    const result = await verifyChain(chain);
    expect(result.brokenAtSeq).toBe(3);
  });
});

describe('diffLines', () => {
  it('pairs a single mutated line and marks only the changed characters', () => {
    const rows = diffLines('a\nincident: 12/08\nc\n', 'a\nincident: 14/08\nc\n');
    expect(rows.map((r) => r.kind)).toEqual(['same', 'changed', 'same']);
    const changed = rows[1];
    if (changed.kind !== 'changed') throw new Error('expected changed row');
    expect(changed.leftSegments.filter((s) => s.changed).map((s) => s.text)).toEqual(['2']);
    expect(changed.rightSegments.filter((s) => s.changed).map((s) => s.text)).toEqual(['4']);
  });
});

describe('csv', () => {
  it('quotes and neutralises formulas', () => {
    expect(escapeCsvCell('a,b')).toBe('"a,b"');
    expect(escapeCsvCell('say "hi"')).toBe('"say ""hi"""');
    expect(escapeCsvCell('=SUM(A1)')).toBe("'=SUM(A1)");
    expect(toCsv([{ a: 1 }], [{ header: 'A', value: (r) => r.a }])).toBe('A\r\n1\r\n');
  });
});
