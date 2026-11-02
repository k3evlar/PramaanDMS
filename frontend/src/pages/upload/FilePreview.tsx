import React, { useEffect, useState } from 'react';
import { splitLines } from '../../lib/diff';
import type { SelectedFile } from './wizardSchema';

/** Page preview: text in a mono pane, PDFs in <object>, images in <img>. */
export const FilePreview: React.FC<{ selected: SelectedFile }> = ({ selected }) => {
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!selected.file || selected.textContent !== null) return;
    const objectUrl = URL.createObjectURL(selected.file);
    setUrl(objectUrl);
    return () => {
      URL.revokeObjectURL(objectUrl);
      setUrl(null);
    };
  }, [selected.file, selected.textContent]);

  if (selected.textContent !== null) {
    const lines = splitLines(selected.textContent);
    return (
      // Scrollable region: focusable so keyboard users can scroll it (WCAG 2.1.1).
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      <div className="border border-border rounded-lg bg-surface max-h-[28rem] overflow-auto" tabIndex={0} role="region" aria-label={`Text of ${selected.name}`}>
        <ol className="text-code-md py-2">
          {lines.map((line, i) => (
            <li key={i} className="flex gap-3 px-3 leading-5">
              <span className="w-6 shrink-0 text-right text-text-secondary select-none" aria-hidden="true">
                {i + 1}
              </span>
              <span className="whitespace-pre-wrap break-words min-w-0">{line || ' '}</span>
            </li>
          ))}
        </ol>
      </div>
    );
  }

  if (!selected.file || !url) {
    return (
      <p className="border border-dashed border-border rounded-lg p-6 text-center text-body-md text-text-secondary">
        Preview unavailable. Re-select the file in step 1 to see it.
      </p>
    );
  }

  const isPdf = selected.type === 'application/pdf' || /\.pdf$/i.test(selected.name);
  if (isPdf) {
    return (
      <object data={url} type="application/pdf" className="w-full h-[28rem] border border-border rounded-lg bg-canvas" aria-label={`Preview of ${selected.name}`}>
        <p className="p-6 text-body-md text-text-secondary">
          This browser cannot show PDFs inline.{' '}
          <a href={url} target="_blank" rel="noreferrer" className="text-navy underline">
            Open {selected.name} in a new tab
          </a>
          .
        </p>
      </object>
    );
  }

  return (
    <div className="border border-border rounded-lg bg-canvas p-2 flex justify-center max-h-[28rem] overflow-auto">
      <img src={url} alt={`Scanned page of ${selected.name}`} className="max-w-full h-auto object-contain" />
    </div>
  );
};
