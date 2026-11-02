import React from 'react';

export interface TextareaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  hasError?: boolean;
}

export const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className = '', hasError, rows = 3, ...props }, ref) => {
    return (
      <textarea
        ref={ref}
        rows={rows}
        className={`w-full rounded-md border bg-surface p-3 text-body-sm text-text placeholder:text-text-secondary transition-all duration-150 focus:border-teal focus:outline-none focus:ring-2 focus:ring-teal/15 disabled:cursor-not-allowed disabled:bg-canvas disabled:text-text-muted resize-y ${
          hasError ? 'border-altered focus:border-altered focus:ring-altered/15' : 'border-border'
        } ${className}`}
        aria-invalid={hasError ? true : undefined}
        {...props}
      />
    );
  }
);

Textarea.displayName = 'Textarea';
