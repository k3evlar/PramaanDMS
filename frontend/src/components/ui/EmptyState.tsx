import React from 'react';
import { FolderOpen } from 'lucide-react';

export interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description?: string;
  action?: React.ReactNode;
  className?: string;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  icon,
  title,
  description,
  action,
  className = '',
}) => {
  return (
    <div className={`p-8 text-center flex flex-col items-center justify-center border border-dashed border-border rounded-lg bg-surface/50 ${className}`}>
      <div className="w-12 h-12 rounded-full bg-canvas border border-border flex items-center justify-center text-text-secondary mb-3">
        {icon || <FolderOpen className="w-6 h-6" aria-hidden="true" />}
      </div>
      <h3 className="text-headline-sm font-semibold text-navy">{title}</h3>
      {description && (
        <p className="text-body-sm text-text-secondary max-w-sm mt-1">{description}</p>
      )}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
};
