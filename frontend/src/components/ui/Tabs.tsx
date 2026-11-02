import React, { useRef } from 'react';

export interface TabItem {
  id: string;
  label: React.ReactNode;
  badge?: React.ReactNode;
  disabled?: boolean;
}

export interface TabsProps {
  tabs: TabItem[];
  activeTab: string;
  onChange: (tabId: string) => void;
  variant?: 'segmented' | 'underline';
  className?: string;
  'aria-label'?: string;
  /**
   * Tabs get id `${idPrefix}tab-${id}` and control `${idPrefix}panel-${id}`.
   * Set a prefix when a page has more than one tab set.
   */
  idPrefix?: string;
}

export const tabId = (id: string, prefix = '') => `${prefix}tab-${id}`;
export const panelId = (id: string, prefix = '') => `${prefix}panel-${id}`;

/** WAI-ARIA tabs: arrow keys / Home / End move between tabs; only the active tab is in the Tab order. */
export const Tabs: React.FC<TabsProps> = ({
  tabs,
  activeTab,
  onChange,
  variant = 'segmented',
  className = '',
  'aria-label': ariaLabel = 'Content tabs',
  idPrefix = '',
}) => {
  const listRef = useRef<HTMLDivElement>(null);

  const onKeyDown = (e: React.KeyboardEvent) => {
    const enabled = tabs.filter((t) => !t.disabled);
    const idx = enabled.findIndex((t) => t.id === activeTab);
    let next: TabItem | undefined;
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next = enabled[(idx + 1) % enabled.length];
    else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next = enabled[(idx - 1 + enabled.length) % enabled.length];
    else if (e.key === 'Home') next = enabled[0];
    else if (e.key === 'End') next = enabled[enabled.length - 1];
    if (!next) return;
    e.preventDefault();
    onChange(next.id);
    listRef.current?.querySelector<HTMLElement>(`#${CSS.escape(tabId(next.id, idPrefix))}`)?.focus();
  };

  return (
    <div
      ref={listRef}
      role="tablist"
      aria-label={ariaLabel}
      className={
        variant === 'segmented'
          ? `inline-flex flex-wrap items-center gap-1 bg-canvas border border-border p-1 rounded-md ${className}`
          : `flex flex-wrap border-b border-border gap-x-4 ${className}`
      }
    >
      {tabs.map((tab) => {
        const isActive = activeTab === tab.id;
        const base =
          variant === 'segmented'
            ? `inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-body-md font-medium ${
                isActive ? 'bg-surface text-navy font-semibold shadow-tier-2' : 'text-text-secondary hover:text-text hover:bg-surface/60'
              }`
            : `inline-flex items-center gap-1.5 py-2 px-1 -mb-px text-body-md font-medium border-b-2 ${
                isActive ? 'border-navy text-navy font-semibold' : 'border-transparent text-text-secondary hover:text-text hover:border-border'
              }`;
        return (
          <button
            key={tab.id}
            role="tab"
            type="button"
            id={tabId(tab.id, idPrefix)}
            aria-selected={isActive}
            aria-controls={panelId(tab.id, idPrefix)}
            tabIndex={isActive ? 0 : -1}
            disabled={tab.disabled}
            onClick={() => onChange(tab.id)}
            onKeyDown={onKeyDown}
            className={`${base} disabled:opacity-50 disabled:cursor-not-allowed`}
          >
            {tab.label}
            {tab.badge !== undefined && tab.badge !== null && <span>{tab.badge}</span>}
          </button>
        );
      })}
    </div>
  );
};
