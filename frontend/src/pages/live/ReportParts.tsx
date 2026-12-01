import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Download, FileText, ShieldCheck } from 'lucide-react';
import {
  downloadReport,
  KIND_LABELS,
  makeForensicReport,
  makeSection63Draft,
  verifyReport,
  type ReportCheck,
  type ReportItem,
} from '../../api/staff';
import { errorMessage } from '../../api/useApi';
import { formatDateTimeIST } from '../../lib/format';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { toast } from '../../components/ui/Toast';

/** One report: what it is, who made it, and the two things a person does with it. */
export const ReportRow: React.FC<{ report: ReportItem; showDocument?: boolean }> = ({ report, showDocument = false }) => {
  const [busy, setBusy] = useState<'download' | 'check' | null>(null);
  const [check, setCheck] = useState<ReportCheck | null>(null);

  const download = async () => {
    setBusy('download');
    try {
      await downloadReport(report.report_id);
    } catch (err) {
      toast.error(errorMessage(err), 'Could not download the report');
    } finally {
      setBusy(null);
    }
  };
  const verify = async () => {
    setBusy('check');
    try {
      setCheck(await verifyReport(report.report_id));
    } catch (err) {
      toast.error(errorMessage(err), 'Could not check the report');
    } finally {
      setBusy(null);
    }
  };

  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <Badge variant={report.kind === 'forensic' ? 'primary' : 'inconclusive'}>{KIND_LABELS[report.kind]}</Badge>
        <span className="font-mono text-code-md">{report.report_id}</span>
        {showDocument && (
          <span className="text-body-md text-text">
            {report.document_title ?? 'Document'}
            {report.case_number ? <span className="text-text-secondary"> · {report.case_number}</span> : null}
          </span>
        )}
        <span className="text-body-sm text-text-secondary">
          version {report.version_no}, made by {report.generated_by} on{' '}
          <time dateTime={report.generated_at}>{formatDateTimeIST(report.generated_at)}</time>
        </span>
      </div>
      <div className="flex flex-wrap gap-2 mt-2">
        <Button size="sm" variant="secondary" onClick={download} isLoading={busy === 'download'} leftIcon={<Download className="w-4 h-4" aria-hidden="true" />}>
          Download PDF
        </Button>
        <Button size="sm" variant="ghost" onClick={verify} isLoading={busy === 'check'} leftIcon={<ShieldCheck className="w-4 h-4" aria-hidden="true" />}>
          Check signature
        </Button>
        {showDocument && (
          <Link to={`/documents/${report.document_id}`} className="inline-flex items-center h-9 px-3 text-body-sm text-navy underline">Open the document</Link>
        )}
      </div>
      {check && (
        <p role="status" className={`mt-2 text-body-sm ${check.ok ? 'text-identical-text' : 'text-altered-text'}`}>
          {check.ok
            ? `Signature good. The stored PDF matches the signed manifest (key ${check.key.name}, version ${check.key.version}).`
            : `The check failed: ${check.reasons.join('; ') || 'the PDF or the signature does not match'}.`}
        </p>
      )}
    </li>
  );
};

/** "Forensic report" for one finished check: makes it once, then shows it. */
export const ForensicReportButton: React.FC<{ verificationId: string; existing?: ReportItem; onMade: () => void }> = ({ verificationId, existing, onMade }) => {
  const [busy, setBusy] = useState(false);
  if (existing) {
    return <span className="text-body-sm text-text-secondary">Report {existing.report_id}</span>;
  }
  const make = async () => {
    setBusy(true);
    try {
      const r = await makeForensicReport(verificationId);
      toast.success(`Report ${r.report_id} made and signed.`, 'Forensic report');
      onMade();
    } catch (err) {
      toast.error(errorMessage(err), 'No report made');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Button size="sm" variant="secondary" onClick={make} isLoading={busy} leftIcon={<FileText className="w-4 h-4" aria-hidden="true" />}>
      Forensic report
    </Button>
  );
};

/** "Section 63 draft" for one version: IO and Supervisor only (the caller decides whether to show it). */
export const Section63Button: React.FC<{ documentId: string; versionNo: number; existing?: ReportItem; onMade: () => void }> = ({ documentId, versionNo, existing, onMade }) => {
  const [busy, setBusy] = useState(false);
  if (existing) return <span className="text-body-sm text-text-secondary">Draft {existing.report_id} made for version {versionNo}.</span>;
  const make = async () => {
    setBusy(true);
    try {
      const r = await makeSection63Draft(documentId, versionNo);
      toast.success(`Draft ${r.report_id} made. Every declaration and signature is left blank for the officer and the expert.`, 'Section 63 draft');
      onMade();
    } catch (err) {
      toast.error(errorMessage(err), 'No draft made');
    } finally {
      setBusy(false);
    }
  };
  return (
    <Button size="sm" variant="secondary" onClick={make} isLoading={busy} leftIcon={<FileText className="w-4 h-4" aria-hidden="true" />}>
      Section 63 draft
    </Button>
  );
};
