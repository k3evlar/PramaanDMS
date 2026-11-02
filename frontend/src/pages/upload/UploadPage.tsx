import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useBlocker, useSearchParams } from 'react-router-dom';
import { useForm, type Resolver } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { ArrowLeft, ArrowRight, FileClock, Lock, Plus, Save } from 'lucide-react';
import type { SealedDocument, UploadDraft } from '../../types';
import { listUploadTargets } from '../../api/cases';
import { clearUploadDraft, findSealedByHash, getUploadDraft, saveUploadDraft, sealDocument } from '../../api/documents';
import { getSettings } from '../../api/settings';
import { useSession } from '../../api/session';
import { errorMessage, useApi } from '../../api/useApi';
import { hashFile } from '../../lib/hash';
import { isTextFile, labelForKey, parseKeyValueText } from '../../lib/parseFields';
import { generateMockOcrFields } from '../../lib/mockOcr';
import { formatDateTimeIST } from '../../lib/format';
import { PageHeader } from '../../components/domain/PageHeader';
import { Stepper } from '../../components/domain/Stepper';
import { Button } from '../../components/ui/Button';
import { Modal } from '../../components/ui/Modal';
import { Skeleton } from '../../components/ui/Skeleton';
import { ErrorState } from '../../components/ui/ErrorState';
import { toast } from '../../components/ui/Toast';
import { SelectFileStep } from './SelectFileStep';
import { ReviewFieldsStep } from './ReviewFieldsStep';
import { ReviewSealStep } from './ReviewSealStep';
import { SealReceipt } from './SealReceipt';
import {
  ACCEPTED_EXTENSIONS,
  WIZARD_STEPS,
  guessDocumentType,
  isLowConfidence,
  makeWizardSchema,
  type SelectedFile,
  type WizardValues,
} from './wizardSchema';

type Step = 0 | 1 | 2 | 3;

const EMPTY_VALUES: WizardValues = { documentType: 'FIR', caseId: '', language: 'English', fields: [] };

function mimeFor(file: File): string {
  if (file.type) return file.type;
  const n = file.name.toLowerCase();
  if (n.endsWith('.txt')) return 'text/plain';
  if (n.endsWith('.pdf')) return 'application/pdf';
  if (n.endsWith('.png')) return 'image/png';
  if (/\.jpe?g$/.test(n)) return 'image/jpeg';
  return 'application/octet-stream';
}

/** Exact text (BOM and line endings kept) so the stored text re-encodes to the hashed bytes. */
async function readExactText(file: File): Promise<string | null> {
  try {
    return new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(await file.arrayBuffer());
  } catch {
    return null;
  }
}

