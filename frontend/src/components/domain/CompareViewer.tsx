import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronDown, ChevronUp, Link2, Link2Off } from 'lucide-react';
import { diffLines, diffRowIndexes, type DiffRow, type Segment } from '../../lib/diff';
import { formatBytes, formatOffsetHex } from '../../lib/format';
import { Tabs } from '../ui/Tabs';
import { HashDisplay } from './HashDisplay';

export interface CompareViewerProps {
  originalText: string;
  submittedText: string;
  originalName: string;
  submittedName: string;
  className?: string;
}

type Side = 'left' | 'right';
type Mode = 'original' | 'submitted' | 'unified';

const MODE_TABS = [
  { id: 'original', label: 'Original' },
  { id: 'submitted', label: 'Submitted' },
  { id: 'unified', label: 'Unified diff' },
];

/** Removed / mutated text: red background with strike-through (spec). */
const Removed: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <del className="bg-altered-bg text-altered-text line-through decoration-altered decoration-2 rounded-sm">
    <span className="sr-only">[removed: </span>
    {children}
    <span className="sr-only">]</span>
  </del>
);

/** Added text: green background with underline (spec). */
const Added: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <ins className="bg-identical-bg text-identical-text underline decoration-identical decoration-2 underline-offset-2 rounded-sm">
    <span className="sr-only">[added: </span>
    {children}
    <span className="sr-only">]</span>
  </ins>
);

function renderSegments(segments: Segment[], side: Side) {
  return segments.map((seg, i) =>
    seg.changed ? (
      side === 'left' ? <Removed key={i}>{seg.text}</Removed> : <Added key={i}>{seg.text}</Added>
    ) : (
      <React.Fragment key={i}>{seg.text}</React.Fragment>
    )
  );
}

interface LineProps {
  rowIndex: number;
  number: number | null;
  marker: '' | '+' | '−';
  tone: 'plain' | 'removed' | 'added' | 'placeholder';
  current: boolean;
  wrap: boolean;
  children?: React.ReactNode;
}

const Line: React.FC<LineProps> = ({ rowIndex, number, marker, tone, current, wrap, children }) => {
  const bg = tone === 'removed' ? 'bg-altered-bg/50' : tone === 'added' ? 'bg-identical-bg/50' : tone === 'placeholder' ? 'bg-canvas' : '';
  return (
    <div
      data-diff-row={rowIndex}
      className={`flex ${wrap ? 'min-h-6' : 'h-6'} leading-6 ${bg} ${current ? 'outline outline-2 -outline-offset-2 outline-teal' : ''}`}
    >
      <span className="sticky left-0 w-11 shrink-0 pr-2 text-right text-text-secondary bg-canvas border-r border-border select-none">
        {number ?? <span className="sr-only">no line</span>}
      </span>
      <span
        aria-hidden="true"
        className={`w-5 shrink-0 text-center select-none font-semibold ${marker === '+' ? 'text-identical-text' : marker === '−' ? 'text-altered-text' : ''}`}
      >
        {marker}
      </span>
      <span className={`pr-4 ${wrap ? 'whitespace-pre-wrap break-words min-w-0' : 'whitespace-pre print:whitespace-pre-wrap print:break-all'}`}>{children}</span>
    </div>
  );
};

