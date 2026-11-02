import type { Role } from '../types';
import { useSessionStore } from '../store/sessionStore';
import { ApiError } from './client';

/**
 * Backend role for each role on the sign-in screen. The backend has no Forensic Analyst
 * role; analysts act as Auditors, which see no document data (docs/SCOPE.md section 2).
 */
export const BACKEND_ROLE: Record<Role, 'IO' | 'SUPERVISOR' | 'CLERK' | 'AUDITOR'> = {
  IO: 'IO',
  SHO: 'SUPERVISOR',
  COURT_CLERK: 'CLERK',
  FORENSIC_ANALYST: 'AUDITOR',
  AUDITOR: 'AUDITOR',
};

/** The same origin under /api: nginx forwards it to FastAPI, so no other host is contacted. */
const BASE = '/api';

/**
 * Until real login exists (Phase 16) the backend reads the caller from two headers, and only
 * when PRAMAAN_DEV_IDENTITY=true in a dev or test environment (D82). This is not authentication.
 */
function identity(): Record<string, string> {
  const user = useSessionStore.getState().currentUser;
  return { 'X-Pramaan-User': user.id, 'X-Pramaan-Role': BACKEND_ROLE[user.role] };
}

interface Options {
  method?: 'GET' | 'POST';
  json?: unknown;
  form?: FormData;
}

async function send(path: string, { method = 'GET', json, form }: Options, accept: string): Promise<Response> {
  const headers: Record<string, string> = { Accept: accept, ...identity() };
  let body: BodyInit | undefined;
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  } else if (form) {
    body = form; // the browser sets the multipart boundary
  }
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { method, headers, body });
  } catch {
    throw new ApiError('The server could not be reached. Check your connection and try again.', 503);
  }
  if (!res.ok) throw await toError(res);
  return res;
}

/** Turns the backend's `{error, message}` body into an ApiError with a plain-English message. */
async function toError(res: Response): Promise<ApiError> {
  let code = '';
  let message = '';
  try {
    const body = (await res.json()) as { error?: unknown; message?: unknown };
    code = typeof body.error === 'string' ? body.error : '';
    message = typeof body.message === 'string' ? body.message : '';
  } catch {
    // not JSON (for example a proxy error page): fall back to the status text below
  }
  if (res.status === 401 && code === 'login_unavailable') {
    message = 'Sign-in is not switched on for this server. Set PRAMAAN_DEV_IDENTITY=true in .env (dev only) and restart the stack.';
  }
  return new ApiError(message || `The server answered ${res.status}. Try again.`, res.status, code);
}

export async function http<T>(path: string, options: Options = {}): Promise<T> {
  const res = await send(path, options, 'application/json');
  return (await res.json()) as T;
}

export async function httpBlob(path: string): Promise<Blob> {
  const res = await send(path, {}, 'image/png');
  return res.blob();
}

/** A page preview and the EXIF orientation the server applied to turn it upright (1: none). */
export interface PageImage {
  blob: Blob;
  orientation: number;
}

export async function httpImage(path: string): Promise<PageImage> {
  const res = await send(path, {}, 'image/png');
  const value = Number(res.headers.get('X-Pramaan-Orientation') ?? '1');
  return { blob: await res.blob(), orientation: Number.isInteger(value) && value >= 1 && value <= 8 ? value : 1 };
}
