import React from 'react';
import type { UseFormReturn } from 'react-hook-form';
import { CheckCircle2, FileText, ScanText, TriangleAlert } from 'lucide-react';
import type { CaseOption } from '../../api/cases';
import { DOCUMENT_TYPE_LABELS, LANGUAGES } from '../../api/documents';
import { Field } from '../../components/ui/Field';
import { Input } from '../../components/ui/Input';
import { Select } from '../../components/ui/Select';
import { Checkbox } from '../../components/ui/Checkbox';
import { FilePreview } from './FilePreview';
import { DOCUMENT_TYPES, isLowConfidence, type SelectedFile, type WizardValues } from './wizardSchema';

interface ReviewFieldsStepProps {
  form: UseFormReturn<WizardValues>;
  selected: SelectedFile;
  cases: CaseOption[];
  threshold: number;
}

export const ReviewFieldsStep: React.FC<ReviewFieldsStepProps> = ({ form, selected, cases, threshold }) => {
  const { register, watch, setValue, formState } = form;
  const fields = watch('fields');
  const isText = selected.textContent !== null;
  const errors = formState.errors;

  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
      <div className="space-y-5 min-w-0">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <Field label="Document type" required error={errors.documentType?.message}>
            <Select {...register('documentType')} options={DOCUMENT_TYPES.map((t) => ({ value: t, label: DOCUMENT_TYPE_LABELS[t] }))} />
          </Field>
          <Field label="Associated case" required error={errors.caseId?.message}>
            <Select {...register('caseId')}>
              <option value="">Select a case…</option>
              {cases.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.id} · FIR {c.firNumber}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Language" required error={errors.language?.message}>
            <Select {...register('language')} options={LANGUAGES.map((l) => ({ value: l, label: l }))} />
          </Field>
        </div>

        <section aria-labelledby="extracted-fields-title">
          <div className="flex flex-wrap items-baseline justify-between gap-2 mb-2">
            <h3 id="extracted-fields-title" className="text-headline-sm text-navy">
              Extracted fields
            </h3>
            <span className="flex items-center gap-1.5 text-body-sm text-text-secondary">
              {isText ? (
                <>
                  <FileText className="w-3.5 h-3.5" aria-hidden="true" /> Parsed from text (deterministic, read-only)
                </>
              ) : (
                <>
                  <ScanText className="w-3.5 h-3.5" aria-hidden="true" /> Mock OCR · confirm anything below {threshold}%
                </>
              )}
            </span>
          </div>

          {fields.length === 0 ? (
            <p className="border border-dashed border-border rounded-lg p-4 text-body-md text-text-secondary">
              No “Key: Value” lines were found. The document will be sealed by its hash only, and copies can only be
              verified byte-for-byte.
            </p>
          ) : (
            <ul className="space-y-2">
              {fields.map((f, i) => {
                const low = isLowConfidence(f, threshold);
                const pending = low && !f.confirmedByUser;
                const valueError = errors.fields?.[i]?.value?.message;
                const confirmError = errors.fields?.[i]?.confirmedByUser?.message;
                return (
                  <li
                    key={f.key}
                    className={`rounded-lg border p-3 ${pending ? 'border-inconclusive/60 bg-inconclusive-bg' : 'border-border bg-surface'}`}
                  >
                    {isText ? (
                      <div className="grid grid-cols-1 sm:grid-cols-[11rem_1fr] gap-x-3 gap-y-0.5">
                        <span className="text-label-caps text-text-secondary pt-0.5">{f.label}</span>
                        <span className="text-body-md break-words">{f.value || <em className="text-text-secondary">(empty)</em>}</span>
                      </div>
                    ) : (
                      <>
                        <Field
                          label={
                            <span className="flex flex-wrap items-center gap-2">
                              {f.label}
                              <span
                                className={`normal-case tracking-normal font-mono text-code-sm px-1.5 py-0.5 rounded-sm border ${
                                  low ? 'border-inconclusive/50 bg-surface text-inconclusive-text' : 'border-border bg-canvas text-text-secondary'
                                }`}
                              >
                                {f.confidence}% confidence
                              </span>
                            </span>
                          }
                          error={valueError}
                          helpText={low ? `Below the ${threshold}% threshold. Editing the value counts as confirming it.` : undefined}
                        >
                          <Input
                            {...register(`fields.${i}.value`, {
                              onChange: () => {
                                if (low) setValue(`fields.${i}.confirmedByUser`, true, { shouldDirty: true });
                              },
                            })}
                          />
                        </Field>
                        {low && (
                          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                            <Checkbox label="I checked this value against the document" {...register(`fields.${i}.confirmedByUser`)} />
                            <span className={`flex items-center gap-1 text-body-sm font-semibold ${pending ? 'text-inconclusive-text' : 'text-identical-text'}`}>
                              {pending ? (
                                <>
                                  <TriangleAlert className="w-3.5 h-3.5 text-inconclusive" aria-hidden="true" /> Needs review
                                </>
                              ) : (
                                <>
                                  <CheckCircle2 className="w-3.5 h-3.5 text-identical" aria-hidden="true" /> Confirmed
                                </>
                              )}
                            </span>
                          </div>
                        )}
                        {confirmError && (
                          <p role="alert" className="mt-1 text-body-sm text-inconclusive-text">
                            {confirmError}
                          </p>
                        )}
                      </>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      </div>

      <section aria-labelledby="preview-title" className="min-w-0">
        <h3 id="preview-title" className="text-headline-sm text-navy mb-2">
          Page preview
        </h3>
        <FilePreview selected={selected} />
      </section>
    </div>
  );
};
