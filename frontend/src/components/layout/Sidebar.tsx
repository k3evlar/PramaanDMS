import React, { useEffect, useRef } from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  FolderArchive,
  UploadCloud,
  Fingerprint,
  ScrollText,
  Wrench,
  KeyRound,
  BarChart3,
  Settings,
  ShieldCheck,
  Users,
  Component,
  X,
} from 'lucide-react';
import { useSessionStore, hasPermission, canSeeAccessRequests, type Permission } from '../../store/sessionStore';
import type { BackendRoleName, Role } from '../../types';
import { LIVE } from '../../api/mode';
import { backendRoleOf } from '../../api/http';
import { READ_ROLES } from '../../api/live';

interface SidebarProps {
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

interface NavItemDef {
  label: string;
  path: string;
  icon: React.ComponentType<{ className?: string; 'aria-hidden'?: boolean | 'true' | 'false' }>;
  /** Demo mode reads the screen role; live mode reads the account's real backend role (it can be ADMIN). */
  visible: (role: Role, backend: BackendRoleName) => boolean;
}

const can = (permission: Permission) => (role: Role) => hasPermission(role, permission);

const NAV_ITEMS: NavItemDef[] = [
  { label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard, visible: () => true },
  // Live mode: every role except Admin may open its cases; the server shows each user only the cases they are in.
  { label: 'Cases', path: '/cases', icon: FolderArchive, visible: LIVE ? (_r, b) => b !== 'ADMIN' : (r) => can('cases')(r) },
  { label: LIVE ? 'Upload' : 'Upload & Seal', path: '/upload', icon: UploadCloud, visible: (r) => can('upload')(r) },
  // Live mode: verifying needs a backend role that may read documents (not Auditor or Admin).
  { label: 'Verify Document', path: '/verify', icon: Fingerprint, visible: LIVE ? (_r, b) => READ_ROLES.includes(b) : (r) => can('verify')(r) },
  { label: 'Audit Log', path: '/audit', icon: ScrollText, visible: LIVE ? (_r, b) => b === 'AUDITOR' : (r) => can('audit')(r) },
  { label: 'Investigation Tools', path: '/investigation-tools', icon: Wrench, visible: LIVE ? (_r, b) => READ_ROLES.includes(b) : (r) => can('tools')(r) },
  {
    label: LIVE ? 'Approvals' : 'Access Requests',
    path: LIVE ? '/approvals' : '/access-requests',
    icon: KeyRound,
    visible: LIVE ? (_r, b) => b === 'IO' || b === 'SUPERVISOR' || b === 'ADMIN' : (r) => canSeeAccessRequests(r),
  },
  { label: 'Accounts', path: '/admin', icon: Users, visible: (_r, b) => LIVE && b === 'ADMIN' },
  { label: 'Reports', path: '/reports', icon: BarChart3, visible: LIVE ? (_r, b) => READ_ROLES.includes(b) : (r) => can('reports')(r) },
  { label: 'Settings', path: '/settings', icon: Settings, visible: () => true },
  { label: 'Component Gallery', path: '/dev/components', icon: Component, visible: () => import.meta.env.DEV },
];

/**
 * ≥1280px: 240px sidebar with labels. 768–1279px: 64px icon rail with tooltips.
 * <768px: off-canvas drawer opened from the top bar.
 */
export const Sidebar: React.FC<SidebarProps> = ({ mobileOpen, onCloseMobile }) => {
  const role = useSessionStore((s) => s.currentUser.role);
  const backend = useSessionStore((s) => backendRoleOf(s.currentUser));
  const roleTitle = useSessionStore((s) => s.currentUser.roleTitle);
  const items = NAV_ITEMS.filter((item) => item.visible(role, backend));
  const drawerRef = useRef<HTMLDivElement>(null);

  // Drawer: focus the first link, trap Tab, close on Escape.
  useEffect(() => {
    if (!mobileOpen) return;
    const drawer = drawerRef.current;
    const previous = document.activeElement as HTMLElement | null;
    drawer?.querySelector<HTMLElement>('a, button')?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onCloseMobile();
        return;
      }
      if (e.key !== 'Tab' || !drawer) return;
      const focusables = drawer.querySelectorAll<HTMLElement>('a, button');
      const first = focusables[0];
      const last = focusables[focusables.length - 1];
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault();
        last.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        first.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      previous?.focus();
    };
  }, [mobileOpen, onCloseMobile]);

  const renderNav = (variant: 'full' | 'rail') => (
    <nav aria-label="Main" className={`flex-1 overflow-y-auto py-2 ${variant === 'rail' ? 'px-2' : 'px-3'}`}>
      <ul className="space-y-1">
        {items.map((item) => {
          const Icon = item.icon;
          return (
            <li key={item.path} className="relative group">
              <NavLink
                to={item.path}
                onClick={onCloseMobile}
                aria-label={variant === 'rail' ? item.label : undefined}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-md transition-colors text-body-md ${
                    variant === 'rail' ? 'justify-center h-10 w-12 mx-auto' : 'px-3 py-2'
                  } ${isActive ? 'bg-navy text-surface font-semibold' : 'text-text hover:bg-canvas hover:text-navy'}`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-surface' : 'text-text-secondary'}`} aria-hidden="true" />
                    {variant === 'full' && <span className="truncate">{item.label}</span>}
                  </>
                )}
              </NavLink>
              {variant === 'rail' && (
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute left-full top-1/2 -translate-y-1/2 ml-2 z-50 whitespace-nowrap rounded bg-navy px-2 py-1 text-body-sm text-surface shadow-tier-2 opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity"
                >
                  {item.label}
                </span>
              )}
            </li>
          );
        })}
      </ul>
    </nav>
  );

  const brand = (compact: boolean) => (
    <div className={`h-16 border-b border-border flex items-center shrink-0 ${compact ? 'justify-center' : 'px-4 gap-2.5'}`}>
      <div className="w-8 h-8 rounded-md bg-navy flex items-center justify-center shrink-0">
        <ShieldCheck className="w-5 h-5 text-surface" aria-hidden="true" />
      </div>
      {compact ? (
        <span className="sr-only">Pramaan DMS</span>
      ) : (
        <div className="flex flex-col leading-tight">
          <span className="text-headline-sm text-navy">Pramaan DMS</span>
          <span className="text-body-sm text-text-secondary">Document integrity</span>
        </div>
      )}
    </div>
  );

  const footer = (
    <div className="p-3 border-t border-border">
      <p className="text-label-caps text-text-secondary">Signed in as</p>
      <p className="text-body-md font-semibold text-navy truncate">{roleTitle}</p>
      <p className="text-body-sm text-text-secondary mt-1">Every action is recorded in the audit ledger.</p>
    </div>
  );

  return (
    <>
      {/* Desktop (full) and tablet (icon rail) */}
      <aside
        aria-label="Sidebar"
        className="hidden md:flex fixed inset-y-0 left-0 z-40 w-16 xl:w-60 flex-col bg-surface border-r border-border print:hidden"
      >
        <div className="hidden xl:flex flex-col h-full">
          {brand(false)}
          {renderNav('full')}
          {footer}
        </div>
        <div className="flex xl:hidden flex-col h-full">
          {brand(true)}
          {renderNav('rail')}
        </div>
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden">
          <div className="absolute inset-0 bg-navy/50" onClick={onCloseMobile} aria-hidden="true" />
          <div
            ref={drawerRef}
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            className="absolute inset-y-0 left-0 w-72 max-w-[85vw] bg-surface border-r border-border shadow-tier-3 flex flex-col"
          >
            <div className="flex items-center justify-between pr-2 border-b border-border">
              <div className="flex-1 [&>div]:border-b-0">{brand(false)}</div>
              <button
                type="button"
                onClick={onCloseMobile}
                className="p-2 text-text-secondary hover:text-text rounded-md hover:bg-canvas"
                aria-label="Close navigation"
              >
                <X className="w-5 h-5" aria-hidden="true" />
              </button>
            </div>
            {renderNav('full')}
            {footer}
          </div>
        </div>
      )}
    </>
  );
};
