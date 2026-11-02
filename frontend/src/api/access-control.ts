import type { CaseRecord, UserSession } from '../types';
import type { DbData } from '../store/dbStore';
import { hasPermission, type Permission } from '../store/sessionStore';
import { ApiError, currentUser } from './client';

export function requirePermission(permission: Permission, user: UserSession = currentUser()): UserSession {
  if (!hasPermission(user.role, permission)) {
    throw new ApiError(`${user.roleTitle} is not permitted to perform this action.`, 403);
  }
  return user;
}

/**
 * Cases a user may open. IOs see cases assigned to them plus cases they were
 * granted access to; SHOs see every case.
 */
export function canViewCase(db: DbData, user: UserSession, c: CaseRecord): boolean {
  if (!hasPermission(user.role, 'cases')) return false;
  if (user.role === 'SHO') return true;
  if (c.assignedOfficerId === user.id) return true;
  return db.accessRequests.some((r) => r.caseId === c.id && r.requestedById === user.id && r.status === 'APPROVED');
}

export function visibleCases(db: DbData, user: UserSession): CaseRecord[] {
  return db.cases.filter((c) => canViewCase(db, user, c));
}
