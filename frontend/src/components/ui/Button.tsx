import React from 'react';
import { Loader2 } from 'lucide-react';

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'destructive' | 'teal';
export type ButtonSize = 'sm' | 'md' | 'lg';

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  isLoading?: boolean;
  leftIcon?: React.ReactNode;
  rightIcon?: React.ReactNode;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      children,
      variant = 'primary',
      size = 'md',
      isLoading = false,
      leftIcon,
      rightIcon,
      disabled,
      className = '',
      type = 'button',
      ...props
    },
    ref
  ) => {
    const baseStyles =
      'inline-flex items-center justify-center font-medium rounded-md transition-all duration-150 cursor-pointer select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal disabled:cursor-not-allowed disabled:opacity-50';

    const variantStyles: Record<ButtonVariant, string> = {
      primary: 'bg-navy text-surface hover:bg-navy-hover active:bg-text shadow-sm',
      secondary: 'bg-surface border border-border text-text hover:bg-canvas active:bg-border/50 shadow-sm',
      ghost: 'bg-transparent text-text hover:bg-canvas active:bg-border/30',
      destructive: 'bg-altered text-surface hover:bg-altered/90 active:bg-altered/80 shadow-sm',
      teal: 'bg-teal text-surface hover:bg-teal/90 active:bg-teal/80 shadow-sm',
    };

    const sizeStyles: Record<ButtonSize, string> = {
      sm: 'h-8 px-2.5 text-body-sm gap-1.5',
      md: 'h-[38px] px-3.5 text-body-sm gap-2',
      lg: 'h-11 px-5 text-body-lg gap-2.5',
    };

    return (
      <button
        ref={ref}
        type={type}
        disabled={disabled || isLoading}
        aria-busy={isLoading}
        className={`${baseStyles} ${variantStyles[variant]} ${sizeStyles[size]} ${className}`}
        {...props}
      >
        {isLoading ? (
          <Loader2 className="w-4 h-4 animate-spin shrink-0" aria-hidden="true" />
        ) : (
          leftIcon
        )}
        <span>{children}</span>
        {!isLoading && rightIcon}
      </button>
    );
  }
);

Button.displayName = 'Button';
