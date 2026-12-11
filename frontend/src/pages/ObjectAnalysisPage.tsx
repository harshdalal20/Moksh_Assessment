import React, { useCallback, useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { StatusBadge } from '../components/StatusBadge';
import { extractApiErrorMessage } from '../services/api';
import {
  getDrawingObjectCounts,
  listDrawingObjects,
} from '../services/drawingService';
import { DrawingObject, DrawingObjectCountsResponse } from '../types/drawing';

export const ObjectAnalysisPage: React.FC = () => {
  const { drawingId } = useParams<{ drawingId: string }>();
  const [searchParams] = useSearchParams();
  const sampleId = searchParams.get('sampleId');

  const [objects, setObjects] = useState<DrawingObject[]>([]);
  const [hasGroundTruth, setHasGroundTruth] = useState<boolean>(false);
  const [counts, setCounts] = useState<DrawingObjectCountsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalysis = useCallback(async () => {
    if (!drawingId) {
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [objectsRes, countsRes] = await Promise.all([
        listDrawingObjects(drawingId),
        getDrawingObjectCounts(drawingId),
      ]);
      setObjects(objectsRes.items);
      setHasGroundTruth(objectsRes.has_ground_truth);
      setCounts(countsRes);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [drawingId]);

  useEffect(() => {
    void loadAnalysis();
  }, [loadAnalysis]);

  if (!drawingId) {
    return (
      <EmptyState
        title="No drawing selected"
        description="Open a drawing from the Dataset Browser to inspect object analysis."
      />
    );
  }

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="h-8 w-56 animate-pulse rounded bg-slate-200" />
        <div className="h-64 animate-pulse rounded-lg bg-slate-200" />
      </div>
    );
  }

  if (error) {
    return (
      <ErrorBanner
        title="Unable to load object analysis"
        message={error}
        onRetry={() => void loadAnalysis()}
      />
    );
  }

  const total = counts?.total ?? objects.length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold text-slate-900">
              Object Analysis
            </h1>
            {hasGroundTruth ? (
              <StatusBadge
                status="ground_truth"
                label="FloorPlanCAD Ground Truth"
              />
            ) : (
              <StatusBadge
                status="unannotated"
                label="Unannotated User Upload"
              />
            )}
          </div>
          <p className="mt-1 text-sm text-slate-600">
            {total} total extracted objects across{' '}
            {counts?.by_class.length ?? 0} active classes.
          </p>
        </div>

        <Link
          to={`/drawings/${drawingId}${
            sampleId ? `?sampleId=${encodeURIComponent(sampleId)}` : ''
          }`}
          className="rounded-md bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-700"
        >
          Open in Viewer
        </Link>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">
            Counts by Category Group
          </h2>
          {counts && counts.by_category_group.length > 0 ? (
            <div className="mt-4 space-y-3">
              {counts.by_category_group.map((group) => {
                const pct = total > 0 ? (group.count / total) * 100 : 0;
                return (
                  <div key={group.category_group}>
                    <div className="flex justify-between text-xs font-medium text-slate-700">
                      <span className="capitalize">
                        {group.category_group.replace(/_/g, ' ')}
                      </span>
                      <span>
                        {group.count} ({pct.toFixed(1)}%)
                      </span>
                    </div>
                    <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-indigo-600"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <p className="mt-4 text-sm text-slate-500">No objects recorded.</p>
          )}
        </section>

        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">
            Counts by Class
          </h2>
          {counts && counts.by_class.length > 0 ? (
            <div className="mt-4 max-h-72 space-y-2 overflow-y-auto pr-1">
              {counts.by_class.map((cls) => (
                <div
                  key={cls.class_name}
                  className="flex items-center justify-between rounded border border-slate-100 px-3 py-1.5 text-xs"
                >
                  <span className="flex items-center gap-2 font-medium text-slate-800">
                    <span
                      className="inline-block h-2.5 w-2.5 rounded-sm"
                      style={{ backgroundColor: cls.display_color }}
                    />
                    {cls.class_name}
                    {cls.is_stuff && (
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">
                        stuff
                      </span>
                    )}
                  </span>
                  <span className="font-mono font-semibold text-slate-900">
                    {cls.count}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="mt-4 text-sm text-slate-500">No classes recorded.</p>
          )}
        </section>
      </div>

      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">
          Extracted Object Records
        </h2>
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-xs">
            <thead>
              <tr className="text-left font-semibold uppercase tracking-wide text-slate-500">
                <th className="py-2 pr-4">Class</th>
                <th className="py-2 pr-4">Category</th>
                <th className="py-2 pr-4">Provenance</th>
                <th className="py-2 pr-4">Pixel Box (x, y, w×h)</th>
                <th className="py-2 pr-4">Normalized Box</th>
                <th className="py-2">Mask</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {objects.map((obj) => (
                <tr key={obj.id}>
                  <td className="py-2 pr-4 font-medium text-slate-900">
                    {obj.current_label}
                    {obj.is_corrected && (
                      <span className="ml-1.5 text-[11px] text-amber-700">
                        (orig: {obj.original_label})
                      </span>
                    )}
                  </td>
                  <td className="py-2 pr-4 text-slate-600">
                    {obj.category_group}
                  </td>
                  <td className="py-2 pr-4">
                    <StatusBadge
                      status={
                        obj.annotation_source === 'ground_truth'
                          ? 'ground_truth'
                          : 'neutral'
                      }
                      label={
                        obj.annotation_source === 'ground_truth'
                          ? 'Ground Truth'
                          : 'Prediction'
                      }
                    />
                  </td>
                  <td className="py-2 pr-4 font-mono text-slate-700">
                    ({obj.pixel_bbox.x}, {obj.pixel_bbox.y}){' '}
                    {obj.pixel_bbox.width}×{obj.pixel_bbox.height}
                  </td>
                  <td className="py-2 pr-4 font-mono text-slate-600">
                    [{obj.bbox_x.toFixed(3)}, {obj.bbox_y.toFixed(3)},{' '}
                    {obj.bbox_w.toFixed(3)}, {obj.bbox_h.toFixed(3)}]
                  </td>
                  <td className="py-2 text-slate-600">
                    {obj.mask_data ? 'Available' : 'None'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
