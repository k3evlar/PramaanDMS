export interface Segment {
  text: string;
  changed: boolean;
}

export type DiffRow =
  | { kind: 'same'; left: number; right: number; text: string }
  | { kind: 'changed'; left: number; right: number; leftSegments: Segment[]; rightSegments: Segment[] }
  | { kind: 'removed'; left: number; text: string }
  | { kind: 'added'; right: number; text: string };

export function splitLines(text: string): string[] {
  const lines = text.split(/\r\n|\n|\r/);
  if (lines.length > 1 && lines[lines.length - 1] === '') lines.pop();
  return lines;
}

/** Marks the changed middle of two strings, keeping the common prefix and suffix plain. */
export function inlineSegments(a: string, b: string): { left: Segment[]; right: Segment[] } {
  let prefix = 0;
  while (prefix < a.length && prefix < b.length && a[prefix] === b[prefix]) prefix++;
  let suffix = 0;
  while (
    suffix < a.length - prefix &&
    suffix < b.length - prefix &&
    a[a.length - 1 - suffix] === b[b.length - 1 - suffix]
  ) {
    suffix++;
  }
  const build = (s: string): Segment[] =>
    [
      { text: s.slice(0, prefix), changed: false },
      { text: s.slice(prefix, s.length - suffix), changed: true },
      { text: s.slice(s.length - suffix), changed: false },
    ].filter((seg) => seg.text.length > 0);
  return { left: build(a), right: build(b) };
}

/**
 * Line diff via longest common subsequence. Adjacent removed/added runs are
 * paired into `changed` rows so mutations line up side by side.
 * Line numbers are 1-based.
 */
export function diffLines(leftText: string, rightText: string): DiffRow[] {
  const a = splitLines(leftText);
  const b = splitLines(rightText);
  const n = a.length;
  const m = b.length;

  const lcs: number[][] = Array.from({ length: n + 1 }, () => new Array<number>(m + 1).fill(0));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      lcs[i][j] = a[i] === b[j] ? lcs[i + 1][j + 1] + 1 : Math.max(lcs[i + 1][j], lcs[i][j + 1]);
    }
  }

  const rows: DiffRow[] = [];
  let i = 0;
  let j = 0;
  let removed: number[] = [];
  let added: number[] = [];

  const flush = () => {
    const pairs = Math.min(removed.length, added.length);
    for (let k = 0; k < pairs; k++) {
      const seg = inlineSegments(a[removed[k]], b[added[k]]);
      rows.push({ kind: 'changed', left: removed[k] + 1, right: added[k] + 1, leftSegments: seg.left, rightSegments: seg.right });
    }
    for (const r of removed.slice(pairs)) rows.push({ kind: 'removed', left: r + 1, text: a[r] });
    for (const r of added.slice(pairs)) rows.push({ kind: 'added', right: r + 1, text: b[r] });
    removed = [];
    added = [];
  };

  while (i < n || j < m) {
    if (i < n && j < m && a[i] === b[j]) {
      flush();
      rows.push({ kind: 'same', left: i + 1, right: j + 1, text: a[i] });
      i++;
      j++;
    } else if (j < m && (i >= n || lcs[i][j + 1] >= lcs[i + 1][j])) {
      added.push(j++);
    } else {
      removed.push(i++);
    }
  }
  flush();
  return rows;
}

/** Indexes of rows that differ, for "Diff N of M" navigation. */
export function diffRowIndexes(rows: DiffRow[]): number[] {
  return rows.flatMap((row, idx) => (row.kind === 'same' ? [] : [idx]));
}
