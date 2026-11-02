import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';
import { Button } from './Button';

export interface ErrorStateProps {
  title?: string;
  message?: string;
  onRetry?: () => void;
  className?: string;
}

export const ErrorState: React.FC<ErrorStateProps> = ({
  title = 'Failed to load evidentiary data',
  message = 'An unexpected verification or ledger fetch error occurred.',
  onRetry,
  className = '',
}) => {
  return (
    <div className={`p-8 text-center flex flex-col items-center justify-center border border-altered/20 rounded-lg bg-altered-bg/40 ${className}`}>
      <div className="w-12 h-12 rounded-full bg-altered-bg text-altered flex items-center justify-center mb-3">
        <AlertTriangle className="w-6 h-6" aria-hidden="true" />
      </div>
      <h3 className="text-headline-sm font-semibold text-altered">{title}</h3>
      <p className="text-body-sm text-text-secondary max-w-sm mt-1">{message}</p>
      {onRetry && (
        <div className="mt-4">
          <Button
            variant="secondary"
            size="sm"
            onClick={onRetry}
            leftIcon={<RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />}
          >
            Retry operation
          </Button>
        </div>
      )}
    </div>
  );
};
