/**
 * The public check page (Phase 23): no sign-in, no session, no cookies. It only sends the photos and asks for the
 * answer. The answer is one fixed message from the server; nothing else about the document is ever returned.
 */

export type PublicOutcome = 'match' | 'critical_change' | 'minor_change' | 'unreadable' | 'qr_invalid' | 'no_qr' | 'unavailable';

export interface PublicAnswer {
  status: 'working' | 'done';
  outcome?: PublicOutcome;
  message?: string;
  copy_id?: string | null;
}

export class PublicError extends Error {
  readonly status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

const BASE = '/api/public/checks';
const NETWORK = 'The server could not be reached. Check your connection and try again.';

async function readJson<T>(res: Response): Promise<T> {
  let body: unknown = {};
  try {
    body = await res.json();
  } catch {
    // not JSON: a proxy error page
  }
  if (!res.ok) {
    const message = (body as { message?: unknown }).message;
    throw new PublicError(
      typeof message === 'string' && message ? message : `The server answered ${res.status}. Try again.`,
      res.status
    );
  }
  return body as T;
}

/** Sends the pages of one copy (a photo of each page, or one PDF). */
export async function sendPhotos(files: File[]): Promise<{ token: string }> {
  const form = new FormData();
  for (const f of files) form.append('files', f, f.name);
  try {
    return await readJson<{ token: string }>(
      await fetch(BASE, { method: 'POST', body: form, credentials: 'omit' })
    );
  } catch (err) {
    if (err instanceof PublicError) throw err;
    throw new PublicError(NETWORK, 503);
  }
}

export async function getAnswer(token: string): Promise<PublicAnswer> {
  try {
    return await readJson<PublicAnswer>(
      await fetch(`${BASE}/${encodeURIComponent(token)}`, { credentials: 'omit' })
    );
  } catch (err) {
    if (err instanceof PublicError) throw err;
    throw new PublicError(NETWORK, 503);
  }
}
