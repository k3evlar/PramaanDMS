import type { BackendRoleName, Role, UserSession } from '../types';
import { useSessionStore } from '../store/sessionStore';
import { ApiError } from './client';

/**
 * Backend role for each role on the sign-in screen. The backend has no Forensic Analyst
 * role; analysts act as Auditors, which see no document data (docs/SCOPE.md section 2).
 */
export const BACKEND_ROLE: Record<Role, BackendRoleName> = {
  IO: 'IO',
  SHO: 'SUPERVISOR',
  COURT_CLERK: 'CLERK',
  FORENSIC_ANALYST: 'AUDITOR',
  AUDITOR: 'AUDITOR',
};

/** The backend role of the signed-in account: the real one in live mode (it can be ADMIN), else the mapped one. */
export const backendRoleOf = (user: Pick<UserSession, 'role' | 'backendRole'>): BackendRoleName =>
  user.backendRole ?? BACKEND_ROLE[user.role];

/** The same origin under /api: nginx forwards it to FastAPI, so no other host is contacted. */
const BASE = '/api';

/**
 * Sign-in (Phase 16): the session lives in an HttpOnly cookie the browser sends by itself, so no
 * identity is added here. Every request carries `X-Pramaan-CSRF: 1`; the server refuses a
 * state-changing request with the cookie but without it (a page on another site cannot add it).
 */
const CSRF_HEADER = { 'X-Pramaan-CSRF': '1' };

/** Codes that mean "no signed-in session": the app goes back to the sign-in screen. */
const SIGNED_OUT_CODES = new Set(['unauthenticated', 'session_expired']);

interface Options {
  method?: 'GET' | 'POST';
  json?: unknown;
  form?: FormData;
}

async function send(
  path: string,
  { method = 'GET', json, form }: Options,
  accept: string
): Promise<Response> {
  const headers: Record<string, string> = { Accept: accept, ...CSRF_HEADER };
  let body: BodyInit | undefined;
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  } else if (form) {
    body = form; // the browser sets the multipart boundary
  }
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { method, headers, body, credentials: 'same-origin' });
  } catch {
    throw new ApiError(
      'The server could not be reached. Check your connection and try again.',
      503
    );
  }
  if (!res.ok) {
    const err = await toError(res);
    if (res.status === 401 && SIGNED_OUT_CODES.has(err.code) && !path.startsWith('/auth/')) {
      useSessionStore.getState().signOut(); // the session ended on the server: show the sign-in screen
    }
    throw err;
  }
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
  return new ApiError(message || `The server answered ${res.status}. Try again.`, res.status, code);
}

export async function http<T>(path: string, options: Options = {}): Promise<T> {
  const res = await send(path, options, 'application/json');
  return (await res.json()) as T;
}

/** A file the server sends (a PDF): its bytes and the file name it suggests. */
export async function httpFile(path: string, accept = 'application/pdf'): Promise<{ blob: Blob; name: string }> {
  const res = await send(path, {}, accept);
  const m = /filename="([^"]{1,120})"/.exec(res.headers.get('Content-Disposition') ?? '');
  return { blob: await res.blob(), name: m ? m[1] : 'download.pdf' };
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
  return {
    blob: await res.blob(),
    orientation: Number.isInteger(value) && value >= 1 && value <= 8 ? value : 1,
  };
}