/** Lines of one side. `aligned` inserts blank placeholders so both panes line up row for row. */
function sideLines(rows: DiffRow[], side: Side, aligned: boolean, currentRow: number | null, wrap: boolean) {
  const out: React.ReactNode[] = [];
  rows.forEach((row, idx) => {
    const current = idx === currentRow;
    const common = { rowIndex: idx, current, wrap };
    if (row.kind === 'same') {
      out.push(
        <Line key={idx} {...common} number={side === 'left' ? row.left : row.right} marker="" tone="plain">
          {row.text}
        </Line>
      );
    } else if (row.kind === 'changed') {
      out.push(
        <Line key={idx} {...common} number={side === 'left' ? row.left : row.right} marker={side === 'left' ? '−' : '+'} tone={side === 'left' ? 'removed' : 'added'}>
          {renderSegments(side === 'left' ? row.leftSegments : row.rightSegments, side)}
        </Line>
      );
    } else if (row.kind === 'removed') {
      if (side === 'left') {
        out.push(
          <Line key={idx} {...common} number={row.left} marker="−" tone="removed">
            <Removed>{row.text}</Removed>
          </Line>
        );
      } else if (aligned) {
        out.push(<Line key={idx} {...common} number={null} marker="" tone="placeholder" />);
      }
    } else if (side === 'right') {
      out.push(
        <Line key={idx} {...common} number={row.right} marker="+" tone="added">
          <Added>{row.text}</Added>
        </Line>
      );
    } else if (aligned) {
      out.push(<Line key={idx} {...common} number={null} marker="" tone="placeholder" />);
    }
  });
  return out;
}

function unifiedLines(rows: DiffRow[], currentRow: number | null) {
  const out: React.ReactNode[] = [];
  rows.forEach((row, idx) => {
    const current = idx === currentRow;
    const common = { rowIndex: idx, current, wrap: true };
    if (row.kind === 'same') {
      out.push(
        <Line key={idx} {...common} number={row.right} marker="" tone="plain">
          {row.text}
        </Line>
      );
    } else if (row.kind === 'changed') {
      out.push(
        <Line key={`${idx}-l`} {...common} number={row.left} marker="−" tone="removed">
          {renderSegments(row.leftSegments, 'left')}
        </Line>,
        <Line key={`${idx}-r`} {...common} number={row.right} marker="+" tone="added">
          {renderSegments(row.rightSegments, 'right')}
        </Line>
      );
    } else if (row.kind === 'removed') {
      out.push(
        <Line key={idx} {...common} number={row.left} marker="−" tone="removed">
          <Removed>{row.text}</Removed>
        </Line>
      );
    } else {
      out.push(
        <Line key={idx} {...common} number={row.right} marker="+" tone="added">
          <Added>{row.text}</Added>
        </Line>
      );
    }
  });
  return out;
}

interface PaneProps {
  title: string;
  fileName: string;
  paneRef?: React.RefObject<HTMLDivElement>;
  onScroll?: () => void;
  children: React.ReactNode;
  className?: string;
}

const Pane: React.FC<PaneProps> = ({ title, fileName, paneRef, onScroll, children, className = '' }) => (
  <div className={`min-w-0 flex flex-col ${className}`}>
    <div className="px-3 py-2 border-b border-border bg-canvas">
      <p className="text-label-caps text-text-secondary">{title}</p>
      <p className="text-code-md text-text truncate" title={fileName}>
        {fileName}
      </p>
    </div>
    {/* A scrollable region must be reachable by keyboard (WCAG 2.1.1). */}
    {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex */}
    <div tabIndex={0}
      ref={paneRef}
      onScroll={onScroll}
      role="region"
      aria-label={`${title}: ${fileName}`}
      className="max-h-[28rem] overflow-auto font-mono text-code-md text-text print:max-h-none print:overflow-visible"
    >
      <div className="w-max min-w-full print:w-full">{children}</div>
    </div>
  </div>
);

/**
 * Side-by-side text comparison with synchronized scrolling and a "Diff N of M"
 * jump control. Below 1280px it switches to Original / Submitted / Unified tabs.
 */
