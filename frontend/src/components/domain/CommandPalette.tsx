import React, { useEffect, useId, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, Folder, FileText, Fingerprint, ArrowRight, Loader2, LayoutGrid, type LucideIcon } from 'lucide-react';
import { searchEverything, type SearchKind, type SearchResult } from '../../api/search';
import { isMacPlatform } from '../layout/TopBar';

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
}

const KIND_META: Record<SearchKind, { label: string; icon: LucideIcon }> = {
  page: { label: 'Page', icon: LayoutGrid },
  case: { label: 'Case', icon: Folder },
  document: { label: 'Sealed document', icon: FileText },
  verification: { label: 'Verification', icon: Fingerprint },
};

export const CommandPalette: React.FC<CommandPaletteProps> = ({ isOpen, onClose }) => {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);
  const dialogRef = useRef<HTMLDivElement>(null);
  const returnFocus = useRef<HTMLElement | null>(null);
  const navigate = useNavigate();
  const listId = useId();

  useEffect(() => {
    if (!isOpen) return;
    returnFocus.current = document.activeElement as HTMLElement | null;
    setQuery('');
    setActive(0);
    inputRef.current?.focus();
    return () => returnFocus.current?.focus();
  }, [isOpen]);

  useEffect(() => {
    if (!isOpen) return;
    let cancelled = false;
    setLoading(true);
    const timer = setTimeout(() => {
      searchEverything(query).then((r) => {
        if (cancelled) return;
        setResults(r);
        setActive(0);
        setLoading(false);
      });
    }, 120);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [query, isOpen]);

  if (!isOpen) return null;

  const select = (item: SearchResult) => {
    onClose();
    navigate(item.to);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      onClose();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => (results.length ? (i + 1) % results.length : 0));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => (results.length ? (i - 1 + results.length) % results.length : 0));
    } else if (e.key === 'Enter' && results[active]) {
      e.preventDefault();
      select(results[active]);
    } else if (e.key === 'Tab') {
      // Only the input is focusable; keep focus inside the dialog.
      e.preventDefault();
    }
  };

  const optionId = (i: number) => `${listId}-opt-${i}`;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center p-4 pt-16 sm:pt-24">
      <div className="fixed inset-0 bg-navy/50" onClick={onClose} aria-hidden="true" />
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-label="Search"
        className="relative w-full max-w-xl bg-surface rounded-lg shadow-tier-3 border border-navy/10 overflow-hidden flex flex-col"
      >
        <div className="flex items-center gap-3 px-4 h-14 border-b border-border">
          {loading ? (
            <Loader2 className="w-5 h-5 text-teal animate-spin shrink-0" aria-hidden="true" />
          ) : (
            <Search className="w-5 h-5 text-teal shrink-0" aria-hidden="true" />
          )}
          <input
            ref={inputRef}
            type="text"
            role="combobox"
            aria-expanded="true"
            aria-controls={listId}
            aria-activedescendant={results[active] ? optionId(active) : undefined}
            aria-autocomplete="list"
            aria-label="Search cases, FIRs, document IDs and hashes"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Case number, FIR, document ID or hash…"
            className="w-full bg-transparent text-body-lg text-text placeholder:text-text-secondary focus:outline-none"
          />
          <kbd className="hidden sm:inline text-code-sm text-text-secondary border border-border rounded px-1.5 py-0.5">Esc</kbd>
        </div>

        <ul id={listId} role="listbox" aria-label="Results" className="max-h-80 overflow-y-auto p-2">
          {!loading && results.length === 0 && (
            <li className="p-6 text-center text-body-md text-text-secondary">No results for “{query}”.</li>
          )}
          {results.map((item, i) => {
            const meta = KIND_META[item.kind];
            const Icon = meta.icon;
            const isActive = i === active;
            return (
              // Keyboard selection is handled by the combobox input via aria-activedescendant.
              // eslint-disable-next-line jsx-a11y/click-events-have-key-events
              <li
                key={item.id}
                id={optionId(i)}
                role="option"
                aria-selected={isActive}
                onClick={() => select(item)}
                onMouseMove={() => setActive(i)}
                className={`flex items-center gap-3 px-3 py-2 rounded-md cursor-pointer ${isActive ? 'bg-canvas ring-1 ring-teal' : ''}`}
              >
                <span className="w-8 h-8 rounded-md bg-canvas border border-border flex items-center justify-center shrink-0">
                  <Icon className="w-4 h-4 text-navy" aria-hidden="true" />
                </span>
                <span className="flex-1 min-w-0">
                  <span className={`block text-body-md truncate ${item.kind === 'page' ? '' : 'font-mono'}`}>{item.title}</span>
                  <span className="block text-body-sm text-text-secondary truncate">{item.subtitle}</span>
                </span>
                <span className="text-body-sm text-text-secondary shrink-0 hidden sm:inline">{meta.label}</span>
                <ArrowRight className="w-3.5 h-3.5 text-text-secondary shrink-0" aria-hidden="true" />
              </li>
            );
          })}
        </ul>

        <div className="px-4 py-2 border-t border-border bg-canvas flex flex-wrap gap-x-4 gap-y-1 text-body-sm text-text-secondary">
          <span>↑ ↓ to move</span>
          <span>Enter to open</span>
          <span>Esc to close</span>
          <span className="ml-auto">{isMacPlatform() ? '⌘K' : 'Ctrl+K'} toggles search</span>
        </div>
      </div>
    </div>
  );
};
