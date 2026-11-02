// @vitest-environment node
import { describe, expect, it } from 'vitest';
import type { DocumentType } from '../types';
import { generateMockOcrFields } from './mockOcr';

const TYPES: DocumentType[] = ['FIR', 'SEIZURE_MEMO', 'FORENSIC_LAB_REPORT', 'WITNESS_DEPOSITION', 'CHARGE_SHEET'];
const HASHES = ['0'.repeat(64), 'f'.repeat(64), 'a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f90'];

describe('generateMockOcrFields', () => {
  it('is deterministic for the same hash and type', () => {
    expect(generateMockOcrFields('FIR', HASHES[2])).toEqual(generateMockOcrFields('FIR', HASHES[2]));
  });

  it('always includes at least one field below 90% confidence', () => {
    for (const type of TYPES) {
      for (const hash of HASHES) {
        const fields = generateMockOcrFields(type, hash);
        expect(fields.length).toBeGreaterThan(0);
        expect(fields.some((f) => (f.confidence ?? 100) < 90)).toBe(true);
        expect(fields.every((f) => f.confirmedByUser === false && f.value.length > 0)).toBe(true);
      }
    }
  });
});
