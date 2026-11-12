import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { FlaskConical, RotateCcw, ShieldAlert } from 'lucide-react';
import {
  getSettings,
  resetDemoData,
  tamperLedgerEntry,
  updateOcrThreshold,
} from '../../api/settings';
import { useSession } from '../../api/session';
import { LIVE } from '../../api/mode';
import { ChangePassword } from './ChangePassword';
import { errorMessage, useApi } from '../../api/useApi';
import { hasPermission } from '../../store/sessionStore';
import { PageHeader } from '../../components/domain/PageHeader';
import { Avatar } from '../../components/ui/Avatar';
import { Button } from '../../components/ui/Button';
import { ErrorState } from '../../components/ui/ErrorState';
import { Field } from '../../components/ui/Field';
import { Input } from '../../components/ui/Input';
import { Modal } from '../../components/ui/Modal';
import { Skeleton } from '../../components/ui/Skeleton';
import { toast } from '../../components/ui/Toast';

const thresholdSchema = z.object({
  threshold: z.coerce
    .number({ error: 'Enter a number.' })
    .int('Use a whole number.')
    .min(50, 'The threshold must be at least 50%.')
    .max(100, 'The threshold cannot exceed 100%.'),
});
type ThresholdForm = z.output<typeof thresholdSchema>;
type ThresholdInput = z.input<typeof thresholdSchema>;

export const SettingsPage: React.FC = () => {
  const { user } = useSession();
  const settings = useApi(() => getSettings(), []);
  const [confirm, setConfirm] = useState<'reset' | 'tamper' | null>(null);
  const [busy, setBusy] = useState(false);
  const [tampered, setTampered] = useState<{ seq: number; before: string; after: string } | null>(
    null
  );

  const doReset = async () => {
    setBusy(true);
    try {
      await resetDemoData();
      setTampered(null);
      toast.success('All demo records were rebuilt from the seed data.', 'Demo data reset');
      setConfirm(null);
    } catch (err) {
      toast.error(errorMessage(err), 'Reset failed');
    } finally {
      setBusy(false);
    }
  };

  const doTamper = async () => {
    setBusy(true);
    try {
      const result = await tamperLedgerEntry();
      setTampered(result);
      toast.warning(
        `Ledger entry #${result.seq} was edited without re-hashing.`,
        'Ledger tampered (demo)'
      );
      setConfirm(null);
    } catch (err) {
      toast.error(errorMessage(err), 'Tamper demo failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-4xl">
      <PageHeader
        title="Settings"
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Settings' }]}
      />

      <div className="space-y-6">
        <section
          aria-labelledby="profile-title"
          className="bg-surface border border-border rounded-lg p-4 sm:p-5"
        >
          <h2 id="profile-title" className="text-headline-md text-navy">
            Profile
          </h2>
          <div className="mt-3 flex items-start gap-4">
            <Avatar name={user.name} size="lg" />
            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-3 flex-1 text-body-md">
              {[
                ['Name', user.name, false],
                ['Role', user.roleTitle, false],
                ['Badge / ID', user.badgeId, true],
                ['User ID', user.id, true],
                ['Station', user.station, false],
                ['Department', user.department, false],
              ].map(([label, value, mono]) => (
                <div key={label as string}>
                  <dt className="text-label-caps text-text-secondary">{label}</dt>
                  <dd className={mono ? 'font-mono text-code-md' : ''}>{value}</dd>
                </div>
              ))}
            </dl>
          </div>
          <p className="mt-4 text-body-md text-text-secondary">
            {LIVE
              ? 'Your name, user ID and role come from your account. An administrator can change them.'
              : 'Profile details come from the demo identity and are read-only. Switch roles from the menu in the top bar.'}
          </p>
        </section>

        {LIVE && <ChangePassword />}

        <section
          aria-labelledby="ocr-title"
          className="bg-surface border border-border rounded-lg p-4 sm:p-5"
        >
          <h2 id="ocr-title" className="text-headline-md text-navy">
            OCR confidence threshold
          </h2>
          <p className="text-body-md text-text-secondary mt-1">
            When sealing scanned documents, any extracted field below this confidence is flagged and
            must be edited or confirmed before the document can be sealed.
          </p>
          {settings.error ? (
            <ErrorState
              className="mt-3"
              title="Could not load settings"
              message={errorMessage(settings.error)}
              onRetry={settings.reload}
            />
          ) : settings.data ? (
            <ThresholdForm
              key={settings.data.ocrConfidenceThreshold}
              initial={settings.data.ocrConfidenceThreshold}
            />
          ) : (
            <Skeleton className="mt-3" height={64} />
          )}
        </section>

        <section
          aria-labelledby="demo-title"
          className="bg-surface border-2 border-dashed border-inconclusive/60 rounded-lg p-4 sm:p-5"
        >
          <div className="flex items-center gap-2">
            <FlaskConical className="w-5 h-5 text-inconclusive" aria-hidden="true" />
            <h2 id="demo-title" className="text-headline-md text-navy">
              Demo tools
            </h2>
          </div>
          <p className="text-body-md text-text-secondary mt-1">
            These controls exist only for demonstrating the system. A production deployment would
            not offer them.
          </p>

          <div className="mt-4 grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="border border-border rounded-lg p-4 flex flex-col gap-3">
              <h3 className="text-headline-sm text-navy">Reset demo data</h3>
              <p className="text-body-md text-text-secondary flex-1">
                Discards every document, verification, access decision and ledger entry created
                since the data was seeded, then rebuilds the seed dataset.
              </p>
              <Button
                variant="secondary"
                onClick={() => setConfirm('reset')}
                leftIcon={<RotateCcw className="w-4 h-4" aria-hidden="true" />}
              >
                Reset demo data
              </Button>
            </div>
            <div className="border border-border rounded-lg p-4 flex flex-col gap-3">
              <h3 className="text-headline-sm text-navy">Demo: tamper with a ledger entry</h3>
              <p className="text-body-md text-text-secondary flex-1">
                Edits the details of one stored audit entry without recomputing its hash, simulating
                someone altering the log directly. The next chain integrity check will fail at that
                entry.
              </p>
              <Button
                variant="destructive"
                onClick={() => setConfirm('tamper')}
                leftIcon={<ShieldAlert className="w-4 h-4" aria-hidden="true" />}
              >
                Tamper with a ledger entry
              </Button>
            </div>
          </div>

          <div aria-live="polite">
            {tampered && (
              <div className="mt-4 rounded-lg border border-altered/40 bg-altered-bg p-4 text-body-md">
                <p className="font-semibold text-altered-text">
                  Ledger entry <span className="font-mono">#{tampered.seq}</span> was edited. Its
                  stored hash no longer matches its contents.
                </p>
                <dl className="mt-2 space-y-2">
                  <div>
                    <dt className="text-label-caps text-text-secondary">Details before</dt>
                    <dd className="font-mono text-code-md break-words">{tampered.before}</dd>
                  </div>
                  <div>
                    <dt className="text-label-caps text-text-secondary">Details after</dt>
                    <dd className="font-mono text-code-md break-words">{tampered.after}</dd>
                  </div>
                </dl>
                {hasPermission(user.role, 'audit') ? (
                  <Link
                    to="/audit"
                    className="mt-3 inline-block font-semibold text-navy underline underline-offset-2 hover:text-teal"
                  >
                    Open the audit log and run the chain integrity check
                  </Link>
                ) : (
                  <p className="mt-3 text-text-secondary">
                    Switch to the Auditor or Forensic Analyst role to run the chain integrity check.
                  </p>
                )}
              </div>
            )}
          </div>
        </section>
      </div>

      <Modal
        isOpen={confirm === 'reset'}
        onClose={() => setConfirm(null)}
        title="Reset demo data?"
        subtitle="All changes made in this browser will be lost."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirm(null)}>
              Cancel
            </Button>
            <Button onClick={doReset} isLoading={busy}>
              Reset data
            </Button>
          </>
        }
      >
        <p className="text-body-md">
          Sealed documents, verifications, access requests and the audit ledger return to the seeded
          state. Your current role stays the same.
        </p>
      </Modal>

      <Modal
        isOpen={confirm === 'tamper'}
        onClose={() => setConfirm(null)}
        title="Tamper with a ledger entry?"
        subtitle="Demo only. This deliberately corrupts the stored audit log."
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirm(null)}>
              Cancel
            </Button>
            <Button variant="destructive" onClick={doTamper} isLoading={busy}>
              Edit the entry
            </Button>
          </>
        }
      >
        <p className="text-body-md">
          One stored entry’s details will be rewritten, for example changing a recorded verdict,
          without recomputing its hash. Because each entry hash covers its own contents, the chain
          integrity check will report the first broken entry. Use “Reset demo data” to restore the
          ledger.
        </p>
      </Modal>
    </div>
  );
};

