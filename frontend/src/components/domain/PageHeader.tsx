import React, { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { ChevronRight } from 'lucide-react';

export interface Crumb {
  label: string;
  to?: string;
}

export interface PageHeaderProps {
  title: React.ReactNode;
  /** Plain-text title for the browser tab when `title` is not a string. */
  documentTitle?: string;
  description?: React.ReactNode;
  breadcrumbs?: Crumb[];
  actions?: React.ReactNode;
  className?: string;
}

export function useDocumentTitle(title: string | undefined): void {
  useEffect(() => {
    if (title) document.title = `${title} · Pramaan DMS`;
  }, [title]);
}

/** The page's single h1, optional breadcrumb trail and action buttons. */
export const PageHeader: React.FC<PageHeaderProps> = ({ title, documentTitle, description, breadcrumbs, actions, className = '' }) => {
  useDocumentTitle(documentTitle ?? (typeof title === 'string' ? title : undefined));
  return (
    <div className={`flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between mb-6 ${className}`}>
      <div className="min-w-0">
        {breadcrumbs && breadcrumbs.length > 0 && (
          <nav aria-label="Breadcrumb" className="mb-1">
            <ol className="flex flex-wrap items-center gap-1 text-body-sm text-text-secondary">
              {breadcrumbs.map((c, i) => (
                <li key={`${c.label}-${i}`} className="flex items-center gap-1">
                  {i > 0 && <ChevronRight className="w-3.5 h-3.5 text-text-muted" aria-hidden="true" />}
                  {c.to ? (
                    <Link to={c.to} className="hover:text-navy underline-offset-2 hover:underline">
                      {c.label}
                    </Link>
                  ) : (
                    <span aria-current="page" className="text-text">
                      {c.label}
                    </span>
                  )}
                </li>
              ))}
            </ol>
          </nav>
        )}
        <h1 className="text-headline-lg-mobile sm:text-headline-lg text-navy break-words">{title}</h1>
        {description && <p className="text-body-lg text-text-secondary mt-1 max-w-3xl">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2 shrink-0 print:hidden">{actions}</div>}
    </div>
  );
};
