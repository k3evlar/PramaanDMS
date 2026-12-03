import React from 'react';
import { Link } from 'react-router-dom';
import { CalendarClock, Info } from 'lucide-react';
import { listRecentDocuments } from '../../api/staff';
import { useApi } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { Async, Panel } from './LivePanel';

/** Investigation tools, from the server's own records. Each document's tamper window is on its own page. */
export const LiveToolsPage: React.FC = () => {
  const docs = useApi(() => listRecentDocuments(50), []);
  return (
    <>
      <PageHeader
        title="Investigation tools"
        description="Tools that read what the server recorded. Nothing on this screen is sample data."
      />
      <Panel
        id="windows"
        title="Tamper window"
        hint="For a document or one QR-sealed copy, the window is the time between the last check that passed and the first check that found a change. Open a document to read its window, with the custody events inside it and proof that each event is in the log."
      >
        <Async state={docs} label="your documents" empty="There are no documents in your cases yet.">
          {(rows) => (
            <ul className="divide-y divide-border">
              {rows.map((d) => (
                <li key={`${d.document_id}-${d.version_no}`}>
                  <Link to={`/documents/${d.document_id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 min-h-11 hover:bg-canvas">
                    <CalendarClock className="w-4 h-4 text-text-secondary shrink-0" aria-hidden="true" />
                    <span className="text-body-md text-navy underline">{d.title}</span>
                    <span className="text-body-sm text-text-secondary">
                      {d.case_number} · v{d.version_no} · uploaded <time dateTime={d.uploaded_at}>{formatDateTimeIST(d.uploaded_at)}</time>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Async>
      </Panel>
      <p role="note" className="flex gap-2 items-start bg-canvas border border-border rounded-lg p-3 mb-6 text-body-md">
        <Info className="w-4 h-4 mt-0.5 shrink-0" aria-hidden="true" />
        <span>
          Date checks (dates that do not fit the law, the case timeline or the seal time) are on each document's page, in the Date checks panel. They are advice for the officer and never change a verdict.
        </span>
      </p>
    </>
  );
};