export const UploadPage: React.FC = () => {
  const { user } = useSession();
  const [searchParams] = useSearchParams();
  const presetCase = searchParams.get('case') ?? '';

  const boot = useApi(async () => {
    const [cases, settings, draft] = await Promise.all([listUploadTargets(), getSettings(), getUploadDraft()]);
    return { cases, settings, draft };
  }, []);
  const cases = useMemo(() => boot.data?.cases ?? [], [boot.data]);
  const threshold = boot.data?.settings.ocrConfidenceThreshold ?? 90;
  const thresholdRef = useRef(threshold);
  thresholdRef.current = threshold;

  const [step, setStep] = useState<Step>(0);
  const [selected, setSelected] = useState<SelectedFile | null>(null);
  const [progress, setProgress] = useState<number | undefined>(undefined);
  const [hashing, setHashing] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [duplicates, setDuplicates] = useState<SealedDocument[]>([]);
  const [draftOffer, setDraftOffer] = useState<UploadDraft | null>(null);
  const [pendingDraft, setPendingDraft] = useState<UploadDraft | null>(null);
  const [draftMismatch, setDraftMismatch] = useState<string | null>(null);
  const [savingDraft, setSavingDraft] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [sealing, setSealing] = useState(false);
  const [sealError, setSealError] = useState<string | null>(null);
  const [sealed, setSealed] = useState<SealedDocument | null>(null);
  const [dirty, setDirty] = useState(false);
  const [announcement, setAnnouncement] = useState('');
  const stepHeadingRef = useRef<HTMLHeadingElement>(null);
  const ocrTypeRef = useRef<WizardValues['documentType'] | null>(null);
  const bootHandled = useRef(false);

  const resolver: Resolver<WizardValues> = (values, context, options) =>
    zodResolver(makeWizardSchema(thresholdRef.current))(values, context, options) as ReturnType<Resolver<WizardValues>>;
  const form = useForm<WizardValues>({ resolver, defaultValues: EMPTY_VALUES });
  const values = form.watch();

  // Offer the saved draft once, on first load.
  useEffect(() => {
    if (!boot.data || bootHandled.current) return;
    bootHandled.current = true;
    setDraftOffer(boot.data.draft);
  }, [boot.data]);

  // Any edit to the form marks the wizard as having unsaved changes.
  useEffect(() => {
    const sub = form.watch(() => setDirty(true));
    return () => sub.unsubscribe();
  }, [form]);

  // Move focus to the step heading and announce the step.
  const firstRender = useRef(true);
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    setAnnouncement(`Step ${step + 1} of ${WIZARD_STEPS.length}: ${WIZARD_STEPS[step].label}`);
    stepHeadingRef.current?.focus();
  }, [step]);

  // OCR fields depend on the document type; regenerate when it changes for scanned files.
  useEffect(() => {
    if (!selected || isTextFile(selected.name, selected.type)) return;
    if (ocrTypeRef.current === values.documentType) return;
    ocrTypeRef.current = values.documentType;
    form.setValue(
      'fields',
      generateMockOcrFields(values.documentType, selected.sha256).map((f) => ({ ...f, confirmedByUser: false })),
      { shouldDirty: true }
    );
  }, [values.documentType, selected, form]);

  const initialValuesFor = useCallback(
    (sel: SelectedFile): WizardValues => {
      const documentType = guessDocumentType(sel.name);
      const isText = isTextFile(sel.name, sel.type);
      const fields: WizardValues['fields'] =
        sel.textContent !== null
          ? parseKeyValueText(sel.textContent).map((f) => ({ key: f.key, label: labelForKey(f.key), value: f.value, confidence: null, confirmedByUser: false }))
          : isText
            ? []
            : generateMockOcrFields(documentType, sel.sha256).map((f) => ({ ...f, confirmedByUser: false }));
      let caseId = cases.some((c) => c.id === presetCase) ? presetCase : '';
      if (!caseId) {
        const fir = fields.find((f) => f.key === 'fir_number')?.value;
        caseId = cases.find((c) => c.firNumber === fir)?.id ?? '';
      }
      ocrTypeRef.current = documentType;
      return { documentType, caseId, language: 'English', fields };
    },
    [cases, presetCase]
  );

  const restoreDraft = (draft: UploadDraft, sel: SelectedFile) => {
    ocrTypeRef.current = draft.documentType;
    form.reset({
      documentType: draft.documentType,
      caseId: draft.caseId,
      language: draft.language,
      fields: draft.fields.map((f) => ({ ...f, confirmedByUser: Boolean(f.confirmedByUser) })),
    });
    setSelected(sel);
    setStep((draft.step - 1) as Step);
    setDirty(false);
    findSealedByHash(sel.sha256).then(setDuplicates, () => setDuplicates([]));
  };

  const handleFile = async (file: File) => {
    setFileError(null);
    setDraftMismatch(null);
    if (!ACCEPTED_EXTENSIONS.some((ext) => file.name.toLowerCase().endsWith(ext))) {
      setFileError(`${file.name} is not a supported type. Use ${ACCEPTED_EXTENSIONS.join(', ')}.`);
      return;
    }
    setHashing(true);
    setProgress(0);
    setDuplicates([]);
    setConfirmed(false);
    try {
      const { sha256 } = await hashFile(file, setProgress);
      const type = mimeFor(file);
      const textContent = isTextFile(file.name, type) ? await readExactText(file) : null;
      if (isTextFile(file.name, type) && textContent === null) {
        setFileError('This .txt file is not valid UTF-8 text, so no fields can be extracted. It can still be sealed by its hash.');
      }
      const sel: SelectedFile = { file, name: file.name, size: file.size, type, sha256, textContent };

      if (pendingDraft) {
        const draft = pendingDraft;
        setPendingDraft(null);
        if (draft.sha256 === sha256) {
          restoreDraft(draft, sel);
          toast.success(`Draft for ${draft.fileName} restored.`, 'Draft resumed');
          return;
        }
        setDraftMismatch(
          `The SHA-256 of ${file.name} does not match the draft saved for ${draft.fileName}, so the draft was not applied. You are starting a new upload; the saved draft is replaced only if you save again.`
        );
      }

      form.reset(initialValuesFor(sel));
      setSelected(sel);
      setDirty(true);
      findSealedByHash(sha256).then(setDuplicates, () => setDuplicates([]));
    } catch (err) {
      setFileError(`Could not hash ${file.name}: ${errorMessage(err)}`);
    } finally {
      setHashing(false);
    }
  };

  const resumeDraft = (draft: UploadDraft) => {
    setDraftOffer(null);
    if (draft.textContent !== null) {
      restoreDraft(draft, {
        file: null,
        name: draft.fileName,
        size: draft.fileSize,
        type: draft.mimeType,
        sha256: draft.sha256,
        textContent: draft.textContent,
      });
    } else {
      setPendingDraft(draft);
      setStep(0);
    }
  };

  const discardDraft = async () => {
    setDraftOffer(null);
    setPendingDraft(null);
    await clearUploadDraft();
    toast.info('The saved draft was discarded.', 'Draft discarded');
  };

  const saveDraft = async (): Promise<boolean> => {
    if (!selected) return false;
    setSavingDraft(true);
    try {
      const v = form.getValues();
      await saveUploadDraft({
        step: Math.min(3, Math.max(1, step + 1)) as UploadDraft['step'],
        fileName: selected.name,
        fileSize: selected.size,
        mimeType: selected.type,
        sha256: selected.sha256,
        textContent: selected.textContent,
        documentType: v.documentType,
        caseId: v.caseId,
        language: v.language,
        fields: v.fields,
      });
      setDirty(false);
      toast.success(
        selected.textContent === null ? 'Draft saved. You will need to re-select the file to resume.' : 'Draft saved.',
        'Draft saved'
      );
      return true;
    } catch (err) {
      toast.error(errorMessage(err), 'Could not save draft');
      return false;
    } finally {
      setSavingDraft(false);
    }
  };

  const seal = async () => {
    if (!selected) return;
    setSealing(true);
    setSealError(null);
    try {
      const v = form.getValues();
      const doc = await sealDocument({
        caseId: v.caseId,
        documentType: v.documentType,
        language: v.language,
        fileName: selected.name,
        fileSize: selected.size,
        mimeType: selected.type,
        sha256: selected.sha256,
        textContent: selected.textContent,
        fields: v.fields.map((f) => ({
          key: f.key,
          label: f.label,
          value: f.confidence === null ? f.value : f.value.trim(),
          confidence: f.confidence,
          ...(f.confidence !== null && isLowConfidence(f, threshold) ? { confirmedByUser: f.confirmedByUser } : {}),
        })),
      });
      setDirty(false);
      setSealed(doc);
      setStep(3);
      toast.success(`${doc.id} sealed as ledger entry #${doc.ledgerSeq}.`, 'Document sealed');
    } catch (err) {
      setSealError(errorMessage(err));
    } finally {
      setSealing(false);
    }
  };

  const startOver = () => {
    form.reset(EMPTY_VALUES);
    setSelected(null);
    setProgress(undefined);
    setDuplicates([]);
    setSealed(null);
    setConfirmed(false);
    setSealError(null);
    setFileError(null);
    setDraftMismatch(null);
    setDirty(false);
    setStep(0);
  };

  // Leaving with unsaved changes asks first (in-app navigation and tab close).
  const hasUnsaved = dirty && !sealed && selected !== null;
  const blocker = useBlocker(({ currentLocation, nextLocation }) => hasUnsaved && currentLocation.pathname !== nextLocation.pathname);
  useEffect(() => {
    if (!hasUnsaved) return;
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, [hasUnsaved]);

  const pendingReview = values.fields.filter((f) => isLowConfidence(f, threshold) && !f.confirmedByUser).length;
  const emptyOcr = values.fields.filter((f) => f.confidence !== null && f.value.trim() === '').length;
  const proceedBlockers = [
    !values.caseId && 'choose the associated case',
    pendingReview > 0 && `confirm ${pendingReview} low-confidence field${pendingReview === 1 ? '' : 's'}`,
    emptyOcr > 0 && `fill ${emptyOcr} empty field${emptyOcr === 1 ? '' : 's'}`,
  ].filter((x): x is string => Boolean(x));

  const header = (
    <div className="no-print">
      <PageHeader
        title="Upload & Seal"
        description="Hash a document, review its extracted fields, and seal it into the audit ledger."
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Upload & Seal' }]}
        actions={
          sealed ? (
            <Button variant="secondary" leftIcon={<Plus className="w-4 h-4" aria-hidden="true" />} onClick={startOver}>
              Seal another document
            </Button>
          ) : selected && step < 3 ? (
            <Button variant="secondary" leftIcon={<Save className="w-4 h-4" aria-hidden="true" />} onClick={saveDraft} isLoading={savingDraft} disabled={hashing}>
              Save draft
            </Button>
          ) : undefined
        }
      />
    </div>
  );

  if (boot.loading) {
    return (
      <div>
        {header}
        <div className="space-y-4" aria-busy="true">
          <Skeleton height={56} />
          <Skeleton height={240} />
        </div>
      </div>
    );
  }

  if (boot.error) {
    return (
      <div>
        {header}
        <ErrorState title="Could not open the upload wizard" message={boot.error.message} onRetry={boot.reload} />
      </div>
    );
  }

  return (
    <div>
      {header}
      <p className="sr-only" aria-live="polite">
        {announcement}
      </p>

      {draftOffer && !selected && (
        <section aria-labelledby="draft-offer-title" className="no-print mb-6 flex flex-col sm:flex-row sm:items-center gap-3 rounded-lg border border-equivalent/40 bg-equivalent-bg p-4">
          <FileClock className="w-5 h-5 text-equivalent shrink-0" aria-hidden="true" />
          <div className="flex-1 min-w-0">
            <h2 id="draft-offer-title" className="text-headline-sm text-navy">
              You have a saved draft
            </h2>
            <p className="text-body-md text-text">
              <span className="font-mono break-all">{draftOffer.fileName}</span>, step {draftOffer.step} of {WIZARD_STEPS.length}, saved{' '}
              <time dateTime={draftOffer.savedAt} className="font-mono">
                {formatDateTimeIST(draftOffer.savedAt)}
              </time>
              .
            </p>
          </div>
          <div className="flex gap-2">
            <Button variant="primary" size="sm" onClick={() => resumeDraft(draftOffer)}>
              Resume draft
            </Button>
            <Button variant="secondary" size="sm" onClick={discardDraft}>
              Discard
            </Button>
          </div>
        </section>
      )}

      <Stepper steps={WIZARD_STEPS} current={step} allComplete={sealed !== null} className="no-print mb-6" />

      <section aria-labelledby="step-title" className="bg-surface border border-border rounded-lg p-4 sm:p-6">
        <h2 id="step-title" ref={stepHeadingRef} tabIndex={-1} className={`text-headline-md text-navy mb-4 outline-none ${step === 3 ? 'no-print' : ''}`}>
          <span className="text-text-secondary font-normal">Step {step + 1} of {WIZARD_STEPS.length}: </span>
          {step === 0 && 'Select file'}
          {step === 1 && 'Review extracted fields'}
          {step === 2 && 'Review and seal'}
          {step === 3 && 'Seal receipt'}
        </h2>

        {step === 0 && (
          <SelectFileStep
            selected={selected}
            progress={progress}
            hashing={hashing}
            error={fileError}
            duplicates={duplicates}
            draftFileName={pendingDraft?.fileName ?? null}
            draftMismatch={draftMismatch}
            onSelect={handleFile}
          />
        )}
        {step === 1 && selected && <ReviewFieldsStep form={form} selected={selected} cases={cases} threshold={threshold} />}
        {step === 2 && selected && (
          <ReviewSealStep
            selected={selected}
            values={values}
            caseOption={cases.find((c) => c.id === values.caseId)}
            user={user}
            confirmed={confirmed}
            onConfirmedChange={setConfirmed}
            error={sealError}
          />
        )}
        {step === 3 && sealed && <SealReceipt document={sealed} caseTitle={cases.find((c) => c.id === sealed.caseId)?.title} />}

        {step < 3 && (
          <div className="no-print mt-6 pt-4 border-t border-border flex flex-col-reverse sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              {step > 0 && (
                <Button variant="ghost" leftIcon={<ArrowLeft className="w-4 h-4" aria-hidden="true" />} onClick={() => setStep((s) => (s - 1) as Step)} disabled={sealing}>
                  Back
                </Button>
              )}
            </div>
            <div className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-3">
              {step === 1 && proceedBlockers.length > 0 && (
                <p id="proceed-reason" className="text-body-md text-inconclusive-text">
                  To continue, {proceedBlockers.join(' and ')}.
                </p>
              )}
              {step === 0 && (
                <Button
                  variant="primary"
                  rightIcon={<ArrowRight className="w-4 h-4" aria-hidden="true" />}
                  disabled={!selected || hashing || pendingDraft !== null}
                  onClick={() => setStep(1)}
                >
                  Continue
                </Button>
              )}
              {step === 1 && (
                <Button
                  variant="primary"
                  rightIcon={<ArrowRight className="w-4 h-4" aria-hidden="true" />}
                  disabled={proceedBlockers.length > 0}
                  aria-describedby={proceedBlockers.length > 0 ? 'proceed-reason' : undefined}
                  onClick={form.handleSubmit(() => setStep(2))}
                >
                  Proceed to review
                </Button>
              )}
              {step === 2 && (
                <Button variant="primary" leftIcon={<Lock className="w-4 h-4" aria-hidden="true" />} disabled={!confirmed} isLoading={sealing} onClick={seal}>
                  Seal document
                </Button>
              )}
            </div>
          </div>
        )}
      </section>

      {cases.length === 0 && step === 1 && (
        <p className="no-print mt-3 text-body-md text-text-secondary">
          You have no open cases to attach documents to. Request access to a case from{' '}
          <Link to="/access-requests" className="text-navy underline">
            Access requests
          </Link>
          .
        </p>
      )}

      <Modal
        isOpen={blocker.state === 'blocked'}
        onClose={() => blocker.reset?.()}
        title="Leave without saving?"
        subtitle="Your upload has unsaved changes. Save a draft to continue later, or leave and discard them."
        footer={
          <>
            <Button variant="ghost" onClick={() => blocker.reset?.()}>
              Stay on this page
            </Button>
            <Button
              variant="secondary"
              isLoading={savingDraft}
              onClick={async () => {
                if (await saveDraft()) blocker.proceed?.();
              }}
            >
              Save draft and leave
            </Button>
            <Button variant="destructive" onClick={() => blocker.proceed?.()}>
              Leave without saving
            </Button>
          </>
        }
      >
        <p className="text-body-md text-text">
          {selected ? (
            <>
              <span className="font-mono break-all">{selected.name}</span> has been hashed but not sealed.
            </>
          ) : (
            'The document has not been sealed.'
          )}
        </p>
      </Modal>

    </div>
  );
};
