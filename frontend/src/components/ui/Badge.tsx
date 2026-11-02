import React from 'react';

export type BadgeVariant =
  | 'neutral'
  | 'primary'
  | 'identical'
  | 'equivalent'
  | 'altered'
  | 'inconclusive'
  | 'outline';

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  withDot?: boolean;
  dotColor?: string;
  icon?: React.ReactNode;
}

export const Badge: React.FC<BadgeProps> = ({
  children,
  variant = 'neutral',
  withDot = false,
  dotColor,
  icon,
  className = '',
  ...props
}) => {
  const variantStyles: Record<BadgeVariant, { bg: string; text: string; dot: string }> = {
    neutral: {
      bg: 'bg-canvas border border-border',
      text: 'text-text',
      dot: 'bg-text-secondary',
    },
    primary: {
      bg: 'bg-navy',
      text: 'text-surface',
      dot: 'bg-teal',
    },
    identical: {
      bg: 'bg-identical-bg border border-identical/20',
      text: 'text-identical-text font-semibold',
      dot: 'bg-identical',
    },
    equivalent: {
      bg: 'bg-equivalent-bg border border-equivalent/20',
      text: 'text-equivalent-text font-semibold',
      dot: 'bg-equivalent',
    },
    altered: {
      bg: 'bg-altered-bg border border-altered/20',
      text: 'text-altered-text font-semibold',
      dot: 'bg-altered',
    },
    inconclusive: {
      bg: 'bg-inconclusive-bg border border-inconclusive/20',
      text: 'text-inconclusive-text font-semibold',
      dot: 'bg-inconclusive',
    },
    outline: {
      bg: 'bg-transparent border border-border',
      text: 'text-text-secondary',
      dot: 'bg-text-muted',
    },
  };

  const v = variantStyles[variant];

  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[11px] leading-tight font-medium ${v.bg} ${v.text} ${className}`}
      {...props}
    >
      {withDot && (
        <span
          className={`w-1.5 h-1.5 rounded-full shrink-0 ${dotColor || v.dot}`}
          aria-hidden="true"
        />
      )}
      {icon && <span className="shrink-0 flex items-center">{icon}</span>}
      <span>{children}</span>
    </span>
  );
};
