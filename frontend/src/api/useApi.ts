import { useCallback, useEffect, useRef, useState } from 'react';
import { useDbRevision } from '../store/dbStore';
import { useSessionStore } from '../store/sessionStore';
import { ApiError } from './client';

export interface ApiState<T> {
  data: T | undefined;
  error: ApiError | Error | null;
  /** True only for the first load (or after deps change); background refreshes keep showing data. */
  loading: boolean;
  reload: () => void;
}

/**
 * Runs an API call and re-runs it when `deps` change, when the role changes,
 * or (silently) when the mock database is written to.
 */
export function useApi<T>(fn: () => Promise<T>, deps: React.DependencyList): ApiState<T> {
  const [data, setData] = useState<T | undefined>(undefined);
  const [error, setError] = useState<ApiError | Error | null>(null);
  const [loading, setLoading] = useState(true);
  const [nonce, setNonce] = useState(0);
  const revision = useDbRevision();
  const role = useSessionStore((s) => s.currentUser.role);
  const fnRef = useRef(fn);
  fnRef.current = fn;

  // Hard reload: deps, role or explicit reload.
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    fnRef.current().then(
      (result) => {
        if (cancelled) return;
        setData(result);
        setLoading(false);
      },
      (err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err : new Error(String(err)));
        setLoading(false);
      }
    );
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, role, nonce]);

  // Soft refresh on database writes.
  const firstRevision = useRef(revision);
  useEffect(() => {
    if (revision === firstRevision.current) return;
    let cancelled = false;
    fnRef.current().then(
      (result) => {
        if (!cancelled) {
          setData(result);
          setError(null);
        }
      },
      () => undefined
    );
    return () => {
      cancelled = true;
    };
  }, [revision]);

  const reload = useCallback(() => setNonce((n) => n + 1), []);
  return { data, error, loading, reload };
}

export function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : 'Something went wrong.';
}

export function isForbidden(err: unknown): boolean {
  return err instanceof ApiError && err.status === 403;
}

export function isNotFound(err: unknown): boolean {
  return err instanceof ApiError && err.status === 404;
}
