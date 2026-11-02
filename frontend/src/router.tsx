import React from 'react';
import { createBrowserRouter, Navigate, type RouteObject } from 'react-router-dom';
import { AppShell } from './layouts/AppShell';
import { LoginPage } from './pages/login/LoginPage';
import { NotFoundPage } from './pages/common/NotFoundPage';
import { RoleGuard } from './components/layout/RoleGuard';
import { canSeeAccessRequests, hasPermission, type Permission } from './store/sessionStore';
import type { Role } from './types';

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

const guard = (allow: (role: Role) => boolean, element: React.ReactNode) => <RoleGuard allow={allow}>{element}</RoleGuard>;
const needs = (permission: Permission) => (role: Role) => hasPermission(role, permission);

const appRoutes: RouteObject[] = [
  { index: true, element: <Navigate to="/dashboard" replace /> },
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
