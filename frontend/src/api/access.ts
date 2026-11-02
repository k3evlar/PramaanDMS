import type { AccessRequest, AccessStatus } from '../types';
import { formatId, nowIST } from '../lib/format';
import { hasPermission } from '../store/sessionStore';
import { ApiError, appendLedger, getDb, latency } from './client';
import { canViewCase, requirePermission } from './access-control';
import type { CaseOption } from './cases';

/** SHOs see every request; officers see their own. */
export async function listAccessRequests(params: { status?: AccessStatus | 'ALL' } = {}): Promise<AccessRequest[]> {
  await latency();
  const user = requirePermission('request_access');
  const db = await getDb();
  const status = params.status ?? 'ALL';
  return db.accessRequests
    .filter((r) => hasPermission(user.role, 'decide_access') || r.requestedById === user.id)
    .filter((r) => status === 'ALL' || r.status === status)
    .sort((a, b) => b.requestedAt.localeCompare(a.requestedAt));
}

export async function countPendingAccessRequests(): Promise<number> {
  await latency();
  const db = await getDb();
  return db.accessRequests.filter((r) => r.status === 'PENDING').length;
}

/** Cases the current user cannot open yet and has no pending request for. */
export async function listRequestableCases(): Promise<CaseOption[]> {
  await latency();
  const user = requirePermission('request_access');
  const db = await getDb();
  return db.cases
    .filter((c) => !canViewCase(db, user, c))
    .filter((c) => !db.accessRequests.some((r) => r.caseId === c.id && r.requestedById === user.id && r.status === 'PENDING'))
    .map((c) => ({ id: c.id, firNumber: c.firNumber, title: c.title }));
}

export async function createAccessRequest(input: { caseId: string; reason: string }): Promise<AccessRequest> {
  await latency();
  const user = requirePermission('request_access');
  const db = await getDb();
  const c = db.cases.find((x) => x.id === input.caseId);
  if (!c) throw new ApiError(`Case ${input.caseId} was not found.`, 404);
  const reason = input.reason.trim();
  if (reason.length < 10) throw new ApiError('Give a reason of at least 10 characters.');
  if (db.accessRequests.some((r) => r.caseId === c.id && r.requestedById === user.id && r.status === 'PENDING')) {
    throw new ApiError(`You already have a pending request for ${c.id}.`, 409);
  }

  const request: AccessRequest = {
    id: formatId('REQ', db.accessRequests.length + 1),
    requestedBy: user.name,
    requestedById: user.id,
    requestorRole: user.role,
    requestorStation: user.station,
    caseId: c.id,
    firNumber: c.firNumber,
    requestedAt: nowIST(),
    reason,
    status: 'PENDING',
  };
  await appendLedger(
    [{ timestamp: request.requestedAt, action: 'ACCESS_REQUESTED', target: request.id, details: `Requested access to ${c.id} (FIR ${c.firNumber}): ${reason}`, station: user.station, caseId: c.id }],
    (data) => ({ ...data, accessRequests: [...data.accessRequests, request] })
  );
  return request;
}

export async function decideAccessRequest(id: string, decision: 'APPROVED' | 'DENIED', reason: string): Promise<AccessRequest> {
  await latency();
  const user = requirePermission('decide_access');
  const db = await getDb();
  const request = db.accessRequests.find((r) => r.id === id);
  if (!request) throw new ApiError(`Access request ${id} was not found.`, 404);
  if (request.status !== 'PENDING') throw new ApiError(`${id} was already ${request.status.toLowerCase()}.`, 409);
  const trimmed = reason.trim();
  if (trimmed.length < 5) throw new ApiError('Record a reason for the decision (at least 5 characters).');

  const decided: AccessRequest = { ...request, status: decision, decisionBy: user.name, decisionAt: nowIST(), decisionReason: trimmed };
  await appendLedger(
    [
      {
        timestamp: decided.decisionAt,
        action: decision === 'APPROVED' ? 'ACCESS_APPROVED' : 'ACCESS_DENIED',
        target: id,
        details: `${decision === 'APPROVED' ? 'Approved' : 'Denied'} access for ${request.requestedBy}: ${trimmed}`,
        station: user.station,
        caseId: request.caseId,
      },
    ],
    (data) => ({ ...data, accessRequests: data.accessRequests.map((r) => (r.id === id ? decided : r)) })
  );
  return decided;
}
