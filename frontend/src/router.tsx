import React from 'react';
import { createBrowserRouter, Navigate, type RouteObject } from 'react-router-dom';
import { AppShell } from './layouts/AppShell';
import { LoginPage } from './pages/login/LoginPage';
import { NotFoundPage } from './pages/common/NotFoundPage';
import { RoleGuard } from './components/layout/RoleGuard';
import { canSeeAccessRequests, hasPermission, type Permission } from './store/sessionStore';
import type { Role } from './types';
import { LIVE } from './api/mode';
import { BACKEND_ROLE } from './api/http';
import { READ_ROLES } from './api/live';
import { LiveRoleGuard } from './components/layout/LiveRoleGuard';
import type { BackendRoleName } from './types';

// Route-level code splitting: each page loads on first visit.
const page = <K extends string>(load: () => Promise<Record<K, React.ComponentType>>, name: K) =>
  React.lazy(() => load().then((m) => ({ default: m[name] })));

const DashboardPage = page(() => import('./pages/dashboard/DashboardPage'), 'DashboardPage');
const CasesPage = page(() => import('./pages/cases/CasesPage'), 'CasesPage');
const CaseDetailPage = page(() => import('./pages/cases/CaseDetailPage'), 'CaseDetailPage');
const UploadPage = page(() => import('./pages/upload/UploadPage'), 'UploadPage');
const VerifyPage = page(() => import('./pages/verify/VerifyPage'), 'VerifyPage');
const VerificationResultPage = page(() => import('./pages/verify/VerificationResultPage'), 'VerificationResultPage');
const AuditPage = page(() => import('./pages/audit/AuditPage'), 'AuditPage');
const AccessRequestsPage = page(() => import('./pages/access/AccessRequestsPage'), 'AccessRequestsPage');
const InvestigationToolsPage = page(() => import('./pages/tools/InvestigationToolsPage'), 'InvestigationToolsPage');
const ReportsPage = page(() => import('./pages/reports/ReportsPage'), 'ReportsPage');
const SettingsPage = page(() => import('./pages/settings/SettingsPage'), 'SettingsPage');
const LiveCasesPage = page(() => import('./pages/live/LiveCasesPage'), 'LiveCasesPage');
const LiveCaseDetailPage = page(() => import('./pages/live/LiveCaseDetailPage'), 'LiveCaseDetailPage');
const LiveUploadPage = page(() => import('./pages/live/LiveUploadPage'), 'LiveUploadPage');
const LiveDocumentPage = page(() => import('./pages/live/LiveDocumentPage'), 'LiveDocumentPage');
const LiveVerifyPage = page(() => import('./pages/live/LiveVerifyPage'), 'LiveVerifyPage');
const PublicCheckPage = page(() => import('./pages/public/PublicCheckPage'), 'PublicCheckPage');
const LiveVerificationPage = page(() => import('./pages/live/LiveVerificationPage'), 'LiveVerificationPage');
const LiveDashboardPage = page(() => import('./pages/live/LiveDashboardPage'), 'LiveDashboardPage');
const LiveApprovalsPage = page(() => import('./pages/live/LiveApprovalsPage'), 'LiveApprovalsPage');
const LiveAdminPage = page(() => import('./pages/live/LiveAdminPage'), 'LiveAdminPage');
const LiveAuditPage = page(() => import('./pages/live/LiveAuditPage'), 'LiveAuditPage');
const LiveSettingsPage = page(() => import('./pages/live/LiveSettingsPage'), 'LiveSettingsPage');
const LiveReportsPage = page(() => import('./pages/live/LiveReportsPage'), 'LiveReportsPage');
const LiveToolsPage = page(() => import('./pages/live/LiveToolsPage'), 'LiveToolsPage');

const guard = (allow: (role: Role) => boolean, element: React.ReactNode) => <RoleGuard allow={allow}>{element}</RoleGuard>;
const needs = (permission: Permission) => (role: Role) => hasPermission(role, permission);

