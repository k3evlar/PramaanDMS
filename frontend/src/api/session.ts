import type { Role, UserSession } from '../types';
import { PRESET_USERS, useSessionStore } from '../store/sessionStore';
import { getDb, latency } from './client';

/** Demo identities offered on the role picker. */
export function listDemoUsers(): UserSession[] {
  return Object.values(PRESET_USERS);
}

/** No real authentication: picks a preset identity and makes sure the demo data is seeded. */
export async function signIn(role: Role): Promise<UserSession> {
  await latency();
  await getDb();
  useSessionStore.getState().signIn(role);
  return PRESET_USERS[role];
}

export async function switchRole(role: Role): Promise<UserSession> {
  await latency();
  useSessionStore.getState().setRole(role);
  return PRESET_USERS[role];
}

export async function signOut(): Promise<void> {
  useSessionStore.getState().signOut();
}

/** Reactive read of the current session for components. */
export function useSession(): { user: UserSession; signedIn: boolean } {
  const user = useSessionStore((s) => s.currentUser);
  const signedIn = useSessionStore((s) => s.signedIn);
  return { user, signedIn };
}
