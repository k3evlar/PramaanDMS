import React, { useId, useRef } from 'react';
import { X } from 'lucide-react';
import { useFocusTrap } from './useFocusTrap';

export interface DrawerProps {
  isOpen: boolean;
  onClose: () => void;
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  children: React.ReactNode;
  footer?: React.ReactNode;
  width?: 'sm' | 'md' | 'lg' | 'xl';
}

/** Right-hand panel (Tier 3) with focus trap, Esc to close and focus return. */
export const Drawer: React.FC<DrawerProps> = ({ isOpen, onClose, title, subtitle, children, footer, width = 'md' }) => {
  const ref = useRef<HTMLDivElement>(null);
  const titleId = useId();
  useFocusTrap(ref, isOpen, onClose);

  if (!isOpen) return null;

  const widths = { sm: 'max-w-sm', md: 'max-w-md', lg: 'max-w-lg', xl: 'max-w-xl' };

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-navy/50" onClick={onClose} aria-hidden="true" />
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className={`relative w-full ${widths[width]} h-full bg-surface border-l border-navy/10 shadow-tier-3 flex flex-col outline-none`}
      >
        <div className="px-5 py-4 border-b border-border flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 id={titleId} className="text-headline-md text-navy">
              {title}
            </h2>
            {subtitle && <p className="text-body-md text-text-secondary mt-0.5">{subtitle}</p>}
          </div>
          <button type="button" onClick={onClose} className="p-1.5 -mr-1.5 text-text-secondary hover:text-text rounded-md hover:bg-canvas" aria-label="Close panel">
            <X className="w-4 h-4" aria-hidden="true" />
          </button>
        </div>
        <div className="flex-1 p-5 overflow-y-auto">{children}</div>
        {footer && <div className="p-4 border-t border-border bg-canvas flex flex-wrap gap-2">{footer}</div>}
      </div>
    </div>
  );
};
