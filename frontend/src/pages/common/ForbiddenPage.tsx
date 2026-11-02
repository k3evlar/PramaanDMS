import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { ShieldAlert, ArrowLeft } from 'lucide-react';
import { useSession } from '../../api/session';
import { useDocumentTitle } from '../../components/domain/PageHeader';

/** Shown when a role opens a route it may not use (HTTP 403 equivalent). */
export const ForbiddenPage: React.FC = () => {
  const { user } = useSession();
  const { pathname } = useLocation();
  useDocumentTitle('Access restricted');

  return (
    <div className="max-w-xl mx-auto py-12 sm:py-16 text-center flex flex-col items-center">
      <span className="w-14 h-14 rounded-full bg-inconclusive-bg flex items-center justify-center mb-5">
        <ShieldAlert className="w-7 h-7 text-inconclusive" aria-hidden="true" />
      </span>
      <p className="text-label-caps text-inconclusive-text">Error 403</p>
      <h1 className="text-headline-lg text-navy mt-1">Access restricted</h1>
      <p className="text-body-lg text-text-secondary mt-3">
        The {user.roleTitle} role cannot open <span className="font-mono text-text break-all">{pathname}</span>. Switch to a
        role that has this permission from the menu in the top bar, or return to the dashboard.
      </p>
      <Link
        to="/dashboard"
        className="mt-8 inline-flex items-center gap-2 h-[38px] px-4 rounded-md bg-navy text-surface text-body-md font-medium hover:bg-navy-hover"
      >
        <ArrowLeft className="w-4 h-4" aria-hidden="true" /> Back to dashboard
      </Link>
    </div>
  );
};
