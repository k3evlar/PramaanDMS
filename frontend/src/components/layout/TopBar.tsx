import React, { useEffect, useId, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, ChevronDown, LogOut, Menu, Check } from 'lucide-react';
import { PRESET_USERS } from '../../store/sessionStore';
import { signOut, switchRole, useSession } from '../../api/session';
import { LIVE } from '../../api/mode';
import { toast } from '../ui/Toast';
import { Avatar } from '../ui/Avatar';
import type { Role } from '../../types';

interface TopBarProps {
  onToggleMobileNav: () => void;
  onOpenCommandPalette: () => void;
}

export function isMacPlatform(): boolean {
  return (
    typeof navigator !== 'undefined' &&
    /mac|iphone|ipad/i.test(navigator.platform || navigator.userAgent)
  );
}

export const TopBar: React.FC<TopBarProps> = ({ onToggleMobileNav, onOpenCommandPalette }) => {
  const { user } = useSession();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuId = useId();
  const shortcut = isMacPlatform() ? '⌘K' : 'Ctrl+K';
  const roles = Object.keys(PRESET_USERS) as Role[];

  useEffect(() => {
    if (!menuOpen) return;
    (
      menuRef.current?.querySelector<HTMLElement>('[aria-checked="true"]') ??
      menuRef.current?.querySelector<HTMLElement>('[role^="menuitem"]')
    )?.focus();
    const onPointer = (e: MouseEvent) => {
      if (
        !menuRef.current?.contains(e.target as Node) &&
        !triggerRef.current?.contains(e.target as Node)
      )
        setMenuOpen(false);
    };
    document.addEventListener('mousedown', onPointer);
    return () => document.removeEventListener('mousedown', onPointer);
  }, [menuOpen]);

  const closeMenu = () => {
    setMenuOpen(false);
    triggerRef.current?.focus();
  };

  const onMenuKeyDown = (e: React.KeyboardEvent) => {
    const items = Array.from(
      menuRef.current?.querySelectorAll<HTMLElement>('[role^="menuitem"]') ?? []
    );
    const idx = items.indexOf(document.activeElement as HTMLElement);
    if (e.key === 'Escape') {
      e.preventDefault();
      closeMenu();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      items[(idx + 1) % items.length]?.focus();
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      items[(idx - 1 + items.length) % items.length]?.focus();
    } else if (e.key === 'Home') {
      e.preventDefault();
      items[0]?.focus();
    } else if (e.key === 'End') {
      e.preventDefault();
      items[items.length - 1]?.focus();
    } else if (e.key === 'Tab') {
      setMenuOpen(false);
    }
  };

  const chooseRole = async (role: Role) => {
    closeMenu();
    if (role === user.role) return;
    const next = await switchRole(role);
    toast.info(`Now acting as ${next.name}, ${next.roleTitle}.`, 'Role switched');
  };

  const handleSignOut = async (everywhere = false) => {
    if (everywhere) setMenuOpen(false);
    await signOut(everywhere);
    navigate('/login');
  };

  return (
    <header className="sticky top-0 h-16 bg-surface border-b border-border z-30 px-4 md:px-6 flex items-center justify-between gap-3 print:hidden">
      <div className="flex items-center gap-2 min-w-0 flex-1 max-w-md">
        <button
          type="button"
          onClick={onToggleMobileNav}
          className="md:hidden p-2 -ml-2 text-text-secondary hover:text-text rounded-md hover:bg-canvas"
          aria-label="Open navigation"
        >
          <Menu className="w-5 h-5" aria-hidden="true" />
        </button>

        <button
          type="button"
          onClick={onOpenCommandPalette}
          aria-keyshortcuts={isMacPlatform() ? 'Meta+K' : 'Control+K'}
          className="flex-1 min-w-0 h-[38px] flex items-center justify-between gap-2 bg-canvas border border-border rounded-md px-3 hover:border-teal text-left"
        >
          <span className="flex items-center gap-2 min-w-0">
            <Search className="w-4 h-4 text-text-secondary shrink-0" aria-hidden="true" />
            <span className="text-body-md text-text-secondary truncate">
              Search case, FIR, document or hash
            </span>
          </span>
          <kbd className="hidden sm:inline text-code-sm bg-surface border border-border text-text-secondary px-1.5 py-0.5 rounded shrink-0">
            {shortcut}
          </kbd>
        </button>
      </div>

      <div className="flex items-center gap-2 sm:gap-3 shrink-0">
        <div className="relative">
          <button
            ref={triggerRef}
            type="button"
            onClick={() => setMenuOpen((o) => !o)}
            onKeyDown={(e) => {
              if (e.key === 'ArrowDown') {
                e.preventDefault();
                setMenuOpen(true);
              }
            }}
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            aria-controls={menuOpen ? menuId : undefined}
            className="flex items-center gap-2 h-[38px] bg-surface border border-border px-2 sm:px-2.5 rounded-md hover:bg-canvas text-left"
          >
            <Avatar name={user.name} size="sm" />
            <span className="hidden sm:flex flex-col leading-tight">
              <span className="text-body-sm font-semibold text-text">{user.name}</span>
              <span className="text-body-sm text-text-secondary">{user.roleTitle}</span>
            </span>
            <span className="sr-only sm:hidden">
              {user.name}, {user.roleTitle}.
            </span>
            <span className="sr-only">{LIVE ? 'Account' : 'Switch role'}</span>
            <ChevronDown className="w-3.5 h-3.5 text-text-secondary" aria-hidden="true" />
          </button>

          {menuOpen && (
            <div
              ref={menuRef}
              id={menuId}
              role="menu"
              tabIndex={-1}
              aria-label={LIVE ? 'Account' : 'Switch role'}
              onKeyDown={onMenuKeyDown}
              className="absolute right-0 mt-1 w-72 bg-surface border border-border rounded-lg shadow-tier-2 py-1 z-50"
            >
              {LIVE ? (
                <>
                  <p className="px-3 py-2 text-body-sm text-text-secondary border-b border-border">
                    Signed in as <span className="font-mono text-text">{user.id}</span>
                  </p>
                  <button
                    type="button"
                    role="menuitem"
                    tabIndex={-1}
                    onClick={() => void handleSignOut(true)}
                    className="w-full px-3 py-2 text-left flex items-center gap-2.5 hover:bg-canvas focus:bg-canvas text-body-md"
                  >
                    <LogOut className="w-4 h-4 text-text-secondary" aria-hidden="true" /> Sign out
                    on all devices
                  </button>
                </>
              ) : (
                <>
                  <p className="px-3 py-2 text-label-caps text-text-secondary border-b border-border">
                    Switch role (demo)
                  </p>
                  {roles.map((r) => {
                    const preset = PRESET_USERS[r];
                    const active = user.role === r;
                    return (
                      <button
                        key={r}
                        type="button"
                        role="menuitemradio"
                        aria-checked={active}
                        tabIndex={-1}
                        onClick={() => chooseRole(r)}
                        className={`w-full px-3 py-2 text-left flex items-center gap-2.5 hover:bg-canvas focus:bg-canvas ${active ? 'font-semibold' : ''}`}
                      >
                        <Avatar name={preset.name} size="sm" />
                        <span className="flex-1 min-w-0">
                          <span className="block text-body-md text-text truncate">
                            {preset.name}
                          </span>
                          <span className="block text-body-sm text-text-secondary truncate">
                            {preset.roleTitle}
                          </span>
                        </span>
                        {active && <Check className="w-4 h-4 text-teal" aria-hidden="true" />}
                      </button>
                    );
                  })}
                </>
              )}
            </div>
          )}
        </div>

        <button
          type="button"
          onClick={() => void handleSignOut()}
          className="p-2 text-text-secondary hover:text-text rounded-md hover:bg-canvas"
          aria-label="Sign out"
          title="Sign out"
        >
          <LogOut className="w-4 h-4" aria-hidden="true" />
        </button>
      </div>
    </header>
  );
};
