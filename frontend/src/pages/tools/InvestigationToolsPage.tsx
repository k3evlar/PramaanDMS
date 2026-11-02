import React, { useId, useRef, useState } from 'react';
import { CheckCircle2, OctagonAlert, CircleHelp } from 'lucide-react';
import { hashFile } from '../../lib/hash';
import { firstDiffOffset } from '../../lib/verify';
import { diffLines, splitLines, type DiffRow } from '../../lib/diff';
import { formatBytes, formatOffsetHex } from '../../lib/format';
import { errorMessage } from '../../api/useApi';
import { PageHeader } from '../../components/domain/PageHeader';
import { HashDisplay } from '../../components/domain/HashDisplay';
import { FileDropzone } from '../../components/ui/FileDropzone';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';

/** Line diffs use an O(n·m) table; skip them for very long files. */
const MAX_DIFF_LINES = 3000;

interface HashedPick {
  file: File;
  sha256: string;
}

/** Hashes a chosen file with progress; ignores results from a file that was replaced mid-hash. */
function useHashedFile() {
  const [picked, setPicked] = useState<HashedPick | null>(null);
  const [pending, setPending] = useState<File | null>(null);
  const [progress, setProgress] = useState<number | undefined>(undefined);
  const [error, setError] = useState<string | null>(null);
  const token = useRef(0);

  const choose = async (file: File) => {
    const mine = ++token.current;
    setPending(file);
    setPicked(null);
    setError(null);
    setProgress(0);
    try {
      const { sha256 } = await hashFile(file, (f) => mine === token.current && setProgress(f));
      if (mine !== token.current) return;
      setPicked({ file, sha256 });
      setProgress(1);
    } catch (err) {
      if (mine !== token.current) return;
      setError(errorMessage(err));
      setProgress(undefined);
    }
  };
  const clear = () => {
    token.current++;
    setPicked(null);
    setPending(null);
    setProgress(undefined);
    setError(null);
  };
  return { picked, pending, progress, error, choose, clear };
}

const fileMeta = (f: File | null) => (f ? { name: f.name, size: f.size, type: f.type || 'unknown type' } : null);

export const InvestigationToolsPage: React.FC = () => (
  <div>
    <PageHeader
      title="Investigation tools"
      breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Investigation tools' }]}
      description="Standalone forensic utilities. Files are processed in this browser and are not stored or added to the ledger."
    />
    <div className="grid grid-cols-1 2xl:grid-cols-2 gap-6 items-start">
      <HashCalculator />
      <CompareFiles />
    </div>
  </div>
);

const HashCalculator: React.FC = () => {
  const h = useHashedFile();
  const [expected, setExpected] = useState('');
  const expectedId = useId();
  const helpId = useId();
  const normalized = expected.trim().toLowerCase().replace(/^0x/, '');
  const valid = /^[0-9a-f]{64}$/.test(normalized);
  const match = h.picked && valid ? normalized === h.picked.sha256 : null;

  return (
    <section aria-labelledby="hash-calc-title" className="bg-surface border border-border rounded-lg p-4 sm:p-5 space-y-4">
      <div>
        <h2 id="hash-calc-title" className="text-headline-md text-navy">
          Hash calculator
        </h2>
        <p className="text-body-md text-text-secondary">Compute the SHA-256 of any file. Files over 20 MB are hashed in a background worker.</p>
      </div>
      <FileDropzone
        label="Choose a file to hash"
        accept=""
        hint="Any file type"
        onFileSelect={h.choose}
        progress={h.progress}
        currentFile={fileMeta(h.pending)}
        error={h.error}
      />

      {h.picked && (
        <dl className="space-y-3 text-body-md">
          <div>
            <dt className="text-label-caps text-text-secondary mb-1">SHA-256</dt>
            <dd>
              <HashDisplay hash={h.picked.sha256} label="Computed SHA-256" className="w-full" />
            </dd>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <dt className="text-label-caps text-text-secondary">Size</dt>
              <dd className="font-mono">
                {formatBytes(h.picked.file.size)} <span className="text-text-secondary">({h.picked.file.size.toLocaleString('en-IN')} bytes)</span>
              </dd>
            </div>
            <div>
              <dt className="text-label-caps text-text-secondary">Type</dt>
              <dd>{h.picked.file.type || 'Unknown'}</dd>
            </div>
          </div>
        </dl>
      )}

      <div>
        <label htmlFor={expectedId} className="text-label-caps text-text-secondary">
          Compare with an expected hash (optional)
        </label>
        <Input
          id={expectedId}
          value={expected}
          onChange={(e) => setExpected(e.target.value)}
          aria-describedby={helpId}
          hasError={expected.trim() !== '' && !valid}
          placeholder="64 hexadecimal characters"
          className="font-mono"
          spellCheck={false}
          autoComplete="off"
        />
        <p id={helpId} className="text-body-sm text-text-secondary mt-1" aria-live="polite">
          {expected.trim() === ''
            ? 'Paste a SHA-256 from a seal receipt or the audit log.'
            : !valid
              ? `Not a SHA-256 digest (${normalized.length} of 64 hex characters).`
              : !h.picked
                ? 'Choose a file to compare.'
                : ''}
        </p>
        {match !== null && (
          <p
            role="status"
            className={`mt-2 flex items-center gap-2 rounded-md border px-3 py-2 text-body-md font-semibold ${
              match ? 'bg-identical-bg border-identical/40 text-identical-text' : 'bg-altered-bg border-altered/40 text-altered-text'
            }`}
          >
            {match ? <CheckCircle2 className="w-4 h-4 text-identical" aria-hidden="true" /> : <OctagonAlert className="w-4 h-4 text-altered" aria-hidden="true" />}
            {match ? 'Match: the file’s SHA-256 equals the expected hash.' : 'Mismatch: the file’s SHA-256 differs from the expected hash.'}
          </p>
        )}
      </div>
      {(h.picked || h.error) && (
        <Button variant="ghost" size="sm" onClick={h.clear}>
          Clear
        </Button>
      )}
    </section>
  );
};

