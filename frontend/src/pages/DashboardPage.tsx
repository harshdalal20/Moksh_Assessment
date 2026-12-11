import React, { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { StatusBadge } from '../components/StatusBadge';
import { extractApiErrorMessage } from '../services/api';
import { getDashboardSummary } from '../services/drawingService';
import { DashboardSummary } from '../types/drawing';

interface MetricCardProps {
  label: string;
  value: number;
  hint?: string;
}

const MetricCard: React.FC<MetricCardProps> = ({ label, value, hint }) => (
  <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
    <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
      {label}
    </p>
    <p className="mt-2 text-3xl font-bold text-slate-900">
      {value.toLocaleString()}
    </p>
    {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
  </div>
);

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadSummary = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await getDashboardSummary();
      setSummary(data);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSummary();
  }, [loadSummary]);

  if (loading) {
    return (
      <div className="space-y-6" aria-busy="true" aria-label="Loading dashboard">
        <div className="flex items-center justify-between">
          <div>
            <div className="h-7 w-40 animate-pulse rounded bg-slate-200" />
            <div className="mt-2 h-4 w-80 animate-pulse rounded bg-slate-200" />
          </div>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {Array.from({ length: 5 }).map((_, idx) => (
            <div
              key={idx}
              className="h-28 animate-pulse rounded-lg border border-slate-200 bg-white p-5"
            />
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
        <ErrorBanner
          title="Unable to load dashboard summary"
          message={error}
          onRetry={() => void loadSummary()}
        />
      </div>
    );
  }

  if (!summary || summary.total_drawings === 0) {
    return (
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
            <p className="mt-1 text-sm text-slate-600">
              Overview of FloorPlanCAD dataset samples, uploaded drawings, and
              revision comparisons.
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadSummary()}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            Refresh
          </button>
        </div>

        <EmptyState
          title="No drawings ingested or uploaded yet"
          description="Ingest the Voxel51/FloorPlanCAD sample subset to inspect 30-class ground-truth annotations, or upload a PNG/JPG floor-plan drawing."
          actionLabel="Open Dataset Browser"
          onAction={() => navigate('/dataset')}
        >
          <Link
            to="/upload"
            className="text-sm font-medium text-indigo-600 hover:text-indigo-700"
          >
            Or upload a PNG/JPG drawing
          </Link>
        </EmptyState>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Dashboard</h1>
          <p className="mt-1 text-sm text-slate-600">
            Overview of FloorPlanCAD dataset samples, uploaded drawings,
            extracted objects, and recent synthetic revision comparisons.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadSummary()}
          className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      <section
        aria-label="Summary metrics"
        className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5"
      >
        <MetricCard label="Total Drawings" value={summary.total_drawings} />
        <MetricCard
          label="Dataset Samples"
          value={summary.dataset_samples}
          hint="FloorPlanCAD ground truth"
        />
        <MetricCard
          label="Uploaded Drawings"
          value={summary.uploaded_drawings}
          hint="User PNG/JPG uploads"
        />
        <MetricCard
          label="Processed Drawings"
          value={summary.processed_drawings}
          hint="Completed status"
        />
        <MetricCard
          label="Extracted Objects"
          value={summary.total_objects}
          hint="Across 30 classes"
        />
      </section>

      <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900">
              Recent Revision Comparisons
            </h2>
            <Link
              to="/revisions"
              className="text-sm font-medium text-indigo-600 hover:text-indigo-700"
            >
              Compare Revisions
            </Link>
          </div>

          {summary.recent_comparisons.length === 0 ? (
            <div className="mt-4 rounded-md border border-dashed border-slate-200 bg-slate-50 p-6 text-center">
              <p className="text-sm text-slate-600">
                No synthetic Revision A / Revision B comparisons have been run
                yet.
              </p>
            </div>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead>
                  <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <th className="pb-2 pr-4">Comparison ID</th>
                    <th className="pb-2 pr-4">Type</th>
                    <th className="pb-2 pr-4">Diff Items</th>
                    <th className="pb-2">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {summary.recent_comparisons.map((comp) => (
                    <tr key={comp.comparison_id}>
                      <td className="py-2.5 pr-4 font-mono text-xs text-slate-700">
                        {comp.comparison_id.slice(0, 8)}…
                      </td>
                      <td className="py-2.5 pr-4">
                        <StatusBadge status="synthetic" label="Synthetic Pair" />
                      </td>
                      <td className="py-2.5 pr-4 font-medium text-slate-900">
                        {comp.diff_count}
                      </td>
                      <td className="py-2.5 text-slate-600">
                        {new Date(comp.created_at).toLocaleString()}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        <div className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">
            Quick Workflows
          </h2>
          <div className="mt-4 space-y-3">
            <Link
              to="/dataset"
              className="block rounded-md border border-slate-200 p-3 hover:border-indigo-300 hover:bg-indigo-50/40"
            >
              <p className="text-sm font-medium text-slate-900">
                Dataset Browser
              </p>
              <p className="mt-0.5 text-xs text-slate-600">
                Ingest and inspect FloorPlanCAD samples with ground-truth
                annotations.
              </p>
            </Link>
            <Link
              to="/upload"
              className="block rounded-md border border-slate-200 p-3 hover:border-indigo-300 hover:bg-indigo-50/40"
            >
              <p className="text-sm font-medium text-slate-900">
                Upload Drawing
              </p>
              <p className="mt-0.5 text-xs text-slate-600">
                Upload PNG or JPG drawings and monitor processing status.
              </p>
            </Link>
            <Link
              to="/corrections"
              className="block rounded-md border border-slate-200 p-3 hover:border-indigo-300 hover:bg-indigo-50/40"
            >
              <p className="text-sm font-medium text-slate-900">
                Corrections Audit
              </p>
              <p className="mt-0.5 text-xs text-slate-600">
                Review manual annotation corrections and original labels.
              </p>
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
};
