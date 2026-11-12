import { create } from 'zustand';
import { persist } from 'zustand/middleware';
import { Role, UserSession } from '../types';

export const PRESET_USERS: Record<Role, UserSession> = {
  IO: {
    id: 'USR-IO-4491',
    name: 'Insp. K. Rao',
    badgeId: 'POL-4491',
    role: 'IO',
    roleTitle: 'Investigating Officer',
    station: 'Central Police Station',
    department: 'Crime Branch, Dist. South',
  },
  SHO: {
    id: 'USR-SHO-1002',
    name: 'SHO M. Patel',
    badgeId: 'POL-1002',
    role: 'SHO',
    roleTitle: 'Station House Officer',
    station: 'Central Police Station',
    department: 'Station Command',
  },
  COURT_CLERK: {
    id: 'USR-CLK-8821',
    name: 'A. Mehta',
    badgeId: 'CRT-8821',
    role: 'COURT_CLERK',
    roleTitle: 'Court Clerk',
    station: 'Chief Judicial Magistrate Court, South',
    department: 'Evidence Registry',
  },
  FORENSIC_ANALYST: {
    id: 'USR-FOR-5519',
    name: 'D. Sen',
    badgeId: 'FOR-5519',
    role: 'FORENSIC_ANALYST',
    roleTitle: 'Forensic Analyst',
    station: 'State Forensic Science Laboratory',
    department: 'Digital Forensics Division',
  },
  AUDITOR: {
    id: 'USR-AUD-3004',
    name: 'R. Nair',
    badgeId: 'AUD-3004',
    role: 'AUDITOR',
    roleTitle: 'Auditor',
    station: 'Evidence Integrity Audit Cell',
    department: 'Internal Audit',
  },
};

interface SessionState {
  currentUser: UserSession;
  signedIn: boolean;
  signIn: (role: Role) => void;
  /** Live mode: the account the server signed in (Phase 16). */
  signInAs: (user: UserSession) => void;
  setRole: (role: Role) => void;
  signOut: () => void;
}

export const useSessionStore = create<SessionState>()(
  persist(
    (set) => ({
      currentUser: PRESET_USERS.IO,
      signedIn: false,
      signIn: (role: Role) => set({ currentUser: PRESET_USERS[role], signedIn: true }),
      signInAs: (user: UserSession) => set({ currentUser: user, signedIn: true }),
      setRole: (role: Role) => set({ currentUser: PRESET_USERS[role] }),
      // The signed-in profile is not kept in browser storage after sign-out (ASVS V14.3.1).
      signOut: () => set({ signedIn: false, currentUser: PRESET_USERS.IO }),
    }),
    {
      name: 'pramaan_session',
      version: 2,
      migrate: () => ({ currentUser: PRESET_USERS.IO, signedIn: false }),
    }
  )
);

export type Permission =
  | 'cases' // view the case list and case detail
  | 'upload' // upload & seal
  | 'verify' // run verifications
  | 'view_verifications' // open verification results
  | 'request_access'
  | 'decide_access'
  | 'tools'
  | 'audit'
  | 'export'
  | 'reports';

const ROLE_PERMISSIONS: Record<Role, readonly Permission[]> = {
  IO: ['cases', 'upload', 'verify', 'view_verifications', 'request_access'],
  SHO: ['cases', 'upload', 'verify', 'view_verifications', 'request_access', 'decide_access'],
  COURT_CLERK: ['verify', 'view_verifications'],
  FORENSIC_ANALYST: ['verify', 'view_verifications', 'tools', 'audit'],
  AUDITOR: ['view_verifications', 'audit', 'export', 'reports'],
};

export function hasPermission(role: Role, permission: Permission): boolean {
  return ROLE_PERMISSIONS[role].includes(permission);
}

/** The access-requests page is open to anyone who can request or decide. */
export function canSeeAccessRequests(role: Role): boolean {
  return hasPermission(role, 'request_access') || hasPermission(role, 'decide_access');
}

export function useCan(permission: Permission): boolean {
  return useSessionStore((s) => hasPermission(s.currentUser.role, permission));
}
