import React from 'react';

export interface AvatarProps {
  name: string;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

/** Initials avatar. Decorative: the name is always shown or announced alongside it. */
export const Avatar: React.FC<AvatarProps> = ({ name, size = 'md', className = '' }) => {
  const initials = name
    .replace(/^(Insp|SHO|SI|Shri|Smt|Dr)\.?\s+/i, '')
    .split(/\s+/)
    .filter((w) => /^[A-Za-z]/.test(w))
    .map((w) => w[0].toUpperCase())
    .slice(-2)
    .join('');
  const sizes = { sm: 'w-7 h-7 text-[11px]', md: 'w-9 h-9 text-body-sm', lg: 'w-11 h-11 text-body-md' };
  return (
    <span
      aria-hidden="true"
      className={`inline-flex items-center justify-center rounded-full bg-navy text-surface font-semibold shrink-0 select-none ${sizes[size]} ${className}`}
    >
      {initials}
    </span>
  );
};
