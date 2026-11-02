import React from 'react';

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  tier?: 1 | 2 | 3;
  padding?: 'none' | 'sm' | 'md' | 'lg';
}

export const Card = React.forwardRef<HTMLDivElement, CardProps>(
  ({ children, tier = 1, padding = 'md', className = '', ...props }, ref) => {
    const tierStyles: Record<1 | 2 | 3, string> = {
      1: 'bg-surface border border-border',
      2: 'bg-surface border border-border shadow-tier-2',
      3: 'bg-surface border border-border shadow-tier-3',
    };

    const paddingStyles = {
      none: '',
      sm: 'p-3',
      md: 'p-4 sm:p-5',
      lg: 'p-6',
    };

    return (
      <div
        ref={ref}
        className={`rounded-lg ${tierStyles[tier]} ${paddingStyles[padding]} overflow-hidden ${className}`}
        {...props}
      >
        {children}
      </div>
    );
  }
);

Card.displayName = 'Card';
