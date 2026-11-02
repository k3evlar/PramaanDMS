import React from 'react';
import { Check } from 'lucide-react';

export interface StepDef {
  label: string;
  description?: string;
}

export interface StepperProps {
  steps: StepDef[];
  /** 0-based index of the active step. Steps before it are complete. */
  current: number;
  /** Set when every step is finished (e.g. after sealing). */
  allComplete?: boolean;
  className?: string;
}

/**
 * Horizontal stepper. Spec: completed nodes navy with white icon, the active
 * step a teal ring, future steps #E1E6EB with muted text; 1px connectors.
 */
export const Stepper: React.FC<StepperProps> = ({ steps, current, allComplete = false, className = '' }) => (
  <nav aria-label="Progress" className={className}>
    <ol className="flex items-start">
      {steps.map((step, i) => {
        const done = allComplete || i < current;
        const active = !allComplete && i === current;
        const state = done ? 'completed' : active ? 'current' : 'upcoming';
        return (
          <li key={step.label} className="flex-1 flex flex-col items-center relative min-w-0" aria-current={active ? 'step' : undefined}>
            {i > 0 && (
              <span
                aria-hidden="true"
                className={`absolute top-4 right-1/2 w-full h-px ${done || active ? 'bg-navy' : 'bg-border'}`}
              />
            )}
            <span
              className={`relative z-10 w-8 h-8 rounded-full flex items-center justify-center text-code-md font-semibold ${
                done
                  ? 'bg-navy text-surface'
                  : active
                    ? 'bg-surface text-teal border border-teal ring-2 ring-teal/25'
                    : 'bg-border text-text-secondary'
              }`}
            >
              {done ? <Check className="w-4 h-4" strokeWidth={3} aria-hidden="true" /> : <span aria-hidden="true">{i + 1}</span>}
            </span>
            <span className={`mt-2 text-center text-body-sm sm:text-body-md px-1 ${active ? 'text-navy font-semibold' : done ? 'text-text' : 'text-text-secondary'}`}>
              <span className="sr-only">
                Step {i + 1} of {steps.length}, {state}:{' '}
              </span>
              {step.label}
            </span>
            {step.description && <span className="hidden md:block text-body-sm text-text-secondary text-center px-1">{step.description}</span>}
          </li>
        );
      })}
    </ol>
  </nav>
);
