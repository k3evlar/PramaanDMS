import React from 'react';

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  hasError?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
}

export const Input = React.forwardRef<HTMLInputElement, InputProps>(
  ({ className = '', hasError, leftIcon, rightIcon, ...props }, ref) => {
    return (
      <div className="relative flex items-center w-full">
        {leftIcon && (
          <div className="absolute left-3 text-text-secondary pointer-events-none flex items-center">
            {leftIcon}
          </div>
        )}
        <input
          ref={ref}
          className={`h-[38px] w-full rounded-md border bg-surface px-3 text-body-sm text-text placeholder:text-text-secondary transition-all duration-150 focus:border-teal focus:outline-none focus:ring-2 focus:ring-teal/15 disabled:cursor-not-allowed disabled:bg-canvas disabled:text-text-muted ${
            leftIcon ? 'pl-9' : ''
          } ${rightIcon ? 'pr-9' : ''} ${
            hasError ? 'border-altered focus:border-altered focus:ring-altered/15' : 'border-border'
          } ${className}`}
          aria-invalid={hasError ? true : undefined}
          {...props}
        />
        {rightIcon && (
          <div className="absolute right-3 text-text-secondary pointer-events-none flex items-center">
            {rightIcon}
          </div>
        )}
      </div>
    );
  }
);

Input.displayName = 'Input';