// Live mode (the Docker build): every screen is served by the backend. The guard reads the account's real backend
// role, which can be ADMIN; the server still decides what the account may read.
const liveGuard = (allow: (role: BackendRoleName) => boolean, element: React.ReactNode) => (
  <LiveRoleGuard allow={allow}>{element}</LiveRoleGuard>
);
const isRole = (...roles: BackendRoleName[]) => (role: BackendRoleName) => roles.includes(role);
// Who may open a live screen is decided by the backend's case membership; the app only hides
// what a role can never use.
const anyMemberRole = () => true;
// Verify needs a role that may read documents (Forensic Analyst maps to Auditor, which may not).
const canVerifyLive = (role: Role) => READ_ROLES.includes(BACKEND_ROLE[role]);

const appRoutes: RouteObject[] = [
  { index: true, element: <Navigate to="/dashboard" replace /> },
  ...(LIVE
    ? [
        { path: 'dashboard', element: <LiveDashboardPage /> },
        { path: 'cases', element: guard(anyMemberRole, <LiveCasesPage />) },
        { path: 'cases/:caseId', element: guard(anyMemberRole, <LiveCaseDetailPage />) },
        { path: 'upload', element: guard(needs('upload'), <LiveUploadPage />) },
        { path: 'documents/:documentId', element: guard(anyMemberRole, <LiveDocumentPage />) },
        { path: 'verify', element: guard(canVerifyLive, <LiveVerifyPage />) },
        { path: 'verify/:verificationId', element: guard(canVerifyLive, <LiveVerificationPage />) },
        { path: 'audit', element: liveGuard(isRole('AUDITOR'), <LiveAuditPage />) },
        { path: 'approvals', element: liveGuard(isRole('IO', 'SUPERVISOR', 'ADMIN'), <LiveApprovalsPage />) },
        { path: 'access-requests', element: <Navigate to="/approvals" replace /> },
        { path: 'admin', element: liveGuard(isRole('ADMIN'), <LiveAdminPage />) },
        { path: 'investigation-tools', element: liveGuard((r) => READ_ROLES.includes(r), <LiveToolsPage />) },
        { path: 'reports', element: liveGuard((r) => READ_ROLES.includes(r), <LiveReportsPage />) },
        { path: 'settings', element: <LiveSettingsPage /> },
      ]
    : [
        { path: 'dashboard', element: <DashboardPage /> },
        { path: 'cases', element: guard(needs('cases'), <CasesPage />) },
        { path: 'cases/:caseId', element: guard(needs('cases'), <CaseDetailPage />) },
        { path: 'upload', element: guard(needs('upload'), <UploadPage />) },
        { path: 'verify', element: guard(needs('verify'), <VerifyPage />) },
        { path: 'verify/:verificationId', element: guard(needs('view_verifications'), <VerificationResultPage />) },
        { path: 'audit', element: guard(needs('audit'), <AuditPage />) },
        { path: 'access-requests', element: guard(canSeeAccessRequests, <AccessRequestsPage />) },
        { path: 'investigation-tools', element: guard(needs('tools'), <InvestigationToolsPage />) },
        { path: 'reports', element: guard(needs('reports'), <ReportsPage />) },
        { path: 'settings', element: <SettingsPage /> },
      ]),
];

// Dev builds only: the import sits inside the DEV branch so production bundles omit it.
if (import.meta.env.DEV) {
  const ComponentGalleryPage = page(() => import('./pages/dev/ComponentGalleryPage'), 'ComponentGalleryPage');
  appRoutes.push({ path: 'dev/components', element: <ComponentGalleryPage /> });
}

appRoutes.push({ path: '*', element: <NotFoundPage /> });

export const router = createBrowserRouter(
  [
    { path: '/login', element: <LoginPage /> },
    // Phase 23: the public check page needs no sign-in and sits outside the app shell.
    { path: '/check', element: <React.Suspense fallback={null}><PublicCheckPage /></React.Suspense> },
    { path: '/', element: <AppShell />, children: appRoutes },
  ],
  {
    // Opt in to React Router v7 behaviour now so the upgrade is a no-op.
    future: {
      v7_relativeSplatPath: true,
      v7_fetcherPersist: true,
      v7_normalizeFormMethod: true,
      v7_partialHydration: true,
      v7_skipActionErrorRevalidation: true,
    },
  }
);
