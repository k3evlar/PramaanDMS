import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import type { AppSettings, UploadDraft } from '../types';
import type { SeedData } from '../mocks/seed';

export interface DbData extends Omit<SeedData, 'lastIntegrityCheck'> {
  settings: AppSettings;
  uploadDraft: UploadDraft | null;
}

interface DbState {
  data: DbData | null;
  /** Bumped on every write so views can refresh. Not persisted. */
  revision: number;
  replace: (data: DbData | null) => void;
  update: (updater: (data: DbData) => DbData) => void;
}

export const DEFAULT_SETTINGS: AppSettings = {
  ocrConfidenceThreshold: 90,
  lastIntegrityCheck: null,
};

/**
 * The mock database, persisted to localStorage. Only `src/api/*` reads or
 * writes it; pages go through the API.
 */
export const useDbStore = create<DbState>()(
  persist(
    (set) => ({
      data: null,
      revision: 0,
      replace: (data) => set((s) => ({ data, revision: s.revision + 1 })),
      update: (updater) =>
        set((s) => {
          if (!s.data) throw new Error('Database is not initialised');
          return { data: updater(s.data), revision: s.revision + 1 };
        }),
    }),
    {
      name: 'pramaan_db',
      version: 1,
      partialize: (s) => ({ data: s.data }),
    }
  )
);

/** Subscribe to database writes (used by the `useApi` hook). */
export function useDbRevision(): number {
  return useDbStore((s) => s.revision);
}
