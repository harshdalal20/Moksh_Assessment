import React from 'react';

export type StatusVariant =
  | 'pending'
  | 'processing'
  | 'completed'
  | 'failed'
  | 'ground_truth'
  | 'unannotated'
  | 'synthetic'
  | 'supplementary'
  | 'added'
  | 'removed'
  | 'moved'
  | 'ok'
  | 'error'
  | 'neutral';

const VARIANT_STYLES: Record<StatusVariant, string> = {
  pending: 'bg-slate-100 text-slate-700 border-slate-300',
  processing: 'bg-blue-50 text-blue-700 border-blue-200',
  completed: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  ok: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  failed: 'bg-red-50 text-red-700 border-red-200',
  error: 'bg-red-50 text-red-700 border-red-200',
  ground_truth: 'bg-indigo-50 text-indigo-700 border-indigo-200',
  unannotated: 'bg-amber-50 text-amber-800 border-amber-200',
  synthetic: 'bg-purple-50 text-purple-700 border-purple-200',
  supplementary: 'bg-cyan-50 text-cyan-800 border-cyan-200',
  added: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  removed: 'bg-red-50 text-red-700 border-red-200',
  moved: 'bg-amber-50 text-amber-800 border-amber-200',
  neutral: 'bg-slate-100 text-slate-700 border-slate-200',
};

export interface StatusBadgeProps {
  status: string;
  label?: string;
  className?: string;
}

export const StatusBadge: React.FC<StatusBadgeProps> = ({
  status,
  label,
  className = '',
}) => {
  const normalized = status.toLowerCase() as StatusVariant;
  const style = VARIANT_STYLES[normalized] ?? VARIANT_STYLES.neutral;
  const displayLabel = label ?? status.replace(/_/g, ' ');

  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium capitalize ${style} ${className}`}
    >
      {displayLabel}
    </span>
  );
};
