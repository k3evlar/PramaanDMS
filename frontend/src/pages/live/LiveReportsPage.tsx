import React from 'react';
import { Link } from 'react-router-dom';
import { listReports } from '../../api/staff';
import { useApi } from '../../api/useApi';
import { PageHeader } from '../../components/domain/PageHeader';
import { Async, Panel } from './LivePanel';
import { ReportRow } from './ReportParts';

/**
 * Reports of the cases the signed-in user is a member of. A forensic report is made from a checked copy and a
 * Section 63 draft from a stored version, both on the document page; this screen lists them, downloads them and
 * checks their signatures.
 */
export const LiveReportsPage: React.FC = () => {
  const reports = useApi(() => listReports(), []);
  return (
    <>
      <PageHeader
        title="Reports"
        description="Signed forensic reports and Section 63 drafts of your cases. They support officer review. They are not a legal finding."
      />
      <Panel
        id="report-list"
        title="Your reports"
        hint={
          <>
            To make one, open a document and use &quot;Forensic report&quot; next to a checked copy, or &quot;Section 63 draft&quot; for a version.{' '}
            <Link to="/cases" className="underline text-navy">Go to cases</Link>.
          </>
        }
      >
        <Async state={reports} label="the reports" empty="No report has been made in your cases yet.">
          {(rows) => (
            <ul className="divide-y divide-border">
              {rows.map((r) => <ReportRow key={r.report_id} report={r} showDocument />)}
            </ul>
          )}
        </Async>
      </Panel>
    </>
  );
};
