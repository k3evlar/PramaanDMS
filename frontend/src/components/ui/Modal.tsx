import React, { useId, useRef } from 'react';
import { X } from 'lucide-react';
import { useFocusTrap } from './useFocusTrap';

export interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
  maxWidth?: 'sm' | 'md' | 'lg' | 'xl' | '2xl';
  /** Element to focus first (defaults to the first focusable element). */
  initialFocusRef?: React.RefObject<HTMLElement>;
}

/** Tier 3 dialog: focus trap, Esc to close, focus returns to the trigger. */
export const Modal: React.FC<ModalProps> = ({ isOpen, onClose, title, subtitle, children, footer, maxWidth = 'md', initialFocusRef }) => {
  const ref = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const subtitleId = useId();
  useFocusTrap(ref, isOpen, onClose, initialFocusRef);

  if (!isOpen) return null;

  const widths = { sm: 'max-w-sm', md: 'max-w-md', lg: 'max-w-lg', xl: 'max-w-xl', '2xl': 'max-w-2xl' };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-navy/50" onClick={onClose} aria-hidden="true" />
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={subtitle ? subtitleId : undefined}
        tabIndex={-1}
        className={`relative w-full ${widths[maxWidth]} max-h-[90vh] bg-surface rounded-lg border border-navy/10 shadow-tier-3 flex flex-col outline-none`}
      >
        <div className="px-5 py-4 border-b border-border flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 id={titleId} className="text-headline-md text-navy">
              {title}
            </h2>
            {subtitle && (
              <p id={subtitleId} className="text-body-md text-text-secondary mt-0.5">
                {subtitle}
              </p>
            )}
          </div>
          <button type="button" onClick={onClose} className="p-1.5 -mr-1.5 text-text-secondary hover:text-text rounded-md hover:bg-canvas" aria-label="Close dialog">
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
        <div className="p-5 overflow-y-auto">{children}</div>
        {footer && <div className="px-5 py-3 border-t border-border bg-canvas flex flex-wrap items-center justify-end gap-2 rounded-b-lg">{footer}</div>}
      </div>
    </div>
  );
};
