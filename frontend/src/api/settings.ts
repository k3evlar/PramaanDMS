import type { AppSettings } from '../types';
import { ApiError, appendLedger, commit, currentUser, getDb, latency, seedDatabase } from './client';

export async function getSettings(): Promise<AppSettings> {
  await latency();
  return (await getDb()).settings;
}

export async function updateOcrThreshold(threshold: number): Promise<AppSettings> {
  await latency();
  if (!Number.isInteger(threshold) || threshold < 50 || threshold > 100) {
    throw new ApiError('The threshold must be a whole number between 50 and 100.');
  }
  const user = currentUser();
  const db = await getDb();
  if (db.settings.ocrConfidenceThreshold === threshold) return db.settings;
  let next = db.settings;
  await appendLedger(
    [{ action: 'SETTINGS_UPDATED', target: 'SETTINGS', details: `OCR confidence threshold set to ${threshold}%.`, station: user.station, caseId: null }],
    (data) => {
      next = { ...data.settings, ocrConfidenceThreshold: threshold };
      return { ...data, settings: next };
    }
  );
  return next;
}

/** Demo tool: discards all changes and rebuilds the seed dataset. */
export async function resetDemoData(): Promise<void> {
  await latency();
  await seedDatabase();
}

/**
 * Demo tool: rewrites the details of one stored ledger entry without
 * re-hashing it, so the next integrity check fails at that entry.
 * Targets the seeded MATERIALLY_ALTERED verification when present.
 */
export async function tamperLedgerEntry(): Promise<{ seq: number; before: string; after: string }> {
  await latency();
  const db = await getDb();
  const victim =
    db.audit.find((e) => e.action === 'VERIFICATION_EXECUTED' && e.details.endsWith('MATERIALLY_ALTERED.')) ??
    db.audit[Math.floor(db.audit.length / 2)];
  const before = victim.details;
  const after = before.includes('MATERIALLY_ALTERED')
    ? before.replace('MATERIALLY_ALTERED', 'IDENTICAL')
    : `${before} [edited]`;
  commit((d) => ({
    ...d,
    audit: d.audit.map((e) => (e.seq === victim.seq ? { ...e, details: after } : e)),
  }));
  return { seq: victim.seq, before, after };
}
