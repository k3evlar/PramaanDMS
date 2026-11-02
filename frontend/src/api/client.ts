import type { AuditEntry, UserSession } from '../types';
import { buildEntry, type NewEntry } from '../lib/ledger';
import { nowIST } from '../lib/format';
import { buildSeed, deviceFor, type FixtureLoader } from '../mocks/seed';
import { DEFAULT_SETTINGS, useDbStore, type DbData } from '../store/dbStore';
import { useSessionStore } from '../store/sessionStore';

export class ApiError extends Error {
  constructor(
    message: string,
    /** HTTP status: the mock uses 400, 403, 404 and 409; the live backend can answer any. */
    public readonly status: number = 400,
    /** The backend's error code, for example "not_a_member" (live mode only). */
    public readonly code: string = ''
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

const IS_TEST = import.meta.env.MODE === 'test';

/** Every API call waits 150–400 ms so pages handle loading states like a real backend. */
export function latency(): Promise<void> {
  if (IS_TEST) return Promise.resolve();
  const ms = 150 + Math.floor(Math.random() * 250);
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export const browserFixtureLoader: FixtureLoader = async (name) => {
  const res = await fetch(`${import.meta.env.BASE_URL}fixtures/${name}`);
  if (!res.ok) throw new Error(`Could not load fixture ${name} (HTTP ${res.status})`);
  return new Uint8Array(await res.arrayBuffer());
};

let fixtureLoader: FixtureLoader = browserFixtureLoader;
let seeding: Promise<void> | null = null;

/** Tests swap in a filesystem loader. */
export function setFixtureLoader(loader: FixtureLoader): void {
  fixtureLoader = loader;
}

export async function seedDatabase(): Promise<void> {
  const { lastIntegrityCheck, ...seed } = await buildSeed(fixtureLoader);
  useDbStore.getState().replace({ ...seed, settings: { ...DEFAULT_SETTINGS, lastIntegrityCheck }, uploadDraft: null });
}

/** Returns the database, seeding it on first use. */
export async function getDb(): Promise<DbData> {
  const existing = useDbStore.getState().data;
  if (existing) return existing;
  if (!seeding) {
    seeding = seedDatabase().finally(() => {
      seeding = null;
    });
  }
  await seeding;
  const data = useDbStore.getState().data;
  if (!data) throw new Error('Seeding failed');
  return data;
}

export function commit(updater: (data: DbData) => DbData): void {
  useDbStore.getState().update(updater);
}

export function currentUser(): UserSession {
  return useSessionStore.getState().currentUser;
}

export function deviceForUser(user: UserSession): string {
  return deviceFor(user.name);
}

let ledgerLock: Promise<unknown> = Promise.resolve();

/**
 * Appends entries to the ledger. Appends are serialised so concurrent calls
 * cannot fork the chain. `apply` can update other tables in the same commit,
 * using the new entries' sequence numbers.
 */
export function appendLedger(
  inputs: Array<Omit<NewEntry, 'timestamp' | 'device' | 'actor' | 'role'> & Partial<Pick<NewEntry, 'timestamp' | 'actor' | 'role' | 'device'>>>,
  apply?: (data: DbData, entries: AuditEntry[]) => DbData
): Promise<AuditEntry[]> {
  const run = async () => {
    const db = await getDb();
    const user = currentUser();
    const chain = [...db.audit];
    const created: AuditEntry[] = [];
    for (const input of inputs) {
      const next = await buildEntry(chain, {
        timestamp: input.timestamp ?? nowIST(),
        actor: input.actor ?? user.name,
        role: input.role ?? user.role,
        device: input.device ?? deviceForUser(user),
        action: input.action,
        target: input.target,
        details: input.details,
        station: input.station,
        caseId: input.caseId,
      });
      chain.push(next);
      created.push(next);
    }
    commit((d) => {
      const withLedger = { ...d, audit: [...d.audit, ...created] };
      return apply ? apply(withLedger, created) : withLedger;
    });
    return created;
  };
  const result = ledgerLock.then(run, run);
  ledgerLock = result.catch(() => undefined);
  return result;
}

export function paginate<T>(items: T[], page: number, pageSize: number): { items: T[]; total: number; page: number; pageCount: number } {
  const pageCount = Math.max(1, Math.ceil(items.length / pageSize));
  const safePage = Math.min(Math.max(1, page), pageCount);
  return {
    items: items.slice((safePage - 1) * pageSize, safePage * pageSize),
    total: items.length,
    page: safePage,
    pageCount,
  };
}
