import React, { useEffect, useState } from 'react';
import { extractApiErrorMessage } from '../services/api';
import { createObjectCorrection } from '../services/correctionService';
import { CorrectionRecord } from '../types/correction';
import { AnnotationClass, DrawingObject } from '../types/drawing';
import { ErrorBanner } from './ErrorBanner';

export interface AnnotationEditFormProps {
  object: DrawingObject;
  classes: AnnotationClass[];
  onCorrected: (
    updatedObject: DrawingObject,
    record: CorrectionRecord
  ) => void;
  onClose?: () => void;
}

export const AnnotationEditForm: React.FC<AnnotationEditFormProps> = ({
  object,
  classes,
  onCorrected,
  onClose,
}) => {
  const [correctedLabel, setCorrectedLabel] = useState<string>(
    object.current_label
  );
  const [userIdentity, setUserIdentity] = useState<string>('local-engineer');
  const [notes, setNotes] = useState<string>('');
  const [saving, setSaving] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    setCorrectedLabel(object.current_label);
    setNotes('');
    setError(null);
    setSuccessMsg(null);
  }, [object.id, object.current_label]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const response = await createObjectCorrection(object.id, {
        corrected_label: correctedLabel,
        user_identity: userIdentity.trim() || 'local-engineer',
        notes: notes.trim() ? notes.trim() : null,
      });
      setSuccessMsg(
        `Updated to "${response.object.current_label}" (original "${response.object.original_label}" preserved).`
      );
      onCorrected(response.object, response.correction);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      aria-label="Annotation edit form"
      className="rounded-lg border border-indigo-200 bg-indigo-50/40 p-3.5"
    >
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-indigo-900">
          Correct Annotation
        </h3>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="text-xs text-slate-500 hover:text-slate-800"
          >
            Close
          </button>
        )}
      </div>

      <div className="mt-2 space-y-1 text-xs text-slate-700">
        <div>
          Original preserved:{' '}
          <span className="font-mono font-semibold text-slate-900">
            {object.original_label}
          </span>
        </div>
        <div>
          Current label:{' '}
          <span className="font-mono font-semibold text-indigo-700">
            {object.current_label}
          </span>
        </div>
      </div>

      <form onSubmit={(e) => void handleSubmit(e)} className="mt-3 space-y-2.5">
        <div>
          <label
            htmlFor="corrected-label-select"
            className="block text-xs font-medium text-slate-700"
          >
            New Class Label
          </label>
          <select
            id="corrected-label-select"
            value={correctedLabel}
            onChange={(e) => setCorrectedLabel(e.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none"
          >
            {classes.map((cls) => (
              <option key={cls.id} value={cls.name}>
                {cls.name} ({cls.category_group})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="correction-user-input"
            className="block text-xs font-medium text-slate-700"
          >
            User Identity
          </label>
          <input
            id="correction-user-input"
            type="text"
            value={userIdentity}
            onChange={(e) => setUserIdentity(e.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div>
          <label
            htmlFor="correction-notes-input"
            className="block text-xs font-medium text-slate-700"
          >
            Notes (optional)
          </label>
          <textarea
            id="correction-notes-input"
            rows={2}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            placeholder="Reason for correction…"
            className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        {error && <ErrorBanner title="Correction failed" message={error} />}

        {successMsg && (
          <p className="rounded border border-emerald-200 bg-emerald-50 px-2.5 py-1.5 text-xs text-emerald-800">
            {successMsg}
          </p>
        )}

        <button
          type="submit"
          disabled={saving}
          className="w-full rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
        >
          {saving ? 'Saving…' : 'Save Correction'}
        </button>
      </form>
    </div>
  );
};
