import { afterEach, beforeEach, vi } from 'vitest';
import { render } from '@testing-library/react';
import { RouterProvider, createMemoryRouter, type RouteObject } from 'react-router-dom';
import { PRESET_USERS, useSessionStore } from '../store/sessionStore';
import type { BackendRoleName, Role } from '../types';

/** A reply of the fake backend: JSON by default, or a file (a PDF) or an image. */
export interface Reply {
  status?: number;
  body?: unknown;
  file?: { name: string; text?: string };
  image?: boolean;
}
export type Handler = (init: RequestInit & { url: string }) => Reply;
export interface Call {
  method: string;
  url: string;
  body: unknown;
}
export interface Fake {
  routes: Record<string, Handler>;
  calls: Call[];
  /** Every call whose "METHOD url" starts with the text. */
  called: (prefix: string) => Call[];
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

/**
 * Registers a fake `fetch` for each test. Routes are written "GET /api/path?query" and an unknown route answers 404, so a
 * screen that asks for something the test did not expect fails loudly.
 */
export function installFakeBackend(): Fake {
  const fake: Fake = {
    routes: {},
    calls: [],
    called: (prefix) => fake.calls.filter((c) => `${c.method} ${c.url}`.startsWith(prefix)),
  };
  beforeEach(() => {
    fake.routes = {};
    fake.calls = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init: RequestInit = {}) => {
        const method = init.method ?? 'GET';
        fake.calls.push({ method, url, body: init.body });
        const h = fake.routes[`${method} ${url}`];
        if (!h) return json(404, { error: 'not_found', message: `No fake route for ${method} ${url}` });
        const r = h({ ...init, url });
        if (r.file) {
          return new Response(new Blob([r.file.text ?? '%PDF-1.4 fake']), {
            status: 200,
            headers: { 'Content-Type': 'application/pdf', 'Content-Disposition': `attachment; filename="${r.file.name}"` },
          });
        }
        if (r.image) return new Response(new Blob(['png']), { status: 200, headers: { 'Content-Type': 'image/png' } });
        return json(r.status ?? 200, r.body);
      })
    );
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:file', revokeObjectURL: () => undefined }));
  });
  afterEach(() => vi.unstubAllGlobals());
  return fake;
}

const UI_ROLE: Record<BackendRoleName, Role> = {
  IO: 'IO',
  SUPERVISOR: 'SHO',
  CLERK: 'COURT_CLERK',
  AUDITOR: 'AUDITOR',
  ADMIN: 'AUDITOR',
};

/** Sign in as an account with this backend role (an Admin acts as an Auditor on screen, as in live sign-in). */
export function signInAs(role: BackendRoleName, id?: string): void {
  const base = PRESET_USERS[UI_ROLE[role]];
  useSessionStore.getState().signInAs({
    ...base,
    id: id ?? base.id,
    backendRole: role,
    roleTitle: role === 'ADMIN' ? 'Admin' : base.roleTitle,
  });
}

/** Render routes in a memory router at a start path. */
export function renderRoutes(path: string, routes: RouteObject[]) {
  const router = createMemoryRouter([...routes, { path: '*', element: <p>Elsewhere</p> }], { initialEntries: [path] });
  render(<RouterProvider router={router} />);
  return router;
}
