// @vitest-environment node
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeAll, describe, expect, it } from 'vitest';
import { sha256Hex } from '../lib/hash';
import { verifyChain } from '../lib/ledger';
import { useDbStore } from '../store/dbStore';
import { useSessionStore } from '../store/sessionStore';
import { getDb, seedDatabase, setFixtureLoader } from './client';
import { sealDocument } from './documents';
import { runVerification } from './verifications';
import { runIntegrityCheck } from './audit';
import { tamperLedgerEntry } from './settings';
import { getDashboardSummary } from './reports';
import { listCases } from './cases';
import { decideAccessRequest } from './access';

const fixturePath = (name: string) => resolve(__dirname, '../../public/fixtures', name);
const fixture = (name: string) => new Uint8Array(readFileSync(fixturePath(name)));

beforeAll(async () => {
  setFixtureLoader(async (name) => fixture(name));
  await seedDatabase();
});

const as = (role: Parameters<ReturnType<typeof useSessionStore.getState>['signIn']>[0]) => useSessionStore.getState().signIn(role);

describe('seed data', () => {
  it('builds a valid hash chain with ~40 entries in the last 30 days', async () => {
    const db = await getDb();
    const chain = await verifyChain(db.audit);
    expect(chain.ok).toBe(true);
    const monthAgo = Date.now() - 30 * 86_400_000;
    const recent = db.audit.filter((e) => new Date(e.timestamp).getTime() >= monthAgo);
    expect(recent.length).toBeGreaterThanOrEqual(35);
    expect(recent.length).toBeLessThanOrEqual(45);
    expect(db.audit[0].prevHash).toBe('0'.repeat(64));
  });

  it('seals the FIR 214 original with its real hash on 12/08/2026 22:10 IST', async () => {
    const db = await getDb();
    const doc = db.documents.find((d) => d.fileName === 'FIR_214_2026_original.txt');
    expect(doc?.sha256).toBe(await sha256Hex(fixture('FIR_214_2026_original.txt')));
    expect(doc?.sealedAt).toBe('2026-08-12T22:10:00+05:30');
    expect(db.audit.find((e) => e.seq === doc?.ledgerSeq)?.target).toBe(doc?.id);
  });

  it('includes one MATERIALLY_ALTERED verification of the court copy', async () => {
    const db = await getDb();
    const altered = db.verifications.filter((v) => v.verdict === 'MATERIALLY_ALTERED');
    expect(altered).toHaveLength(1);
    expect(altered[0].submittedFileName).toBe('FIR_214_2026_court_copy_altered.txt');
    expect(altered[0].fields[0]).toMatchObject({ key: 'incident_datetime', delta: 'Date shifted +2 days' });
  });

  it('has the four cases and pending access requests', async () => {
    const db = await getDb();
    expect(db.cases.map((c) => c.id).sort()).toEqual(['CR-2026-0710', 'CR-2026-0775', 'CR-2026-0840', 'CR-2026-0891']);
    expect(db.accessRequests.filter((r) => r.status === 'PENDING').length).toBeGreaterThan(0);
  });
});

describe('end-to-end flow through the API', () => {
  it('IO sees only own cases; SHO sees all', async () => {
    as('IO');
    expect((await listCases()).items.map((c) => c.id).sort()).toEqual(['CR-2026-0775', 'CR-2026-0891']);
    as('SHO');
    expect((await listCases()).total).toBe(4);
  });

  it('IO gains access to a case after SHO approval', async () => {
    as('SHO');
    const db = await getDb();
    const req = db.accessRequests.find((r) => r.status === 'PENDING' && r.requestedById === 'USR-IO-4491');
    expect(req).toBeDefined();
    await decideAccessRequest(req!.id, 'APPROVED', 'Linked investigation');
    as('IO');
    expect((await listCases()).items.map((c) => c.id)).toContain(req!.caseId);
  });

  it('seals, verifies, and detects ledger tampering at the right entry', async () => {
    as('IO');
    const original = fixture('FIR_214_2026_original.txt');
    const sealed = await sealDocument({
      caseId: 'CR-2026-0891',
      documentType: 'FIR',
      language: 'English',
      fileName: 'FIR_214_2026_original.txt',
      fileSize: original.length,
      mimeType: 'text/plain',
      sha256: await sha256Hex(original),
      textContent: new TextDecoder().decode(original),
      fields: [{ key: 'incident_datetime', label: 'Incident date & time', value: '12/08/2026 21:30 IST', confidence: null }],
    });
    expect(sealed.ledgerSeq).toBe((await getDb()).audit.length);

    as('COURT_CLERK');
    const altered = fixture('FIR_214_2026_court_copy_altered.txt');
    const ver = await runVerification({
      documentId: sealed.id,
      fileName: 'FIR_214_2026_court_copy_altered.txt',
      mimeType: 'text/plain',
      bytes: altered,
      sha256: await sha256Hex(altered),
    });
    expect(ver.verdict).toBe('MATERIALLY_ALTERED');

    as('AUDITOR');
    const before = await runIntegrityCheck();
    expect(before.ok).toBe(true);
    const tampered = await tamperLedgerEntry();
    const after = await runIntegrityCheck();
    expect(after.ok).toBe(false);
    expect(after.brokenAtSeq).toBe(tampered.seq);

    const summary = await getDashboardSummary();
    expect(summary.ledger.lastCheck?.ok).toBe(false);
  });

  it('rejects actions a role is not permitted to perform', async () => {
    as('COURT_CLERK');
    await expect(listCases()).rejects.toMatchObject({ status: 403 });
  });

  it('reset restores the seed', async () => {
    await seedDatabase();
    expect(useDbStore.getState().data?.verifications.filter((v) => v.verdict === 'MATERIALLY_ALTERED')).toHaveLength(1);
  });
});
