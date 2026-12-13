import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { StatusBadge } from '../components/StatusBadge';
import { extractApiErrorMessage } from '../services/api';
import { ingestDataset, listDatasetSamples } from '../services/datasetService';
import { deleteDrawing, listAnnotationClasses } from '../services/drawingService';
import {
  AnnotationClass,
  DatasetIngestResponse,
  DatasetIngestSource,
  DatasetSample,
} from '../types/drawing';
import { UploadDrawingPage } from './UploadDrawingPage';

export const DatasetBrowserPage: React.FC = () => {
  const [samples, setSamples] = useState<DatasetSample[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [classes, setClasses] = useState<AnnotationClass[]>([]);
  const [selectedClass, setSelectedClass] = useState<string>('');

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [ingestSource, setIngestSource] =
    useState<DatasetIngestSource>('local_subset');
  const [ingestLimit, setIngestLimit] = useState<number>(50);
  const [ingesting, setIngesting] = useState<boolean>(false);
  const [ingestResult, setIngestResult] =
    useState<DatasetIngestResponse | null>(null);
  const [ingestError, setIngestError] = useState<string | null>(null);
  const [deletingDrawingId, setDeletingDrawingId] = useState<string | null>(
    null
  );

  const loadSamples = useCallback(async (classFilter: string) => {
    setLoading(true);
    setError(null);
    try {
      const response = await listDatasetSamples({
        limit: 100,
        class_name: classFilter || undefined,
      });
      setSamples(response.items);
      setTotal(response.total);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    listAnnotationClasses()
      .then((items) => setClasses(items))
      .catch(() => {
        // Non-blocking: class filter can still fall back to empty list
      });
  }, []);

  useEffect(() => {
    void loadSamples(selectedClass);
  }, [loadSamples, selectedClass]);

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setIngesting(true);
    setIngestError(null);
    setIngestResult(null);
    try {
      const clampedLimit = Math.max(1, Math.min(200, ingestLimit || 50));
      const result = await ingestDataset({
        source: ingestSource,
        limit: clampedLimit,
      });
      setIngestResult(result);
      await loadSamples(selectedClass);
    } catch (err) {
      setIngestError(extractApiErrorMessage(err));
    } finally {
      setIngesting(false);
    }
  };

  const handleDeleteSample = async (drawingId: string) => {
    setDeletingDrawingId(drawingId);
    setError(null);
    try {
      await deleteDrawing(drawingId);
      setSamples((prev) => prev.filter((s) => s.drawing_id !== drawingId));
      setTotal((prev) => Math.max(0, prev - 1));
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setDeletingDrawingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">
            FloorPlanCAD Dataset Browser
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Ingest and browse Voxel51/FloorPlanCAD floor-plan samples with
            30-class ground-truth annotations.
          </p>
        </div>
      </div>

      <UploadDrawingPage
        embedded
        onDrawingsChanged={() => void loadSamples(selectedClass)}
      />

      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">
          Ingest Dataset Subset
        </h2>
        <form
          onSubmit={(e) => void handleIngest(e)}
          className="mt-3 flex flex-wrap items-end gap-4"
        >
          <div>
            <label
              htmlFor="ingest-source"
              className="block text-xs font-medium text-slate-700"
            >
              Source
            </label>
            <select
              id="ingest-source"
              value={ingestSource}
              onChange={(e) =>
                setIngestSource(e.target.value as DatasetIngestSource)
              }
              className="mt-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none"
            >
              <option value="local_subset">
                Local Sample Subset (sample_data/floorplancad_subset)
              </option>
              {import.meta.env.VITE_ENABLE_HUGGINGFACE === 'true' && (
                <option value="huggingface">
                  Hugging Face (Voxel51/FloorPlanCAD)
                </option>
              )}
            </select>
          </div>

          <div>
            <label
              htmlFor="ingest-limit"
              className="block text-xs font-medium text-slate-700"
            >
              Sample Limit (1–200)
            </label>
            <input
              id="ingest-limit"
              type="number"
              min={1}
              max={200}
              value={ingestLimit}
              onChange={(e) => setIngestLimit(Number(e.target.value))}
              className="mt-1 w-28 rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={ingesting}
            className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {ingesting ? 'Ingesting…' : 'Ingest Subset'}
          </button>
        </form>

        {ingestError && (
          <ErrorBanner
            className="mt-4"
            title="Dataset ingestion failed"
            message={ingestError}
          />
        )}

        {ingestResult && (
          <div className="mt-4 rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
            <p className="font-medium">
              Ingestion {ingestResult.status}: {ingestResult.ingested_count}{' '}
              sample(s) ingested, {ingestResult.skipped_count} skipped.
            </p>
            {ingestResult.warnings.length > 0 && (
              <ul className="mt-1 list-disc pl-5 text-xs text-amber-800">
                {ingestResult.warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>

      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <h2 className="text-base font-semibold text-slate-900">
              Ingested Samples
            </h2>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
              {total} total
            </span>
          </div>

          <div className="flex items-center gap-3">
            <label
              htmlFor="class-filter"
              className="text-xs font-medium text-slate-700"
            >
              Filter by Class:
            </label>
            <select
              id="class-filter"
              value={selectedClass}
              onChange={(e) => setSelectedClass(e.target.value)}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none"
            >
              <option value="">All 30 classes</option>
              {classes.map((cls) => (
                <option key={cls.id} value={cls.name}>
                  {cls.name} ({cls.category_group})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="mt-4">
          {loading ? (
            <div className="space-y-3" aria-busy="true">
              {Array.from({ length: 4 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-12 animate-pulse rounded bg-slate-100"
                />
              ))}
            </div>
          ) : error ? (
            <ErrorBanner
              title="Unable to load dataset samples"
              message={error}
              onRetry={() => void loadSamples(selectedClass)}
            />
          ) : samples.length === 0 ? (
            <EmptyState
              title={
                selectedClass
                  ? `No samples contain "${selectedClass}"`
                  : 'No FloorPlanCAD samples ingested yet'
              }
              description={
                selectedClass
                  ? 'Try clearing the class filter to view all ingested samples.'
                  : 'Use the "Ingest Subset" form above to load the local FloorPlanCAD sample subset.'
              }
              actionLabel={selectedClass ? 'Clear Filter' : undefined}
              onAction={
                selectedClass ? () => setSelectedClass('') : undefined
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead>
                  <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <th className="py-2 pr-4">Sample ID</th>
                    <th className="py-2 pr-4">Filename</th>
                    <th className="py-2 pr-4">Dimensions</th>
                    <th className="py-2 pr-4">Objects</th>
                    <th className="py-2 pr-4">Provenance</th>
                    <th className="py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {samples.map((sample) => (
                    <tr key={sample.id} className="hover:bg-slate-50">
                      <td className="py-3 pr-4 font-mono text-xs font-medium text-slate-900">
                        {sample.sample_id}
                      </td>
                      <td className="py-3 pr-4 text-slate-700">
                        {sample.filename}
                      </td>
                      <td className="py-3 pr-4 text-slate-600">
                        {sample.width} × {sample.height} px ({sample.channels}
                        ch)
                      </td>
                      <td className="py-3 pr-4 font-medium text-slate-900">
                        {sample.object_count}
                      </td>
                      <td className="py-3 pr-4">
                        {sample.has_ground_truth ? (
                          <StatusBadge
                            status="ground_truth"
                            label="Ground Truth"
                          />
                        ) : (
                          <StatusBadge
                            status="unannotated"
                            label="Unannotated"
                          />
                        )}
                      </td>
                      <td className="py-3 text-right">
                        <div className="inline-flex items-center gap-2">
                          <Link
                            to={`/drawings/${sample.drawing_id}?sampleId=${encodeURIComponent(
                              sample.sample_id
                            )}`}
                            className="inline-flex items-center rounded-md bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                          >
                            Open Drawing
                          </Link>
                          <button
                            type="button"
                            disabled={deletingDrawingId === sample.drawing_id}
                            onClick={() =>
                              void handleDeleteSample(sample.drawing_id)
                            }
                            className="inline-flex items-center rounded-md bg-red-50 px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-100 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {deletingDrawingId === sample.drawing_id
                              ? 'Deleting…'
                              : 'Delete'}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </section>
    </div>
  );
};
