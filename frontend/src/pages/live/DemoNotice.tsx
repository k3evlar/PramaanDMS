import React from 'react';
import { FlaskConical } from 'lucide-react';

/** Phase of BUILD_PLAN.md that makes each demo screen real. */
export const DEMO_SCREENS: Record<string, string> = {
  '/dashboard': 'Phase 26 (reports and UI polish)',
  '/verify': 'Phase 8 (verify)',
  '/audit': 'Phases 20 and 21 (transparency log, chain of custody)',
  '/access-requests': 'Phase 17 (access control)',
  '/investigation-tools': 'Phases 24 and 25 (tamper window, backdating checks)',
  '/reports': 'Phase 26 (reports)',
  '/settings': 'Phase 16 (authentication) and later',
};

/**
 * Shown above a screen the backend does not serve yet (live mode only). Its data comes from the
 * in-browser demo and is not connected to the cases and documents on the server.
 */
export const DemoNotice: React.FC<{ path: string; children: React.ReactNode }> = ({ path, children }) => (
  <>
    <p role="note" className="flex gap-2 items-start bg-inconclusive-bg text-inconclusive-text rounded-lg p-3 mb-4 text-body-md">
      <FlaskConical className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
      <span>
        <strong>Demo data.</strong> This screen does not use the server yet, so nothing here is connected to your real cases
        and documents. The real version arrives in {DEMO_SCREENS[path] ?? 'a later phase'}.
      </span>
    </p>
    {children}
  </>
);
