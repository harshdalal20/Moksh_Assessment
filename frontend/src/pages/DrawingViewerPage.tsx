import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { AnnotationEditForm } from '../components/AnnotationEditForm';
import { DrawingCanvas, FocusRequest } from '../components/DrawingCanvas';
import { StepViewer } from '../components/StepViewer';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { StatusBadge } from '../components/StatusBadge';
import { analyzeDrawingObjects } from '../services/aiService';
import { extractApiErrorMessage } from '../services/api';
import { getDatasetSample, listDatasetSamples } from '../services/datasetService';
import {
  getDrawingDetail,
  getDrawingImageUrl,
  getDrawingObjectCounts,
  listAnnotationClasses,
  listDrawingObjects,
} from '../services/drawingService';
import {
  AnnotationClass,
  DrawingObject,
  DrawingObjectCountsResponse,
} from '../types/drawing';

interface DrawingMeta {
  filename: string;
  width: number;
  height: number;
  sampleId?: string;
  sourceFormat?: string;
}

export const DrawingViewerPage: React.FC = () => {
  const { drawingId } = useParams<{ drawingId: string }>();
  const [searchParams] = useSearchParams();
  const sampleIdParam = searchParams.get('sampleId');

  const [objects, setObjects] = useState<DrawingObject[]>([]);
  const [hasGroundTruth, setHasGroundTruth] = useState<boolean>(false);
  const [counts, setCounts] = useState<DrawingObjectCountsResponse | null>(null);
  const [classes, setClasses] = useState<AnnotationClass[]>([]);
  const [meta, setMeta] = useState<DrawingMeta>({
    filename: drawingId ?? 'Drawing',
    width: 1000,
    height: 1000,
  });

  const [selectedClasses, setSelectedClasses] = useState<string[]>([]);
  const [showBoxes, setShowBoxes] = useState<boolean>(true);
  const [showMasks, setShowMasks] = useState<boolean>(true);
  const [showLabels, setShowLabels] = useState<boolean>(true);
  const [selectedObjectId, setSelectedObjectId] = useState<string | null>(null);
  const [focusRequest, setFocusRequest] = useState<FocusRequest | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState<boolean>(false);
  const [analyzeMessage, setAnalyzeMessage] = useState<string | null>(null);
  const [analyzeError, setAnalyzeError] = useState<string | null>(null);

  const loadDrawingData = useCallback(async () => {
    if (!drawingId) {
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const [objectsRes, countsRes, classesRes] = await Promise.all([
        listDrawingObjects(drawingId),
        getDrawingObjectCounts(drawingId),
        listAnnotationClasses(),
      ]);

      setObjects(objectsRes.items);
      setHasGroundTruth(objectsRes.has_ground_truth);
      setCounts(countsRes);
      setClasses(classesRes);

      if (sampleIdParam) {
        try {
          const sample = await getDatasetSample(sampleIdParam);
          setMeta({
            filename: sample.filename,
            width: sample.width,
            height: sample.height,
            sampleId: sample.sample_id,
          });
          return;
        } catch {
          // Fall through to sample list lookup
        }
      }

      try {
        const detail = await getDrawingDetail(drawingId);
        setMeta({
          filename: detail.filename,
          width: detail.width,
          height: detail.height,
          sourceFormat: detail.source_format,
        });
        return;
      } catch {
        // Fall through to sample list lookup
      }

      try {
        const samplesList = await listDatasetSamples({ limit: 200 });
        const matched = samplesList.items.find(
          (s) => s.drawing_id === drawingId
        );
        if (matched) {
          setMeta({
            filename: matched.filename,
            width: matched.width,
            height: matched.height,
            sampleId: matched.sample_id,
          });
        }
      } catch {
        // Keep default dimensions if sample lookup is unavailable
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [drawingId, sampleIdParam]);

  useEffect(() => {
    void loadDrawingData();
  }, [loadDrawingData]);

  const countByClassMap = useMemo(() => {
    const map = new Map<string, number>();
    if (counts) {
      for (const item of counts.by_class) {
        map.set(item.class_name, item.count);
      }
    }
    return map;
  }, [counts]);

  const filteredObjects = useMemo(() => {
    if (selectedClasses.length === 0) {
      return objects;
    }
    const allowed = new Set(selectedClasses);
    return objects.filter((obj) => allowed.has(obj.current_label));
  }, [objects, selectedClasses]);

  const toggleClassFilter = (className: string) => {
    setSelectedClasses((prev) =>
      prev.includes(className)
        ? prev.filter((c) => c !== className)
        : [...prev, className]
    );
  };

  const handleSelectObject = (obj: DrawingObject) => {
    setSelectedObjectId(obj.id);
    setFocusRequest((prev) => ({
      objectId: obj.id,
      nonce: (prev?.nonce ?? 0) + 1,
    }));
  };

  const selectedObject = useMemo(
    () => objects.find((o) => o.id === selectedObjectId) ?? null,
    [objects, selectedObjectId]
  );

  const handleObjectCorrected = (updatedObj: DrawingObject) => {
    setObjects((prev) =>
      prev.map((item) => (item.id === updatedObj.id ? updatedObj : item))
    );
    if (drawingId) {
      getDrawingObjectCounts(drawingId)
        .then((res) => setCounts(res))
        .catch(() => {
          // Non-blocking
        });
    }
  };

  const handleAnalyzeWithGemini = async () => {
    if (!drawingId) {
      return;
    }
    setAnalyzing(true);
    setAnalyzeError(null);
    setAnalyzeMessage(null);
    try {
      const res = await analyzeDrawingObjects(drawingId);
      const [objectsRes, countsRes] = await Promise.all([
        listDrawingObjects(drawingId),
        getDrawingObjectCounts(drawingId),
      ]);
      setObjects(objectsRes.items);
      setHasGroundTruth(objectsRes.has_ground_truth);
      setCounts(countsRes);
      setAnalyzeMessage(
        `Gemini (${res.model}) detected ${res.predicted_count} predicted object(s).`
      );
    } catch (err) {
      setAnalyzeError(extractApiErrorMessage(err));
    } finally {
      setAnalyzing(false);
    }
  };

  if (!drawingId) {
    return (
      <EmptyState
        title="No drawing selected"
        description="Select a drawing from the FloorPlanCAD Dataset Browser."
      />
    );
  }

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="h-8 w-64 animate-pulse rounded bg-slate-200" />
        <div className="h-[540px] animate-pulse rounded-lg bg-slate-200" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-4">
        <ErrorBanner
          title="Unable to load drawing"
          message={error}
          onRetry={() => void loadDrawingData()}
        />
      </div>
    );
  }

  const imageUrl = getDrawingImageUrl(drawingId);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl font-bold text-slate-900">{meta.filename}</h1>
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
            {meta.sampleId && (
              <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-700">
                {meta.sampleId}
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-600">
            {meta.width} × {meta.height} px • {filteredObjects.length} of{' '}
            {objects.length} objects shown
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={analyzing}
            onClick={() => void handleAnalyzeWithGemini()}
            className="rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {analyzing ? 'Analyzing with Gemini…' : 'Analyze Objects (Gemini)'}
          </button>
          <Link
            to={`/drawings/${drawingId}/analysis${
              meta.sampleId
                ? `?sampleId=${encodeURIComponent(meta.sampleId)}`
                : ''
            }`}
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Object Analysis
          </Link>
          <Link
            to="/dataset"
            className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Back to Dataset
          </Link>
        </div>
      </div>

      {analyzeMessage && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
          {analyzeMessage}
        </div>
      )}

      {analyzeError && (
        <ErrorBanner
          title="Gemini object analysis failed"
          message={analyzeError}
        />
      )}

      {!hasGroundTruth && (
        <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
          This drawing has no supplied ground-truth annotations and is not
          treated as a FloorPlanCAD dataset sample.
        </div>
      )}

      {/* OverlayToolbar */}
      <div
        role="toolbar"
        aria-label="Overlay controls"
        className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white px-4 py-2.5 shadow-sm"
      >
        <div className="flex flex-wrap items-center gap-4 text-sm">
          <label className="inline-flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              checked={showBoxes}
              onChange={(e) => setShowBoxes(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-indigo-600"
            />
            <span className="text-slate-800">Bounding Boxes</span>
          </label>
          <label className="inline-flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              checked={showMasks}
              onChange={(e) => setShowMasks(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-indigo-600"
            />
            <span className="text-slate-800">Segmentation Masks</span>
          </label>
          <label className="inline-flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              checked={showLabels}
              onChange={(e) => setShowLabels(e.target.checked)}
              className="h-4 w-4 rounded border-slate-300 text-indigo-600"
            />
            <span className="text-slate-800">Class Labels</span>
          </label>
        </div>

        <div className="text-xs text-slate-500">
          {selectedClasses.length > 0
            ? `Filtering ${selectedClasses.length} class(es)`
            : 'Showing all 30 FloorPlanCAD classes'}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* ClassFilterSidebar */}
        <aside
          aria-label="Class filter sidebar"
          className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm lg:col-span-3"
        >
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              30 Classes ({counts?.total ?? objects.length})
            </h2>
            {selectedClasses.length > 0 && (
              <button
                type="button"
                onClick={() => setSelectedClasses([])}
                className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
              >
                Clear
              </button>
            )}
          </div>

          <div className="mt-3 max-h-[500px] space-y-1 overflow-y-auto pr-1">
            {classes.map((cls) => {
              const count = countByClassMap.get(cls.name) ?? 0;
              const isActive = selectedClasses.includes(cls.name);
              return (
                <button
                  key={cls.id}
                  type="button"
                  onClick={() => toggleClassFilter(cls.name)}
                  className={`flex w-full items-center justify-between rounded px-2 py-1.5 text-left text-xs transition-colors ${
                    isActive
                      ? 'bg-indigo-50 font-semibold text-indigo-800 ring-1 ring-indigo-300'
                      : 'text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  <span className="flex items-center gap-2 truncate">
                    <span
                      className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm"
                      style={{ backgroundColor: cls.display_color }}
                    />
                    <span className="truncate">{cls.name}</span>
                  </span>
                  <span className="ml-2 rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700">
                    {count}
                  </span>
                </button>
              );
            })}
          </div>
        </aside>

        {/* Interactive DrawingCanvas */}
        <div className="lg:col-span-6">
          {meta.sourceFormat === 'step' ? <StepViewer drawingId={drawingId} /> : <DrawingCanvas
            imageUrl={imageUrl}
            imageWidth={meta.width}
            imageHeight={meta.height}
            objects={filteredObjects}
            showBoxes={showBoxes}
            showMasks={showMasks}
            showLabels={showLabels}
            selectedObjectId={selectedObjectId}
            onSelectObject={handleSelectObject}
            focusRequest={focusRequest}
          />}
        </div>

        {/* ObjectInspectorPanel */}
        <aside
          aria-label="Object inspector panel"
          className="space-y-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm lg:col-span-3"
        >
          {selectedObject && (
            <AnnotationEditForm
              object={selectedObject}
              classes={classes}
              onCorrected={(updated) => handleObjectCorrected(updated)}
              onClose={() => setSelectedObjectId(null)}
            />
          )}

          <div>
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">
                Objects ({filteredObjects.length})
              </h2>
              <Link
                to="/corrections"
                className="text-xs font-medium text-indigo-600 hover:text-indigo-700"
              >
                Audit History
              </Link>
            </div>
            <p className="mt-0.5 text-xs text-slate-500">
              Click an object to pan, highlight, and correct its label.
            </p>
          </div>

          <div className="max-h-[420px] space-y-2 overflow-y-auto pr-1">
            {filteredObjects.length === 0 ? (
              <p className="py-6 text-center text-xs text-slate-500">
                No objects match the current filter.
              </p>
            ) : (
              filteredObjects.map((obj) => {
                const isSelected = obj.id === selectedObjectId;
                return (
                  <button
                    key={obj.id}
                    type="button"
                    onClick={() => handleSelectObject(obj)}
                    className={`w-full rounded-md border p-2.5 text-left text-xs transition-colors ${
                      isSelected
                        ? 'border-indigo-400 bg-indigo-50/60'
                        : 'border-slate-200 hover:border-slate-300 hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 font-semibold text-slate-900">
                        <span
                          className="inline-block h-2.5 w-2.5 rounded-sm"
                          style={{ backgroundColor: obj.display_color }}
                        />
                        {obj.current_label}
                      </span>
                      <StatusBadge
                        status={
                          obj.annotation_source === 'ground_truth'
                            ? 'ground_truth'
                            : 'neutral'
                        }
                        label={
                          obj.annotation_source === 'ground_truth'
                            ? 'GT'
                            : 'Pred'
                        }
                      />
                    </div>
                    <div className="mt-1.5 space-y-0.5 font-mono text-[11px] text-slate-600">
                      <div>
                        px: ({obj.pixel_bbox.x}, {obj.pixel_bbox.y}){' '}
                        {obj.pixel_bbox.width}×{obj.pixel_bbox.height}
                      </div>
                      <div>
                        norm: [{obj.bbox_x.toFixed(3)}, {obj.bbox_y.toFixed(3)},{' '}
                        {obj.bbox_w.toFixed(3)}, {obj.bbox_h.toFixed(3)}]
                      </div>
                    </div>
                    {obj.is_corrected && (
                      <div className="mt-1 text-[11px] text-amber-700">
                        Corrected from {obj.original_label}
                      </div>
                    )}
                  </button>
                );
              })
            )}
          </div>
        </aside>
      </div>
    </div>
  );
};
