import React, { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  ShieldCheck,
  FileText,
  UserCheck,
  Scale,
  Binary,
  ClipboardCheck,
  ArrowRight,
  Loader2,
  type LucideIcon,
} from 'lucide-react';
import { listDemoUsers, signIn } from '../../api/session';
import { LIVE } from '../../api/mode';
import { LiveLogin } from './LiveLogin';
import { errorMessage } from '../../api/useApi';
import { Avatar } from '../../components/ui/Avatar';
import type { Role } from '../../types';

const ROLE_META: Record<Role, { icon: LucideIcon; can: string }> = {
  IO: {
    icon: FileText,
    can: 'Upload and seal documents, verify copies, view own cases, request access to other cases.',
  },
  SHO: {
    icon: UserCheck,
    can: 'Everything an IO can do, plus approve or deny case access requests.',
  },
  COURT_CLERK: {
    icon: Scale,
    can: 'Verify submitted copies against sealed originals and view verification results.',
  },
  FORENSIC_ANALYST: {
    icon: Binary,
    can: 'Verify documents, use the hash and byte-diff tools, and read the audit log.',
  },
  AUDITOR: {
    icon: ClipboardCheck,
    can: 'Read-only access to the audit log and reports. Can run integrity checks and export.',
  },
};

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const [pending, setPending] = useState<Role | null>(null);
  const [error, setError] = useState<string | null>(null);
  const from = (location.state as { from?: string } | null)?.from;

  useEffect(() => {
    document.title = 'Sign in · Pramaan DMS';
  }, []);

  const choose = async (role: Role) => {
    setPending(role);
    setError(null);
    try {
      await signIn(role);
      navigate(from && from !== '/login' ? from : '/dashboard', { replace: true });
    } catch (err) {
      setError(errorMessage(err));
      setPending(null);
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex flex-col">
      <header className="border-b border-border bg-surface">
        <div className="max-w-5xl mx-auto px-4 sm:px-8 h-16 flex items-center gap-3">
          <div className="w-9 h-9 rounded-md bg-navy flex items-center justify-center">
            <ShieldCheck className="w-5 h-5 text-surface" aria-hidden="true" />
          </div>
          <div className="leading-tight">
            <p className="text-headline-sm text-navy">Pramaan DMS</p>
            <p className="text-body-sm text-text-secondary">
              Document sealing and tamper verification
            </p>
          </div>
        </div>
      </header>

      {LIVE ? (
        <main className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-8 py-8 sm:py-12">
          <h1 className="text-headline-lg text-navy mb-6">Sign in to Pramaan DMS</h1>
          <LiveLogin
            onSignedIn={() =>
              navigate(from && from !== '/login' ? from : '/dashboard', { replace: true })
            }
          />
        </main>
      ) : (
        <main className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-8 py-8 sm:py-12">
          <h1 className="text-headline-lg text-navy">Choose a role to sign in</h1>
          <p className="text-body-lg text-text-secondary mt-2 max-w-2xl">
            This is a demonstration build with no real authentication. Each role sees only the
            screens and actions it is permitted to use. You can switch roles later from the top bar.
          </p>

          {error && (
            <p
              role="alert"
              className="mt-4 text-body-md text-altered-text bg-altered-bg border border-altered/30 rounded-md px-3 py-2"
            >
              {error}
            </p>
          )}

          <ul className="mt-6 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {listDemoUsers().map((user) => {
              const meta = ROLE_META[user.role];
              const Icon = meta.icon;
              const isPending = pending === user.role;
              return (
                <li key={user.role}>
                  <button
                    type="button"
                    onClick={() => choose(user.role)}
                    disabled={pending !== null}
                    aria-busy={isPending}
                    className="w-full h-full bg-surface border border-border hover:border-teal rounded-lg p-5 text-left flex flex-col gap-3 disabled:opacity-70 disabled:cursor-wait"
                  >
                    <span className="flex items-center gap-3">
                      <Avatar name={user.name} size="lg" />
                      <span className="flex-1 min-w-0">
                        <span className="block text-headline-sm text-navy">{user.roleTitle}</span>
                        <span className="block text-body-md text-text-secondary">
                          {user.name} · <span className="font-mono">{user.badgeId}</span>
                        </span>
                      </span>
                      <Icon className="w-5 h-5 text-teal shrink-0" aria-hidden="true" />
                    </span>
                    <span className="text-body-md text-text">{meta.can}</span>
                    <span className="text-body-sm text-text-secondary">{user.station}</span>
                    <span className="mt-auto pt-3 border-t border-border flex items-center justify-end gap-1.5 text-body-md font-semibold text-navy">
                      {isPending ? (
                        <>
                          <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> Signing
                          in…
                        </>
                      ) : (
                        <>
                          Sign in as {user.roleTitle}{' '}
                          <ArrowRight className="w-4 h-4" aria-hidden="true" />
                        </>
                      )}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </main>
      )}

      <footer className="border-t border-border py-6 px-4 text-center text-body-sm text-text-secondary">
        Verification results are an aid to investigation, not a legal ruling.
      </footer>
    </div>
  );
};
