import React, { useId } from 'react';
import { Check } from 'lucide-react';

export interface CheckboxProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, 'type'> {
  label: React.ReactNode;
  description?: React.ReactNode;
}

export const Checkbox = React.forwardRef<HTMLInputElement, CheckboxProps>(
  ({ id: providedId, label, description, className = '', disabled, ...props }, ref) => {
    const generated = useId();
    const id = providedId ?? generated;
    const descId = description ? `${id}-desc` : undefined;
    return (
      <div className={`flex items-start gap-2.5 ${disabled ? 'opacity-60' : ''} ${className}`}>
        <span className="relative flex mt-0.5 shrink-0">
          <input
            ref={ref}
            id={id}
            type="checkbox"
            disabled={disabled}
            aria-describedby={descId}
            className="peer w-4 h-4 appearance-none rounded-sm border border-text-secondary bg-surface checked:bg-navy checked:border-navy cursor-pointer disabled:cursor-not-allowed focus-visible:border-teal"
            {...props}
          />
          <Check
            className="pointer-events-none absolute inset-0 m-auto w-3 h-3 text-surface opacity-0 peer-checked:opacity-100"
            strokeWidth={3.5}
            aria-hidden="true"
          />
        </span>
        <span className="flex flex-col">
          <label htmlFor={id} className={`text-body-md text-text ${disabled ? 'cursor-not-allowed' : 'cursor-pointer'}`}>
            {label}
          </label>
          {description && (
            <span id={descId} className="text-body-sm text-text-secondary">
              {description}
            </span>
          )}
        </span>
      </div>
    );
  }
);

Checkbox.displayName = 'Checkbox';
