import type { BackendRoleName, Role, UserSession } from '../types';
import { PRESET_USERS, useSessionStore } from '../store/sessionStore';
import { ApiError, getDb, latency } from './client';
import { LIVE } from './mode';
import { BACKEND_ROLE, http } from './http';

// ---- demo mode: a role picker, no real authentication -----------------------------------

/** Demo identities offered on the role picker (demo mode only). */
export function listDemoUsers(): UserSession[] {
  return Object.values(PRESET_USERS);
}

/** Demo mode only: picks a preset identity and makes sure the demo data is seeded. */
export async function signIn(role: Role): Promise<UserSession> {
  if (LIVE) throw new ApiError('Sign in with your user name, password and code.', 400);
  await latency();
  await getDb();
  useSessionStore.getState().signIn(role);
  return PRESET_USERS[role];
}

/** Demo mode only: in live mode the role comes from the account. */
export async function switchRole(role: Role): Promise<UserSession> {
  await latency();
  useSessionStore.getState().setRole(role);
  return PRESET_USERS[role];
}

// ---- live mode: password and a second factor (Phase 16) ---------------------------------

export interface Me {
  user_id: string;
  display_name: string;
  role: string;
  /** After a reset: the temporary password must be changed before anything else works. */
  must_change_password?: boolean;
}

/** Screen role for each backend role. Admins see no document data, like Auditors. */
const UI_ROLE: Record<string, Role> = {
  IO: 'IO',
  SUPERVISOR: 'SHO',
  CLERK: 'COURT_CLERK',
  AUDITOR: 'AUDITOR',
  ADMIN: 'AUDITOR',
};

/** The signed-in account as the screens show it: the demo profile when the user name matches one. */
export function toUserSession(me: Me): UserSession {
  const role = UI_ROLE[me.role] ?? 'AUDITOR';
  const backendRole = (me.role in UI_ROLE ? me.role : 'AUDITOR') as BackendRoleName;
  const preset = Object.values(PRESET_USERS).find((u) => u.id === me.user_id);
  if (preset && preset.role === role && me.role !== 'ADMIN') return { ...preset, name: me.display_name, backendRole };
  const base = { ...PRESET_USERS[role], id: me.user_id, name: me.display_name, badgeId: me.user_id, backendRole };
  return me.role === 'ADMIN'
    ? { ...base, roleTitle: 'Admin', station: 'System administration', department: 'Accounts and service health' }
    : base;
}

export type NextStep = 'mfa' | 'enrol';

/** Step 1: user name and password. The answer says which second step comes next. */
export async function login(username: string, password: string): Promise<NextStep> {
  const r = await http<{ next: NextStep }>('/auth/login', {
    method: 'POST',
    json: { username, password },
  });
  return r.next;
}

/**
 * Step 2: a code from the authenticator app, or a backup code. Signs the app in, unless the
 * account was reset: then the temporary password must be changed first (`mustChange`).
 */
export async function secondFactor(
  code: string
): Promise<{ user: UserSession; mustChange: boolean }> {
  const me = await http<Me>('/auth/mfa', { method: 'POST', json: { code } });
  const user = toUserSession(me);
  const mustChange = Boolean(me.must_change_password);
  if (!mustChange) useSessionStore.getState().signInAs(user);
  return { user, mustChange };
}

export interface Enrolment {
  secret: string;
  uri: string;
  qr_svg: string;
}

/** First sign-in: a new authenticator secret and its QR code. */
export async function enrolStart(): Promise<Enrolment> {
  return http<Enrolment>('/auth/enrol/start', { method: 'POST' });
}

/**
 * First sign-in: the first code turns the second factor on. Returns the account and ten backup
 * codes; the app is signed in only after the user has seen the codes (`finishSignIn`).
 */
export async function enrolConfirm(
  code: string
): Promise<{ user: UserSession; backupCodes: string[]; mustChange: boolean }> {
  const r = await http<{ user: Me; backup_codes: string[] }>('/auth/enrol/confirm', {
    method: 'POST',
    json: { code },
  });
  return {
    user: toUserSession(r.user),
    backupCodes: r.backup_codes,
    mustChange: Boolean(r.user.must_change_password),
  };
}

export function finishSignIn(user: UserSession): void {
  useSessionStore.getState().signInAs(user);
}

/** Change the password (needs the current one). Returns how many other sessions ended. */
export async function changePassword(
  currentPassword: string,
  newPassword: string
): Promise<number> {
  const r = await http<{ other_sessions_ended: number; signed_in: boolean }>('/auth/password', {
    method: 'POST',
    json: { current_password: currentPassword, new_password: newPassword },
  });
  return r.other_sessions_ended;
}

/** After a reset: replace the temporary password, then the app is signed in. */
export async function replaceTemporaryPassword(
  temporary: string,
  newPassword: string
): Promise<UserSession> {
  await changePassword(temporary, newPassword);
  const me = await http<Me>('/auth/me');
  const user = toUserSession(me);
  useSessionStore.getState().signInAs(user);
  return user;
}

/** Ten new backup codes for yourself; needs a fresh code from the authenticator app. */
export async function renewBackupCodes(code: string): Promise<string[]> {
  const r = await http<{ backup_codes: string[] }>('/auth/backup-codes', {
    method: 'POST',
    json: { code },
  });
  return r.backup_codes;
}

/** On app start in live mode: is the stored session still signed in on the server? */
export async function checkSession(): Promise<boolean> {
  try {
    const me = await http<Me>('/auth/me');
    useSessionStore.getState().signInAs(toUserSession(me));
    return true;
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) useSessionStore.getState().signOut();
    return false;
  }
}

/** Signs out. In live mode the server ends the session (or every session of the account). */
export async function signOut(everywhere = false): Promise<void> {
  if (LIVE) {
    try {
      await http(everywhere ? '/auth/logout-all' : '/auth/logout', { method: 'POST' });
    } catch {
      // the session may have ended already; the app signs out either way
    }
  }
  useSessionStore.getState().signOut();
}

/** The signed-in account's backend role (live mode: the real one, which can be ADMIN). */
export function useBackendRole(): BackendRoleName {
  const user = useSessionStore((s) => s.currentUser);
  return user.backendRole ?? BACKEND_ROLE[user.role];
}

/** Reactive read of the current session for components. */
export function useSession(): { user: UserSession; signedIn: boolean } {
  const user = useSessionStore((s) => s.currentUser);
  const signedIn = useSessionStore((s) => s.signedIn);
  return { user, signedIn };
}
