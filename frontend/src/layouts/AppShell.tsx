import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { Sidebar } from '../components/layout/Sidebar';
import { TopBar } from '../components/layout/TopBar';
import { CommandPalette } from '../components/domain/CommandPalette';
import { ToastContainer } from '../components/ui/Toast';
import { checkSession, useSession } from '../api/session';
import { LIVE } from '../api/mode';

const PageFallback: React.FC = () => (
  <div
    role="status"
    className="py-16 flex items-center justify-center gap-2 text-body-md text-text-secondary"
  >
    <Loader2 className="w-5 h-5 animate-spin text-teal" aria-hidden="true" /> Loading page…
  </div>
);

export const AppShell: React.FC = () => {
  const { signedIn } = useSession();
  const location = useLocation();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [commandPaletteOpen, setCommandPaletteOpen] = useState(false);
  const closeMobileNav = useCallback(() => setMobileNavOpen(false), []);
  const closePalette = useCallback(() => setCommandPaletteOpen(false), []);

  // Live mode: a session remembered by this browser may have ended on the server (idle or 8-hour
  // limit, or signed out elsewhere). Ask once on load; a 401 sends the user to the sign-in screen.
  useEffect(() => {
    if (LIVE && signedIn) void checkSession();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCommandPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  // After in-app navigation, move focus to the page so screen readers start at the new content.
  // Not on first load: there the skip link should be the first Tab stop.
  const firstPath = useRef(location.pathname);
  useEffect(() => {
    setMobileNavOpen(false);
    if (location.pathname === firstPath.current) return;
    firstPath.current = '';
    document.getElementById('main-content')?.focus({ preventScroll: true });
  }, [location.pathname]);

  if (!signedIn) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }

  return (
    <div className="min-h-screen bg-canvas text-text">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-[60] focus:px-4 focus:py-2 focus:bg-navy focus:text-surface focus:rounded-md font-medium text-body-md"
      >
        Skip to content
      </a>

      <Sidebar mobileOpen={mobileNavOpen} onCloseMobile={closeMobileNav} />

      <div className="flex flex-col min-h-screen md:pl-16 xl:pl-60 print:pl-0">
        <TopBar
          onToggleMobileNav={() => setMobileNavOpen(true)}
          onOpenCommandPalette={() => setCommandPaletteOpen(true)}
        />
        <main
          id="main-content"
          tabIndex={-1}
          className="flex-1 w-full max-w-[1728px] mx-auto px-4 py-6 md:px-6 xl:px-8 outline-none print:p-0"
        >
          <React.Suspense fallback={<PageFallback />}>
            <Outlet />
          </React.Suspense>
        </main>
      </div>

      <CommandPalette isOpen={commandPaletteOpen} onClose={closePalette} />
      <ToastContainer />
    </div>
  );
};