export const CompareViewer: React.FC<CompareViewerProps> = ({ originalText, submittedText, originalName, submittedName, className = '' }) => {
  const rows = useMemo(() => diffLines(originalText, submittedText), [originalText, submittedText]);
  const diffs = useMemo(() => diffRowIndexes(rows), [rows]);
  const [current, setCurrent] = useState(0);
  const [jumped, setJumped] = useState(0);
  const [sync, setSync] = useState(true);
  const [mode, setMode] = useState<Mode>('unified');
  const rootRef = useRef<HTMLDivElement>(null);
  const leftRef = useRef<HTMLDivElement>(null);
  const rightRef = useRef<HTMLDivElement>(null);

  const currentRow = diffs.length ? diffs[current] : null;

  // Scroll the selected difference into view (only after the user navigates).
  useEffect(() => {
    if (!jumped || currentRow === null) return;
    rootRef.current?.querySelectorAll<HTMLElement>(`[data-diff-row="${currentRow}"]`).forEach((el) => {
      if (el.offsetParent !== null) el.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
    });
  }, [jumped, currentRow]);

  const go = (delta: number) => {
    if (!diffs.length) return;
    setCurrent((c) => (c + delta + diffs.length) % diffs.length);
    setJumped((n) => n + 1);
  };

  const mirror = (from: React.RefObject<HTMLDivElement>, to: React.RefObject<HTMLDivElement>) => () => {
    if (!sync || !from.current || !to.current) return;
    // Equal values fire no event, so the two handlers cannot loop.
    if (to.current.scrollTop !== from.current.scrollTop) to.current.scrollTop = from.current.scrollTop;
    if (to.current.scrollLeft !== from.current.scrollLeft) to.current.scrollLeft = from.current.scrollLeft;
  };

  return (
    <div ref={rootRef} className={`bg-surface border border-border rounded-lg overflow-hidden ${className}`}>
      <div role="toolbar" aria-label="Comparison controls" className="flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2 border-b border-border bg-surface shadow-tier-2 no-print">
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => go(-1)}
            disabled={diffs.length === 0}
            aria-label="Previous difference"
            className="p-1.5 rounded-md border border-border text-text hover:bg-canvas disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <ChevronUp className="w-4 h-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            onClick={() => go(1)}
            disabled={diffs.length === 0}
            aria-label="Next difference"
            className="p-1.5 rounded-md border border-border text-text hover:bg-canvas disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <ChevronDown className="w-4 h-4" aria-hidden="true" />
          </button>
          <span className="ml-1 text-code-md text-text" aria-live="polite">
            {diffs.length ? `Diff ${current + 1} of ${diffs.length}` : 'No line differences'}
          </span>
        </div>

        <button
          type="button"
          onClick={() => setSync((s) => !s)}
          aria-pressed={sync}
          className="hidden xl:inline-flex items-center gap-1.5 h-8 px-2.5 rounded-md border border-border text-body-sm text-text hover:bg-canvas"
        >
          {sync ? <Link2 className="w-4 h-4 text-teal" aria-hidden="true" /> : <Link2Off className="w-4 h-4 text-text-secondary" aria-hidden="true" />}
          Synchronized scroll {sync ? 'on' : 'off'}
        </button>

        <div className="xl:hidden">
          <Tabs tabs={MODE_TABS} activeTab={mode} onChange={(id) => setMode(id as Mode)} aria-label="Comparison view" />
        </div>

        <div className="flex items-center gap-3 ml-auto text-body-sm text-text-secondary">
          <span className="flex items-center gap-1">
            <span aria-hidden="true" className="font-mono font-semibold text-identical-text">+</span>
            <ins className="bg-identical-bg text-identical-text underline decoration-identical decoration-2 underline-offset-2 px-1 rounded-sm">added</ins>
          </span>
          <span className="flex items-center gap-1">
            <span aria-hidden="true" className="font-mono font-semibold text-altered-text">−</span>
            <del className="bg-altered-bg text-altered-text line-through decoration-altered decoration-2 px-1 rounded-sm">removed</del>
          </span>
        </div>
      </div>

      {/* ≥1280px: side by side */}
      <div className="hidden xl:grid grid-cols-2 divide-x divide-border print:grid">
        <Pane title="Sealed original" fileName={originalName} paneRef={leftRef} onScroll={mirror(leftRef, rightRef)}>
          {sideLines(rows, 'left', true, currentRow, false)}
        </Pane>
        <Pane title="Submitted copy" fileName={submittedName} paneRef={rightRef} onScroll={mirror(rightRef, leftRef)}>
          {sideLines(rows, 'right', true, currentRow, false)}
        </Pane>
      </div>

      {/* <1280px: one view at a time */}
      <div role="tabpanel" id={`panel-${mode}`} aria-labelledby={`tab-${mode}`} className="xl:hidden print:hidden">
        {mode === 'original' && (
          <Pane title="Sealed original" fileName={originalName}>
            {sideLines(rows, 'left', false, currentRow, true)}
          </Pane>
        )}
        {mode === 'submitted' && (
          <Pane title="Submitted copy" fileName={submittedName}>
            {sideLines(rows, 'right', false, currentRow, true)}
          </Pane>
        )}
        {mode === 'unified' && (
          <Pane title="Unified diff" fileName={`${originalName} → ${submittedName}`}>
            {unifiedLines(rows, currentRow)}
          </Pane>
        )}
      </div>
    </div>
  );
};

