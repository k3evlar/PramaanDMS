import React, { useId } from 'react';

export interface FieldProps {
  label?: React.ReactNode;
  id?: string;
  error?: string;
  helpText?: string;
  required?: boolean;
  className?: string;
  children: React.ReactElement<{
    id?: string;
    'aria-describedby'?: string;
    hasError?: boolean;
    required?: boolean;
  }>;
}

export const Field: React.FC<FieldProps> = ({
  label,
  id: providedId,
  error,
  helpText,
  required,
  className = '',
  children,
}) => {
  const generatedId = useId();
  const id = providedId || generatedId;
  const helpId = helpText ? `${id}-help` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [helpId, errorId].filter(Boolean).join(' ') || undefined;

  return (
    <div className={`flex flex-col gap-1 w-full ${className}`}>
      {label && (
        <label
          htmlFor={id}
          className="text-label-caps text-text-secondary uppercase tracking-wider text-[11px] font-semibold"
        >
          {label}
          {required && <span className="text-altered ml-1" aria-hidden="true">*</span>}
        </label>
      )}

      {React.cloneElement(children, {
        id,
        'aria-describedby': describedBy,
        hasError: Boolean(error),
        required,
      })}

      {error ? (
        <p id={errorId} className="text-body-sm text-altered text-[11px] mt-0.5 flex items-center gap-1 font-medium" role="alert">
          {error}
        </p>
      ) : helpText ? (
        <p id={helpId} className="text-body-sm text-text-secondary text-[11px] mt-0.5">
          {helpText}
        </p>
      ) : null}
    </div>
  );
};
