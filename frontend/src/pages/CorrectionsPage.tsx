import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { StatusBadge } from '../components/StatusBadge';
import { extractApiErrorMessage } from '../services/api';
import { listAllCorrections } from '../services/correctionService';
import { CorrectionRecord } from '../types/correction';

function formatAuditValue(val: Record<string, unknown>): string {
  if (typeof val.label === 'string' && Object.keys(val).length === 1) {
    return val.label;
  }
  return Object.entries(val)
    .map(([k, v]) => `${k}: ${v === null || v === undefined ? '—' : String(v)}`)
    .join(', ');
}

export const CorrectionsPage: React.FC = () => {
  const [records, setRecords] = useState<CorrectionRecord[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await listAllCorrections({ skip: 0, limit: 100 });
      setRecords(res.items);
      setTotal(res.total);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadHistory();
  }, [loadHistory]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            Corrections Audit History
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Chronological log of manual annotation corrections. Original
            FloorPlanCAD labels are always preserved alongside corrected values.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadHistory()}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      {loading ? (
        <div className="space-y-3" aria-busy="true">
          {Array.from({ length: 4 }).map((_, idx) => (
            <div
              key={idx}
              className="h-12 animate-pulse rounded bg-slate-200"
            />
          ))}
        </div>
      ) : error ? (
        <ErrorBanner
          title="Unable to load corrections audit history"
          message={error}
          onRetry={() => void loadHistory()}
        />
      ) : records.length === 0 ? (
        <EmptyState
          title="No annotation corrections recorded yet"
          description="Open any drawing in the Drawing Viewer, select an object, and submit a class label correction to create an audit entry."
        >
          <Link
            to="/dataset"
            className="text-sm font-medium text-indigo-600 hover:text-indigo-700"
          >
            Browse FloorPlanCAD Samples
          </Link>
        </EmptyState>
      ) : (
        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">
              Audit Records ({total})
            </h2>
          </div>
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead>
                <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <th className="py-2 pr-4">Timestamp</th>
                  <th className="py-2 pr-4">Entity</th>
                  <th className="py-2 pr-4">Original Value</th>
                  <th className="py-2 pr-4">Corrected Value</th>
                  <th className="py-2 pr-4">User</th>
                  <th className="py-2 pr-4">Notes</th>
                  <th className="py-2 text-right">Drawing</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.map((rec) => (
                  <tr key={rec.id} className="hover:bg-slate-50">
                    <td className="py-2.5 pr-4 text-xs text-slate-600">
                      {new Date(rec.created_at).toLocaleString()}
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge
                        status="supplementary"
                        label={(rec.entity_type ?? 'drawing_object').replace(/_/g, ' ')}
                      />
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge
                        status="neutral"
                        label={formatAuditValue(rec.original_value)}
                      />
                    </td>
                    <td className="py-2.5 pr-4">
                      <StatusBadge
                        status="completed"
                        label={formatAuditValue(rec.corrected_value)}
                      />
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-xs text-slate-700">
                      {rec.user_identity}
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-slate-600">
                      {rec.notes ?? '—'}
                    </td>
                    <td className="py-2.5 text-right">
                      <Link
                        to={`/drawings/${rec.drawing_id}`}
                        className="rounded-md bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                      >
                        Open Drawing
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  );
};
