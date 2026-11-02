import React from 'react';
import { Loader2 } from 'lucide-react';
import { ButtonVariant } from './Button';

export interface IconButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  'aria-label': string; // Required for WCAG AA compliance
  variant?: ButtonVariant;
  size?: 'sm' | 'md' | 'lg';
  isLoading?: boolean;
  icon: React.ReactNode;
}

export const IconButton = React.forwardRef<HTMLButtonElement, IconButtonProps>(
  (
    {
      'aria-label': ariaLabel,
      icon,
      variant = 'secondary',
      size = 'md',
      isLoading = false,
      disabled,
      className = '',
      type = 'button',
      ...props
    },
    ref
  ) => {
    const baseStyles =
      'inline-flex items-center justify-center rounded-md transition-all duration-150 cursor-pointer select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal disabled:cursor-not-allowed disabled:opacity-50 shrink-0';

    const variantStyles: Record<ButtonVariant, string> = {
      primary: 'bg-navy text-surface hover:bg-navy-hover active:bg-text shadow-sm',
      secondary: 'bg-surface border border-border text-text-secondary hover:text-text hover:bg-canvas active:bg-border/50 shadow-sm',
      ghost: 'bg-transparent text-text-secondary hover:text-text hover:bg-canvas active:bg-border/30',
      destructive: 'bg-altered text-surface hover:bg-altered/90 shadow-sm',
      teal: 'bg-teal text-surface hover:bg-teal/90 shadow-sm',
    };

    const sizeStyles = {
      sm: 'w-7 h-7 text-xs',
      md: 'w-[38px] h-[38px] text-sm',
      lg: 'w-11 h-11 text-base',
    };

    return (
      <button
        ref={ref}
        type={type}
        aria-label={ariaLabel}
        disabled={disabled || isLoading}
        aria-busy={isLoading}
        className={`${baseStyles} ${variantStyles[variant]} ${sizeStyles[size]} ${className}`}
        {...props}
      >
        {isLoading ? (
          <Loader2 className="w-4 h-4 animate-spin shrink-0" aria-hidden="true" />
        ) : (
          icon
        )}
      </button>
    );
  }
);

IconButton.displayName = 'IconButton';
