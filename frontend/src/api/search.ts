import { hasPermission, canSeeAccessRequests } from '../store/sessionStore';
import { currentUser, getDb, latency } from './client';
import { visibleCases } from './access-control';

export type SearchKind = 'case' | 'document' | 'verification' | 'page';

export interface SearchResult {
  id: string;
  kind: SearchKind;
  title: string;
  subtitle: string;
  to: string;
}

/** Command-palette search over cases, FIRs, document IDs, hashes and pages the user can open. */
export async function searchEverything(query: string): Promise<SearchResult[]> {
  await latency();
  const user = currentUser();
  const db = await getDb();
  const q = query.trim().toLowerCase();
  const matches = (...values: string[]) => !q || values.some((v) => v.toLowerCase().includes(q));
  const results: SearchResult[] = [];

  const pages: Array<{ title: string; subtitle: string; to: string; allowed: boolean }> = [
    { title: 'Dashboard', subtitle: 'Overview', to: '/dashboard', allowed: true },
    { title: 'Cases', subtitle: 'Case list', to: '/cases', allowed: hasPermission(user.role, 'cases') },
    { title: 'Upload & Seal', subtitle: 'Seal a new document', to: '/upload', allowed: hasPermission(user.role, 'upload') },
    { title: 'Verify document', subtitle: 'Check a copy against a sealed original', to: '/verify', allowed: hasPermission(user.role, 'verify') },
    { title: 'Audit log', subtitle: 'Hash-chained ledger', to: '/audit', allowed: hasPermission(user.role, 'audit') },
    { title: 'Access requests', subtitle: 'Case access', to: '/access-requests', allowed: canSeeAccessRequests(user.role) },
    { title: 'Investigation tools', subtitle: 'Hash calculator and byte diff', to: '/investigation-tools', allowed: hasPermission(user.role, 'tools') },
    { title: 'Reports', subtitle: 'Verdicts and seals over time', to: '/reports', allowed: hasPermission(user.role, 'reports') },
    { title: 'Settings', subtitle: 'Profile and demo tools', to: '/settings', allowed: true },
  ];
  pages.filter((p) => p.allowed && matches(p.title, p.subtitle)).forEach((p) => results.push({ id: `page:${p.to}`, kind: 'page', ...p }));

  if (!q) return results;

  visibleCases(db, user)
    .filter((c) => matches(c.id, c.firNumber, `fir ${c.firNumber}`, c.title))
    .forEach((c) => results.push({ id: `case:${c.id}`, kind: 'case', title: `${c.id} · FIR ${c.firNumber}`, subtitle: c.title, to: `/cases/${c.id}` }));

  if (hasPermission(user.role, 'verify')) {
    db.documents
      .filter((d) => matches(d.id, d.fileName, d.sha256, d.firNumber, `fir ${d.firNumber}`))
      .slice(0, 8)
      .forEach((d) =>
        results.push({ id: `doc:${d.id}`, kind: 'document', title: `${d.id} · ${d.fileName}`, subtitle: `FIR ${d.firNumber} · SHA-256 ${d.sha256.slice(0, 16)}…`, to: `/verify?doc=${d.id}` })
      );
  }

  if (hasPermission(user.role, 'view_verifications')) {
    db.verifications
      .filter((v) => matches(v.id, v.submittedFileName, v.submittedSha256, v.firNumber))
      .slice(0, 8)
      .forEach((v) =>
        results.push({ id: `ver:${v.id}`, kind: 'verification', title: `${v.id} · ${v.submittedFileName}`, subtitle: `FIR ${v.firNumber} · ${v.verdict.replace('_', ' ')}`, to: `/verify/${v.id}` })
      );
  }

  return results;
}
