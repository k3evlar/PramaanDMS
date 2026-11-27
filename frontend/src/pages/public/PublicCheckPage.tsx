import React, { useEffect, useRef, useState } from 'react';
import { Camera, CheckCircle2, FileUp, HelpCircle, ShieldAlert, TriangleAlert } from 'lucide-react';
import { getAnswer, PublicError, sendPhotos, type PublicAnswer, type PublicOutcome } from '../../api/public';

const POLL_MS = 2000;
const GIVE_UP_MS = 3 * 60 * 1000;
const MAX_FILES = 10;

type Phase =
  | { kind: 'idle' }
  | { kind: 'sending' }
  | { kind: 'working'; token: string; since: number }
  | { kind: 'done'; answer: PublicAnswer }
  | { kind: 'error'; message: string };

const ICON = 'w-10 h-10';
const LOOK: Record<PublicOutcome, { icon: React.ReactNode; box: string }> = {
  match: { icon: <CheckCircle2 className={ICON} aria-hidden="true" />, box: 'border-identical text-identical-text' },
  critical_change: { icon: <ShieldAlert className={ICON} aria-hidden="true" />, box: 'border-altered text-altered-text' },
  minor_change: { icon: <TriangleAlert className={ICON} aria-hidden="true" />, box: 'border-inconclusive text-inconclusive-text' },
  unreadable: { icon: <HelpCircle className={ICON} aria-hidden="true" />, box: 'border-border text-text' },
  qr_invalid: { icon: <ShieldAlert className={ICON} aria-hidden="true" />, box: 'border-altered text-altered-text' },
  no_qr: { icon: <HelpCircle className={ICON} aria-hidden="true" />, box: 'border-border text-text' },
  unavailable: { icon: <HelpCircle className={ICON} aria-hidden="true" />, box: 'border-border text-text' },
};

/**
 * Check a QR-sealed copy with a phone, without signing in. Add a photo of every page (each with its QR in view),
 * then check. The page shows the one fixed message the server sends and the copy ID printed on the paper, and
 * nothing else. It does not show or keep the photos.
 */
