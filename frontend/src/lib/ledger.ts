import type { AuditEntry, AuditEntryBody } from '../types';
import { sha256Hex } from './hash';

export const GENESIS_PREV_HASH = '0'.repeat(64);

type Json = string | number | boolean | null | Json[] | { [key: string]: Json };

/** Deterministic JSON: object keys sorted, no whitespace, undefined values dropped. */
export function canonicalJSON(value: unknown): string {
  return JSON.stringify(sortKeys(value));
}

function sortKeys(value: unknown): Json {
  if (value === null || typeof value !== 'object') return value as Json;
  if (Array.isArray(value)) return value.map(sortKeys);
  const out: { [key: string]: Json } = {};
  for (const key of Object.keys(value).sort()) {
    const v = (value as Record<string, unknown>)[key];
    if (v !== undefined) out[key] = sortKeys(v);
  }
  return out;
}

/** entryHash = SHA-256(prevHash + canonicalJSON(entry without entryHash)) */
export function computeEntryHash(body: AuditEntryBody): Promise<string> {
  return sha256Hex(body.prevHash + canonicalJSON(body));
}

export function stripHash(entry: AuditEntry): AuditEntryBody {
  const { entryHash: _ignored, ...body } = entry;
  return body;
}

export type NewEntry = Omit<AuditEntryBody, 'seq' | 'prevHash'>;

/** Builds the next entry for `chain`. Does not mutate the chain. */
export async function buildEntry(chain: readonly AuditEntry[], input: NewEntry): Promise<AuditEntry> {
  const head = chain[chain.length - 1];
  const body: AuditEntryBody = {
    ...input,
    seq: head ? head.seq + 1 : 1,
    prevHash: head ? head.entryHash : GENESIS_PREV_HASH,
  };
  return { ...body, entryHash: await computeEntryHash(body) };
}

export async function appendEntries(chain: readonly AuditEntry[], inputs: NewEntry[]): Promise<AuditEntry[]> {
  const out = [...chain];
  for (const input of inputs) {
    out.push(await buildEntry(out, input));
  }
  return out;
}

export interface ChainVerification {
  ok: boolean;
  entriesChecked: number;
  headHash: string;
  brokenAtSeq: number | null;
  reason: string | null;
}

/** Recomputes every hash and link in the chain, stopping at the first break. */
export async function verifyChain(chain: readonly AuditEntry[]): Promise<ChainVerification> {
  let expectedPrev = GENESIS_PREV_HASH;
  for (let i = 0; i < chain.length; i++) {
    const entry = chain[i];
    const fail = (reason: string): ChainVerification => ({
      ok: false,
      entriesChecked: i + 1,
      headHash: chain[chain.length - 1].entryHash,
      brokenAtSeq: entry.seq,
      reason,
    });

    if (entry.seq !== i + 1) return fail(`Expected sequence #${i + 1}, found #${entry.seq}`);
    if (entry.prevHash !== expectedPrev) return fail('prevHash does not match the previous entry hash');
    const recomputed = await computeEntryHash(stripHash(entry));
    if (recomputed !== entry.entryHash) return fail('Stored entry hash does not match its contents');
    expectedPrev = entry.entryHash;
  }
  return {
    ok: true,
    entriesChecked: chain.length,
    headHash: chain.length ? chain[chain.length - 1].entryHash : GENESIS_PREV_HASH,
    brokenAtSeq: null,
    reason: null,
  };
}
