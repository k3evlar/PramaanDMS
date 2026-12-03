import React from 'react';
import { CalendarX } from 'lucide-react';
import { getBackdating } from '../../api/live';
import { errorMessage, useApi } from '../../api/useApi';

/**
 * Date checks of one version (Phase 25): flags for dates that do not fit the law, the case timeline or the seal time.
 * Advice for the officer. A flag never changes a verdict.
 */
export const BackdatingPanel: React.FC<{ documentId: string; versionNo: number }> = ({ documentId, versionNo }) => {
  const res = useApi(() => getBackdating(documentId, versionNo), [documentId, versionNo]);
  const b = res.data;
  return (
    <section aria-labelledby="backdating-title" className="bg-surface border border-border rounded-lg p-4 mb-6">
      <h2 id="backdating-title" className="text-headline-md text-navy mb-1 flex items-center gap-2">
        <CalendarX className="w-5 h-5" aria-hidden="true" /> Date checks
      </h2>
      <p className="text-body-sm text-text-secondary mb-3">
        These checks compare the dates the reader found in the document with the law start dates, the other documents of the case and the seal time. They are advice for the officer. They do not change a verdict.
      </p>
      {res.error ? (
        <p className="text-body-md text-text-secondary">The date checks could not be loaded: {errorMessage(res.error)}</p>
      ) : !b ? (
        <p className="text-body-md text-text-secondary">Loading.</p>
      ) : b.status === 'no_field_map' ? (
        <p className="text-body-md text-text">{b.message}</p>
      ) : (
        <div>
          {b.flags.length === 0 ? (
            <p className="text-body-md text-text" role="status">No date problems found.</p>
          ) : (
            <ul className="space-y-2" aria-label="Date flags">
              {b.flags.map((f) => (
                <li key={f.rule} className="border border-border rounded-md p-2">
                  <span className="font-mono text-code-md mr-2">{f.rule}</span>
                  <span className="text-body-sm uppercase mr-2">{f.severity === 'high' ? 'High' : 'Low'}</span>
                  <span className="text-body-md text-text">{f.message}</span>
                  <span className="block text-body-sm text-text-secondary">Fields: {f.fields.join(', ')}</span>
                </li>
              ))}
            </ul>
          )}
          {b.not_checked.length > 0 && (
            <div className="mt-3">
              <h3 className="text-body-md text-navy">Could not check</h3>
              <ul className="text-body-sm text-text-secondary list-disc pl-5">
                {b.not_checked.map((s) => (
                  <li key={s.rule}><span className="font-mono">{s.rule}</span>: {s.reason}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
};