export const PublicCheckPage: React.FC = () => {
  const [phase, setPhase] = useState<Phase>({ kind: 'idle' });
  const [files, setFiles] = useState<File[]>([]);
  const camera = useRef<HTMLInputElement>(null);
  const picker = useRef<HTMLInputElement>(null);

  const add = (list: FileList | null) => {
    if (!list) return;
    setFiles((old) => [...old, ...Array.from(list)].slice(0, MAX_FILES));
    if (phase.kind === 'error') setPhase({ kind: 'idle' });
  };

  const send = async () => {
    if (files.length === 0) return;
    setPhase({ kind: 'sending' });
    try {
      const { token } = await sendPhotos(files);
      setFiles([]);
      setPhase({ kind: 'working', token, since: Date.now() });
    } catch (err) {
      setPhase({ kind: 'error', message: err instanceof PublicError ? err.message : 'Something went wrong. Try again.' });
    }
  };

  useEffect(() => {
    if (phase.kind !== 'working') return;
    const { token, since } = phase;
    let stopped = false;
    const t = setTimeout(async () => {
      try {
        const answer = await getAnswer(token);
        if (stopped) return;
        if (answer.status === 'done') setPhase({ kind: 'done', answer });
        else if (Date.now() - since > GIVE_UP_MS) setPhase({ kind: 'error', message: 'The check is taking too long. Please try again.' });
        else setPhase({ kind: 'working', token, since });
      } catch (err) {
        if (!stopped) setPhase({ kind: 'error', message: err instanceof PublicError ? err.message : 'Something went wrong. Try again.' });
      }
    }, POLL_MS);
    return () => {
      stopped = true;
      clearTimeout(t);
    };
  }, [phase]);

  const busy = phase.kind === 'sending' || phase.kind === 'working';
  const choosing = phase.kind === 'idle' || phase.kind === 'error';

  return (
    <main className="min-h-screen bg-canvas text-text px-4 py-8">
      <div className="mx-auto w-full max-w-md">
        <h1 className="text-headline-lg text-navy mb-2">Check a paper copy</h1>
        <p className="text-body-lg text-text-secondary mb-6">
          Take a clear photo of each page. Keep the whole page in view, with the square QR code at the bottom. We tell you
          if the copy still matches the sealed record.
        </p>

        <input
          ref={camera}
          type="file"
          accept="image/*,application/pdf"
          capture="environment"
          className="sr-only"
          tabIndex={-1}
          aria-label="Take a photo of the page"
          onChange={(e) => {
            add(e.target.files);
            e.target.value = '';
          }}
        />
        <input
          ref={picker}
          type="file"
          accept="image/*,application/pdf"
          multiple
          className="sr-only"
          tabIndex={-1}
          aria-label="Choose photos or a PDF"
          onChange={(e) => {
            add(e.target.files);
            e.target.value = '';
          }}
        />

        {choosing && (
          <div className="space-y-3">
            {phase.kind === 'error' && (
              <p role="alert" className="text-body-lg text-altered-text border border-altered rounded-lg bg-surface p-4">
                {phase.message}
              </p>
            )}
            <button
              type="button"
              onClick={() => camera.current?.click()}
              className="flex w-full items-center justify-center gap-3 min-h-16 rounded-lg bg-navy text-surface text-body-lg font-medium"
            >
              <Camera className="w-6 h-6" aria-hidden="true" /> {files.length === 0 ? 'Take a photo' : 'Add another photo'}
            </button>
            <button
              type="button"
              onClick={() => picker.current?.click()}
              className="flex w-full items-center justify-center gap-3 min-h-16 rounded-lg border border-border bg-surface text-text text-body-lg font-medium"
            >
              <FileUp className="w-6 h-6" aria-hidden="true" /> Choose photos or a PDF
            </button>
            {files.length > 0 && (
              <>
                <p className="text-body-lg" aria-live="polite">
                  {files.length} {files.length === 1 ? 'file' : 'files'} ready.
                </p>
                <button
                  type="button"
                  onClick={() => void send()}
                  className="flex w-full items-center justify-center min-h-16 rounded-lg bg-teal text-surface text-body-lg font-medium"
                >
                  Check this copy
                </button>
                <button
                  type="button"
                  onClick={() => setFiles([])}
                  className="flex w-full items-center justify-center min-h-12 rounded-lg text-text-secondary text-body-md underline"
                >
                  Start again
                </button>
              </>
            )}
          </div>
        )}

        {busy && (
          <div role="status" aria-live="polite" className="border border-border rounded-lg bg-surface p-6 text-center">
            <p className="text-headline-md text-navy">{phase.kind === 'sending' ? 'Sending the photos.' : 'Checking the copy.'}</p>
            <p className="text-body-md text-text-secondary mt-1">This takes up to a minute. Please keep this page open.</p>
          </div>
        )}

        {phase.kind === 'done' && phase.answer.outcome && (
          <div role="status" aria-live="polite" className="space-y-4">
            <div className={`border-2 rounded-lg bg-surface p-6 text-center ${LOOK[phase.answer.outcome].box}`}>
              <div className="flex justify-center mb-3">{LOOK[phase.answer.outcome].icon}</div>
              <p className="text-headline-md font-medium">{phase.answer.message}</p>
              {phase.answer.copy_id && (
                <p className="text-body-md mt-3">
                  Copy ID <span className="font-mono">{phase.answer.copy_id}</span>
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => setPhase({ kind: 'idle' })}
              className="flex w-full items-center justify-center min-h-14 rounded-lg border border-border bg-surface text-text text-body-lg font-medium"
            >
              Check another copy
            </button>
          </div>
        )}

        <p className="text-body-sm text-text-secondary mt-8">
          The photos are used for this check only and are deleted when it ends. This page does not show what is in the
          document. Officers of the case see the details.
        </p>
      </div>
    </main>
  );
};
