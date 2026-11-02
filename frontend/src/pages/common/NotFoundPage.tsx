import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { FileQuestion, ArrowLeft } from 'lucide-react';
import { useDocumentTitle } from '../../components/domain/PageHeader';

export const NotFoundPage: React.FC = () => {
  const { pathname } = useLocation();
  useDocumentTitle('Page not found');

  return (
    <div className="max-w-xl mx-auto py-12 sm:py-16 text-center flex flex-col items-center">
      <span className="w-14 h-14 rounded-full bg-canvas border border-border flex items-center justify-center mb-5">
        <FileQuestion className="w-7 h-7 text-text-secondary" aria-hidden="true" />
      </span>
      <p className="text-label-caps text-text-secondary">Error 404</p>
      <h1 className="text-headline-lg text-navy mt-1">Page not found</h1>
      <p className="text-body-lg text-text-secondary mt-3">
        Nothing exists at <span className="font-mono text-text break-all">{pathname}</span>.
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