export interface MetadataComparisonProps {
  original: { name: string; size: number; type: string; sha256: string };
  submitted: { name: string; size: number; type: string; sha256: string };
  firstDiffOffset: number | null;
  className?: string;
}

/** Used instead of the text viewer when either file is not text. */
export const MetadataComparison: React.FC<MetadataComparisonProps> = ({ original, submitted, firstDiffOffset, className = '' }) => {
  const rows: Array<{ label: string; a: React.ReactNode; b: React.ReactNode; same: boolean }> = [
    { label: 'File name', a: original.name, b: submitted.name, same: original.name === submitted.name },
    { label: 'Size', a: formatBytes(original.size), b: formatBytes(submitted.size), same: original.size === submitted.size },
    { label: 'Type', a: original.type || 'Unknown', b: submitted.type || 'Unknown', same: original.type === submitted.type },
    {
      label: 'SHA-256',
      a: <HashDisplay hash={original.sha256} compact keep={12} label="Sealed SHA-256" />,
      b: <HashDisplay hash={submitted.sha256} compact keep={12} label="Submitted SHA-256" />,
      same: original.sha256 === submitted.sha256,
    },
  ];
  return (
    <div className={`bg-surface border border-border rounded-lg overflow-x-auto ${className}`}>
      <table className="w-full border-collapse">
        <caption className="sr-only">File metadata comparison</caption>
        <thead>
          <tr className="bg-canvas border-b border-border">
            {['Property', 'Sealed original', 'Submitted copy', 'Result'].map((h) => (
              <th key={h} scope="col" className="h-10 px-4 text-left text-label-caps text-text-secondary">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className="h-12 border-b border-border last:border-b-0">
              <th scope="row" className="px-4 text-left text-body-md font-semibold text-text">
                {r.label}
              </th>
              <td className="px-4 py-2 text-body-md font-mono break-all">{r.a}</td>
              <td className="px-4 py-2 text-body-md font-mono break-all">{r.b}</td>
              <td className={`px-4 text-body-md font-semibold ${r.same ? 'text-identical-text' : 'text-altered-text'}`}>{r.same ? 'Same' : 'Differs'}</td>
            </tr>
          ))}
          <tr className="h-12">
            <th scope="row" className="px-4 text-left text-body-md font-semibold text-text">
              First differing byte
            </th>
            <td colSpan={3} className="px-4 py-2 text-body-md font-mono">
              {original.sha256 === submitted.sha256 ? (
                <span className="font-sans text-text-secondary">None: the files are byte-identical</span>
              ) : firstDiffOffset === null ? (
                <span className="font-sans text-text-secondary">Not available (the sealed original's bytes are not retained for this file type)</span>
              ) : (
                <>
                  {formatOffsetHex(firstDiffOffset)} <span className="text-text-secondary">(byte {firstDiffOffset.toLocaleString('en-IN')})</span>
                </>
              )}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  );
};