const ThresholdForm: React.FC<{ initial: number }> = ({ initial }) => {
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting, isDirty },
    reset,
  } = useForm<ThresholdInput, unknown, ThresholdForm>({
    resolver: zodResolver(thresholdSchema),
    defaultValues: { threshold: initial },
  });
  const value = watch('threshold');

  useEffect(() => reset({ threshold: initial }), [initial, reset]);

  const onSubmit = async (values: ThresholdForm) => {
    try {
      const next = await updateOcrThreshold(values.threshold);
      toast.success(
        `Fields below ${next.ocrConfidenceThreshold}% confidence will need review.`,
        'Threshold saved'
      );
      reset({ threshold: next.ocrConfidenceThreshold });
    } catch (err) {
      toast.error(errorMessage(err), 'Could not save');
    }
  };

  return (
    <form
      onSubmit={handleSubmit(onSubmit)}
      noValidate
      className="mt-4 flex flex-col sm:flex-row sm:items-end gap-3"
    >
      <Field
        label="Threshold (%)"
        error={errors.threshold?.message}
        helpText="Between 50 and 100. Default 90."
        className="sm:max-w-xs"
      >
        <Input
          type="number"
          min={50}
          max={100}
          step={1}
          inputMode="numeric"
          className="font-mono"
          {...register('threshold')}
        />
      </Field>
      <input
        type="range"
        min={50}
        max={100}
        step={1}
        aria-label="Threshold slider"
        aria-valuetext={`${value}%`}
        className="sm:flex-1 accent-teal h-[38px]"
        value={Number.isFinite(Number(value)) ? Number(value) : initial}
        onChange={(e) =>
          setValue('threshold', Number(e.target.value), { shouldDirty: true, shouldValidate: true })
        }
      />
      <Button type="submit" isLoading={isSubmitting} disabled={!isDirty}>
        Save threshold
      </Button>
    </form>
  );
};