interface CompareResult {
  /** Which pair of files this result belongs to. */
  key: string;
  identical: boolean;
  offset: number | null;
  sizeA: number;
  sizeB: number;
  text: null | { tooLong: boolean; added: number; removed: number; changed: number; first: DiffRow | null };
}

function decodeUtf8(bytes: Uint8Array): string | null {
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  } catch {
    return null;
  }
}

const CompareFiles: React.FC = () => {
  const a = useHashedFile();
  const b = useHashedFile();
  const [result, setResult] = useState<CompareResult | null>(null);
  const [comparing, setComparing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const key = a.picked && b.picked ? `${a.picked.sha256}:${b.picked.sha256}:${a.picked.file.name}:${b.picked.file.name}` : '';
  // A result is shown only while the same two files are selected.
  const current = result && result.key === key ? result : null;

  const compare = async () => {
    if (!a.picked || !b.picked) return;
    setComparing(true);
    setError(null);
    try {
      const [ba, bb] = await Promise.all([a.picked.file.arrayBuffer(), b.picked.file.arrayBuffer()]);
      const ua = new Uint8Array(ba);
      const ub = new Uint8Array(bb);
      const offset = firstDiffOffset(ua, ub);
      let text: CompareResult['text'] = null;
      const ta = decodeUtf8(ua);
      const tb = decodeUtf8(ub);
      if (ta !== null && tb !== null) {
        const tooLong = splitLines(ta).length > MAX_DIFF_LINES || splitLines(tb).length > MAX_DIFF_LINES;
        if (tooLong) text = { tooLong, added: 0, removed: 0, changed: 0, first: null };
        else {
          const rows = diffLines(ta, tb);
          text = {
            tooLong,
            added: rows.filter((r) => r.kind === 'added').length,
            removed: rows.filter((r) => r.kind === 'removed').length,
            changed: rows.filter((r) => r.kind === 'changed').length,
            first: rows.find((r) => r.kind !== 'same') ?? null,
          };
        }
      }
      setResult({ key, identical: a.picked.sha256 === b.picked.sha256, offset, sizeA: ua.length, sizeB: ub.length, text });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setComparing(false);
    }
  };

  return (
    <section aria-labelledby="compare-title" className="bg-surface border border-border rounded-lg p-4 sm:p-5 space-y-4">
      <div>
        <h2 id="compare-title" className="text-headline-md text-navy">
          Compare two files
        </h2>
        <p className="text-body-md text-text-secondary">Byte-level comparison: both hashes, the first differing byte, and a line summary for text files.</p>
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {[
          { h: a, label: 'Choose file A' },
          { h: b, label: 'Choose file B' },
        ].map(({ h, label }) => (
          <div key={label} className="min-w-0 space-y-2">
            <FileDropzone label={label} accept="" hint="Any file type" onFileSelect={h.choose} progress={h.progress} currentFile={fileMeta(h.pending)} error={h.error} />
            {h.picked && <HashDisplay hash={h.picked.sha256} compact keep={10} label={`${label.replace('Choose ', '')} SHA-256`} className="w-full" />}
          </div>
        ))}
      </div>

      <Button onClick={compare} disabled={!a.picked || !b.picked} isLoading={comparing}>
        Compare files
      </Button>
      {error && (
        <p role="alert" className="text-body-md text-altered-text">
          {error}
        </p>
      )}

      <div aria-live="polite">{current && <CompareSummary result={current} />}</div>
    </section>
  );
};

const CompareSummary: React.FC<{ result: CompareResult }> = ({ result }) => {
  const { identical, offset, sizeA, sizeB, text } = result;
  const first = text?.first;
  return (
    <div className="space-y-3">
      <p
        className={`flex items-center gap-2 rounded-md border px-3 py-2 text-body-md font-semibold ${
          identical ? 'bg-identical-bg border-identical/40 text-identical-text' : 'bg-altered-bg border-altered/40 text-altered-text'
        }`}
      >
        {identical ? <CheckCircle2 className="w-4 h-4 text-identical" aria-hidden="true" /> : <OctagonAlert className="w-4 h-4 text-altered" aria-hidden="true" />}
        {identical ? 'Identical: the SHA-256 digests and every byte match.' : 'Different: the SHA-256 digests do not match.'}
      </p>
      <dl className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-body-md">
        <div className="bg-canvas border border-border rounded-md p-3">
          <dt className="text-label-caps text-text-secondary">File A size</dt>
          <dd className="font-mono">{sizeA.toLocaleString('en-IN')} bytes</dd>
        </div>
        <div className="bg-canvas border border-border rounded-md p-3">
          <dt className="text-label-caps text-text-secondary">File B size</dt>
          <dd className="font-mono">
            {sizeB.toLocaleString('en-IN')} bytes
            {sizeA !== sizeB && <span className="text-text-secondary"> ({sizeB > sizeA ? '+' : ''}{(sizeB - sizeA).toLocaleString('en-IN')})</span>}
          </dd>
        </div>
        <div className="bg-canvas border border-border rounded-md p-3">
          <dt className="text-label-caps text-text-secondary">First differing byte</dt>
          <dd className="font-mono">
            {offset === null ? (
              'None'
            ) : (
              <>
                {formatOffsetHex(offset)} <span className="text-text-secondary">(byte {offset.toLocaleString('en-IN')})</span>
                {offset === Math.min(sizeA, sizeB) && <span className="block text-body-sm font-sans text-text-secondary">One file is a prefix of the other.</span>}
              </>
            )}
          </dd>
        </div>
      </dl>

      {text === null ? (
        !identical && (
          <p className="flex items-start gap-2 text-body-md text-text-secondary">
            <CircleHelp className="w-4 h-4 mt-0.5 text-inconclusive shrink-0" aria-hidden="true" />
            At least one file is not UTF-8 text, so no line comparison is shown.
          </p>
        )
      ) : text.tooLong ? (
        <p className="text-body-md text-text-secondary">Line comparison skipped: one of the files has more than {MAX_DIFF_LINES.toLocaleString('en-IN')} lines.</p>
      ) : (
        !identical && (
          <div className="space-y-2">
            <h3 className="text-headline-sm text-navy">Line comparison</h3>
            <ul className="flex flex-wrap gap-x-5 gap-y-1 text-body-md">
              <li>
                Changed lines: <span className="font-mono font-semibold">{text.changed}</span>
              </li>
              <li>
                Lines only in A: <span className="font-mono font-semibold">{text.removed}</span>
              </li>
              <li>
                Lines only in B: <span className="font-mono font-semibold">{text.added}</span>
              </li>
            </ul>
            {first ? (
              <div className="border border-border rounded-md overflow-hidden text-code-md font-mono">
                <p className="px-3 py-1.5 bg-canvas border-b border-border font-sans text-body-sm text-text-secondary">First difference</p>
                {first.kind === 'changed' && (
                  <>
                    <DiffLine prefix={`A ${first.left}`} tone="removed" segments={first.leftSegments} />
                    <DiffLine prefix={`B ${first.right}`} tone="added" segments={first.rightSegments} />
                  </>
                )}
                {first.kind === 'removed' && <DiffLine prefix={`A ${first.left}`} tone="removed" segments={[{ text: first.text, changed: true }]} />}
                {first.kind === 'added' && <DiffLine prefix={`B ${first.right}`} tone="added" segments={[{ text: first.text, changed: true }]} />}
              </div>
            ) : (
              <p className="text-body-md text-text-secondary">The lines are the same; the files differ only in line endings or a trailing newline.</p>
            )}
          </div>
        )
      )}
    </div>
  );
};

const DiffLine: React.FC<{ prefix: string; tone: 'added' | 'removed'; segments: Array<{ text: string; changed: boolean }> }> = ({ prefix, tone, segments }) => (
  <p className="flex gap-3 px-3 py-1.5 break-all">
    <span className="shrink-0 text-text-secondary w-14">{prefix}</span>
    <span className="sr-only">{tone === 'added' ? 'File B line:' : 'File A line:'}</span>
    <span>
      {segments.map((s, i) =>
        s.changed ? (
          tone === 'added' ? (
            <ins key={i} className="bg-identical-bg text-identical-text underline decoration-identical">
              {s.text}
            </ins>
          ) : (
            <del key={i} className="bg-altered-bg text-altered-text line-through decoration-altered">
              {s.text}
            </del>
          )
        ) : (
          <span key={i}>{s.text}</span>
        )
      )}
    </span>
  </p>
);
