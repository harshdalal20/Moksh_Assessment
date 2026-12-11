import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { DrawingCanvas, FocusRequest } from '../components/DrawingCanvas';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { StatusBadge } from '../components/StatusBadge';
import { RevisionAiSummary, summarizeComparison } from '../services/aiService';
import { extractApiErrorMessage } from '../services/api';
import {
  getDrawingDetail,
  getDrawingImageUrl,
  listDrawingObjects,
  listDrawings,
} from '../services/drawingService';
import {
  compareRevisions,
  createRevisionPair,
  getComparisonOverlayUrl,
  listRevisionPairs,
} from '../services/revisionService';
import { Drawing, DrawingDetail, DrawingObject } from '../types/drawing';
import {
  RevisionComparisonReport,
  RevisionDiffItem,
  RevisionPairSummary,
} from '../types/revision';

export const RevisionComparisonPage: React.FC = () => {
  const [pairs, setPairs] = useState<RevisionPairSummary[]>([]);
  const [selectedPairKey, setSelectedPairKey] = useState<string>('');
  const [loadingPairs, setLoadingPairs] = useState<boolean>(true);
  const [pairsError, setPairsError] = useState<string | null>(null);

  const [availableDrawings, setAvailableDrawings] = useState<Drawing[]>([]);
  const [selectedDrawingAId, setSelectedDrawingAId] = useState<string>('');
  const [selectedDrawingBId, setSelectedDrawingBId] = useState<string>('');
  const [creatingPair, setCreatingPair] = useState<boolean>(false);

  const [revADetail, setRevADetail] = useState<DrawingDetail | null>(null);
  const [revBDetail, setRevBDetail] = useState<DrawingDetail | null>(null);
  const [revAObjects, setRevAObjects] = useState<DrawingObject[]>([]);
  const [revBObjects, setRevBObjects] = useState<DrawingObject[]>([]);

  const [comparing, setComparing] = useState<boolean>(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [report, setReport] = useState<RevisionComparisonReport | null>(null);
  const [showOverlay, setShowOverlay] = useState<boolean>(true);
  const [summarizing, setSummarizing] = useState<boolean>(false);
  const [aiSummary, setAiSummary] = useState<RevisionAiSummary | null>(null);
  const [aiSummaryError, setAiSummaryError] = useState<string | null>(null);

  const [selectedDiffId, setSelectedDiffId] = useState<string | null>(null);
  const [selectedObjAId, setSelectedObjAId] = useState<string | null>(null);
  const [selectedObjBId, setSelectedObjBId] = useState<string | null>(null);
  const [focusA, setFocusA] = useState<FocusRequest | null>(null);
  const [focusB, setFocusB] = useState<FocusRequest | null>(null);

  const loadPairs = useCallback(async () => {
    setLoadingPairs(true);
    setPairsError(null);
    try {
      const [items, drawingsRes] = await Promise.all([
        listRevisionPairs(),
        listDrawings({ status: 'completed', limit: 100 }).catch(() => ({
          items: [] as Drawing[],
          total: 0,
        })),
      ]);
      setPairs(items);
      if (items.length > 0) {
        setSelectedPairKey((prev) =>
          prev && items.some((p) => p.pair_key === prev)
            ? prev
            : items[0].pair_key
        );
      }

      const drawings = drawingsRes.items;
      setAvailableDrawings(drawings);
      if (drawings.length >= 2) {
        setSelectedDrawingAId((prev) =>
          prev && drawings.some((d) => d.id === prev) ? prev : drawings[0].id
        );
        setSelectedDrawingBId((prev) =>
          prev && drawings.some((d) => d.id === prev) ? prev : drawings[1].id
        );
      } else if (drawings.length === 1) {
        setSelectedDrawingAId(drawings[0].id);
        setSelectedDrawingBId('');
      }
    } catch (err) {
      setPairsError(extractApiErrorMessage(err));
    } finally {
      setLoadingPairs(false);
    }
  }, []);

  useEffect(() => {
    void loadPairs();
  }, [loadPairs]);

  const activePair =
    pairs.find((p) => p.pair_key === selectedPairKey) ?? null;

  useEffect(() => {
    if (!activePair) {
      return;
    }
    let cancelled = false;
    setReport((prev) => (prev?.pair_key === activePair.pair_key ? prev : null));
    setCompareError(null);
    setSelectedDiffId(null);

    Promise.all([
      getDrawingDetail(activePair.revision_a.drawing_id),
      getDrawingDetail(activePair.revision_b.drawing_id),
      listDrawingObjects(activePair.revision_a.drawing_id),
      listDrawingObjects(activePair.revision_b.drawing_id),
    ])
      .then(([detA, detB, objsA, objsB]) => {
        if (cancelled) {
          return;
        }
        setRevADetail(detA);
        setRevBDetail(detB);
        setRevAObjects(objsA.items);
        setRevBObjects(objsB.items);
      })
      .catch(() => {
        // Non-blocking: canvases can still render with fallback dimensions
      });

    return () => {
      cancelled = true;
    };
  }, [activePair]);

  const handleRunComparison = async () => {
    if (!activePair) {
      return;
    }
    setComparing(true);
    setCompareError(null);
    setAiSummary(null);
    setAiSummaryError(null);
    try {
      const res = await compareRevisions({
        revision_a_id: activePair.revision_a.id,
        revision_b_id: activePair.revision_b.id,
      });
      setReport(res);
      setShowOverlay(true);
    } catch (err) {
      setCompareError(extractApiErrorMessage(err));
    } finally {
      setComparing(false);
    }
  };

  const handleCompareSelectedDrawings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedDrawingAId || !selectedDrawingBId) {
      return;
    }
    if (selectedDrawingAId === selectedDrawingBId) {
      setCompareError('Please select two distinct drawings to compare.');
      return;
    }

    setCreatingPair(true);
    setComparing(true);
    setCompareError(null);
    setAiSummary(null);
    setAiSummaryError(null);
    try {
      let targetPair = pairs.find(
        (p) =>
          p.revision_a.drawing_id === selectedDrawingAId &&
          p.revision_b.drawing_id === selectedDrawingBId
      );

      if (!targetPair) {
        const pairKey = `custom_${selectedDrawingAId.slice(0, 8)}_${selectedDrawingBId.slice(0, 8)}_${Date.now()}`;
        targetPair = await createRevisionPair({
          pair_key: pairKey,
          revision_a_drawing_id: selectedDrawingAId,
          revision_b_drawing_id: selectedDrawingBId,
          notes: 'Created from Revision Comparison drawing selector',
        });
        setPairs((prev) => [targetPair!, ...prev]);
      }

      setSelectedPairKey(targetPair.pair_key);

      const res = await compareRevisions({
        revision_a_id: targetPair.revision_a.id,
        revision_b_id: targetPair.revision_b.id,
      });
      setReport(res);
      setShowOverlay(true);
    } catch (err) {
      setCompareError(extractApiErrorMessage(err));
    } finally {
      setCreatingPair(false);
      setComparing(false);
    }
  };

  const handleSummarizeWithGemini = async () => {
    if (!report) {
      return;
    }
    setSummarizing(true);
    setAiSummaryError(null);
    try {
      const res = await summarizeComparison(report.comparison_id);
      setAiSummary(res);
    } catch (err) {
      setAiSummaryError(extractApiErrorMessage(err));
    } finally {
      setSummarizing(false);
    }
  };

  const handleSelectDiffRow = (diff: RevisionDiffItem) => {
    setSelectedDiffId(diff.id);
    if (diff.source_object_a_id) {
      setSelectedObjAId(diff.source_object_a_id);
      setFocusA((prev) => ({
        objectId: diff.source_object_a_id!,
        nonce: (prev?.nonce ?? 0) + 1,
      }));
    } else {
      setSelectedObjAId(null);
    }

    if (diff.source_object_b_id) {
      setSelectedObjBId(diff.source_object_b_id);
      setFocusB((prev) => ({
        objectId: diff.source_object_b_id!,
        nonce: (prev?.nonce ?? 0) + 1,
      }));
    } else {
      setSelectedObjBId(null);
    }
  };

  if (loadingPairs) {
    return (
      <div className="space-y-4" aria-busy="true">
        <div className="h-8 w-64 animate-pulse rounded bg-slate-200" />
        <div className="h-64 animate-pulse rounded-lg bg-slate-200" />
      </div>
    );
  }

  if (pairsError) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-slate-900">
          Drawings Comparison
        </h1>
        <ErrorBanner
          title="Unable to load synthetic revision pairs"
          message={pairsError}
          onRetry={() => void loadPairs()}
        />
      </div>
    );
  }

  const widthA = revADetail?.width ?? 1000;
  const heightA = revADetail?.height ?? 800;
  const widthB = revBDetail?.width ?? 1000;
  const heightB = revBDetail?.height ?? 800;

  return (
    <div className="space-y-6">
      {/* Compare Any Two Drawings */}
      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold text-slate-900">
          Compare Any Two Drawings
        </h2>
        <p className="mt-0.5 text-xs text-slate-600">
          Pick any two drawings from your ingested dataset or uploads to create
          a comparison pair and inspect differences.
        </p>

        {availableDrawings.length < 2 ? (
          <div className="mt-3 rounded-md border border-slate-200 bg-slate-50 p-3 text-sm text-slate-700">
            You need at least 2 completed drawings to compare.{' '}
            <Link
              to="/dataset"
              className="font-medium text-indigo-600 hover:text-indigo-700"
            >
              Ingest dataset samples or upload drawings
            </Link>
            .
          </div>
        ) : (
          <form
            onSubmit={(e) => void handleCompareSelectedDrawings(e)}
            className="mt-3 flex flex-wrap items-end gap-4"
          >
            <div className="min-w-[220px] flex-1">
              <label
                htmlFor="compare-drawing-a"
                className="block text-xs font-medium text-slate-700"
              >
                Drawing A (Baseline)
              </label>
              <select
                id="compare-drawing-a"
                value={selectedDrawingAId}
                onChange={(e) => setSelectedDrawingAId(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none"
              >
                {availableDrawings.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.filename} ({d.source_type}, {d.width}×{d.height})
                  </option>
                ))}
              </select>
            </div>

            <div className="min-w-[220px] flex-1">
              <label
                htmlFor="compare-drawing-b"
                className="block text-xs font-medium text-slate-700"
              >
                Drawing B (Modified)
              </label>
              <select
                id="compare-drawing-b"
                value={selectedDrawingBId}
                onChange={(e) => setSelectedDrawingBId(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none"
              >
                {availableDrawings.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.filename} ({d.source_type}, {d.width}×{d.height})
                  </option>
                ))}
              </select>
            </div>

            <button
              type="submit"
              disabled={
                creatingPair ||
                comparing ||
                !selectedDrawingAId ||
                !selectedDrawingBId ||
                selectedDrawingAId === selectedDrawingBId
              }
              className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {creatingPair || comparing
                ? 'Comparing…'
                : 'Compare Selected Drawings'}
            </button>
          </form>
        )}

        {selectedDrawingAId &&
          selectedDrawingBId &&
          selectedDrawingAId === selectedDrawingBId && (
            <p className="mt-2 text-xs text-amber-700">
              Drawing A and Drawing B must be different drawings.
            </p>
          )}
      </section>

      {/* Pair Selector & Controls */}
      {!activePair ? (
        <EmptyState
          title="No synthetic revision pairs registered"
          description="Select two drawings above and click 'Compare Selected Drawings' to run IoU and OpenCV difference comparison."
        />
      ) : (
        <>
          <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div className="flex flex-wrap items-end gap-4">
                <div>
                  <label
                    htmlFor="revision-pair-select"
                    className="block text-xs font-medium text-slate-700"
                  >
                    Saved Revision Pair
                  </label>
                  <select
                    id="revision-pair-select"
                    value={selectedPairKey}
                    onChange={(e) => setSelectedPairKey(e.target.value)}
                    className="mt-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none"
                  >
                    {pairs.map((pair) => (
                      <option key={pair.pair_key} value={pair.pair_key}>
                        {pair.pair_key}
                      </option>
                    ))}
                  </select>
                </div>

                <button
                  type="button"
                  disabled={comparing}
                  onClick={() => void handleRunComparison()}
                  className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {comparing ? 'Comparing…' : 'Compare Revisions'}
                </button>

                {report &&
                  (report.diffs.length > 0 ||
                    (report.metadata_diffs?.total_metadata_changes ?? 0) > 0) && (
                    <button
                      type="button"
                      disabled={summarizing}
                      onClick={() => void handleSummarizeWithGemini()}
                      className="rounded-md border border-indigo-300 bg-indigo-50 px-4 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {summarizing ? 'Summarizing…' : 'Explain Changes (Gemini)'}
                    </button>
                  )}
              </div>

              <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-slate-800">
                <input
                  type="checkbox"
                  checked={showOverlay}
                  onChange={(e) => setShowOverlay(e.target.checked)}
                  className="h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
                <span>Difference Overlay</span>
              </label>
            </div>

            {activePair.manifest_path && (
              <p className="mt-3 text-xs text-slate-500">
                Change manifest:{' '}
                <span className="font-mono">{activePair.manifest_path}</span>
              </p>
            )}

            {compareError && (
              <ErrorBanner
                className="mt-4"
                title="Revision comparison failed"
                message={compareError}
              />
            )}

            {aiSummaryError && (
              <ErrorBanner
                className="mt-4"
                title="Gemini revision summary failed"
                message={aiSummaryError}
              />
            )}
          </section>

      {aiSummary && (
        <section
          aria-label="Gemini AI revision summary"
          className="rounded-lg border border-indigo-200 bg-indigo-50/60 p-5 shadow-sm"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-indigo-950">
              Gemini AI Change Summary
            </h2>
            <span className="rounded bg-indigo-100 px-2 py-0.5 font-mono text-xs text-indigo-800">
              {aiSummary.model}
            </span>
          </div>
          <p className="mt-2 text-sm text-slate-800">{aiSummary.summary}</p>
          {aiSummary.highlights.length > 0 && (
            <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-slate-700">
              {aiSummary.highlights.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          )}
          {aiSummary.engineering_impact && (
            <p className="mt-3 text-xs font-medium text-indigo-900">
              Engineering impact: {aiSummary.engineering_impact}
            </p>
          )}
        </section>
      )}

      {/* Summary Cards */}
      {report && (
        <section
          aria-label="Comparison summary"
          className="grid grid-cols-2 gap-4 sm:grid-cols-4"
        >
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4">
            <p className="text-xs font-medium uppercase text-emerald-800">
              Added
            </p>
            <p className="mt-1 text-2xl font-bold text-emerald-900">
              {report.summary.added}
            </p>
          </div>
          <div className="rounded-lg border border-red-200 bg-red-50 p-4">
            <p className="text-xs font-medium uppercase text-red-800">
              Removed
            </p>
            <p className="mt-1 text-2xl font-bold text-red-900">
              {report.summary.removed}
            </p>
          </div>
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-4">
            <p className="text-xs font-medium uppercase text-amber-800">
              Moved
            </p>
            <p className="mt-1 text-2xl font-bold text-amber-900">
              {report.summary.moved}
            </p>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-4">
            <p className="text-xs font-medium uppercase text-slate-600">
              Pixel Regions
            </p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {report.summary.modified_region}
            </p>
          </div>
        </section>
      )}

      {/* Side-by-Side Viewers */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              Revision A (Baseline)
            </h2>
            <StatusBadge status="synthetic" label="Synthetic Rev A" />
          </div>
          <DrawingCanvas
            imageUrl={getDrawingImageUrl(activePair.revision_a.drawing_id)}
            imageWidth={widthA}
            imageHeight={heightA}
            objects={revAObjects}
            selectedObjectId={selectedObjAId}
            focusRequest={focusA}
          />
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              Revision B (Modified)
            </h2>
            <StatusBadge status="synthetic" label="Synthetic Rev B" />
          </div>
          <DrawingCanvas
            imageUrl={getDrawingImageUrl(activePair.revision_b.drawing_id)}
            imageWidth={widthB}
            imageHeight={heightB}
            objects={revBObjects}
            selectedObjectId={selectedObjBId}
            focusRequest={focusB}
            overlayImageUrl={
              report ? getComparisonOverlayUrl(report.comparison_id) : null
            }
            showOverlayImage={Boolean(report && showOverlay)}
          />
        </div>
      </section>

      {/* Clickable Diff Table */}
      {report && (
        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">
            Detected Changes ({report.diffs.length})
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Click a change row to pan and highlight its location on the drawing.
          </p>

          <div className="mt-4 overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead>
                <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                  <th className="py-2 pr-4">Change Type</th>
                  <th className="py-2 pr-4">Class</th>
                  <th className="py-2 pr-4">IoU</th>
                  <th className="py-2 pr-4">Displacement</th>
                  <th className="py-2">Normalized Box</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {report.diffs.map((diff) => {
                  const isSelected = diff.id === selectedDiffId;
                  return (
                    <tr
                      key={diff.id}
                      onClick={() => handleSelectDiffRow(diff)}
                      className={`cursor-pointer transition-colors ${
                        isSelected ? 'bg-indigo-50' : 'hover:bg-slate-50'
                      }`}
                    >
                      <td className="py-2.5 pr-4">
                        <StatusBadge status={diff.change_type} />
                      </td>
                      <td className="py-2.5 pr-4 font-medium text-slate-900">
                        {diff.object_class}
                      </td>
                      <td className="py-2.5 pr-4 font-mono text-xs text-slate-700">
                        {diff.iou_score !== null
                          ? diff.iou_score.toFixed(3)
                          : '—'}
                      </td>
                      <td className="py-2.5 pr-4 font-mono text-xs text-slate-700">
                        {diff.displacement_px !== null
                          ? `${diff.displacement_px.toFixed(1)} px`
                          : '—'}
                      </td>
                      <td className="py-2.5 font-mono text-xs text-slate-600">
                        [{diff.bbox_x.toFixed(3)}, {diff.bbox_y.toFixed(3)},{' '}
                        {diff.bbox_w.toFixed(3)}, {diff.bbox_h.toFixed(3)}]
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Metadata, Title Block & BOM Changes */}
      {report?.metadata_diffs &&
        report.metadata_diffs.total_metadata_changes > 0 && (
          <section
            aria-label="Metadata and BOM diffs"
            className="space-y-4 rounded-lg border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h2 className="text-base font-semibold text-slate-900">
              Metadata, Title Block &amp; BOM Changes (
              {report.metadata_diffs.total_metadata_changes})
            </h2>

            {report.metadata_diffs.title_block_diffs.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Title Block Changes
                </h3>
                <div className="mt-2 overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead>
                      <tr className="text-left text-slate-500">
                        <th className="py-1.5 pr-4">Field</th>
                        <th className="py-1.5 pr-4">Revision A</th>
                        <th className="py-1.5">Revision B</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {report.metadata_diffs.title_block_diffs.map((tb) => (
                        <tr key={tb.field}>
                          <td className="py-1.5 pr-4 font-medium capitalize text-slate-900">
                            {tb.field.replace(/_/g, ' ')}
                          </td>
                          <td className="py-1.5 pr-4 text-red-700">
                            {tb.old_value ?? '—'}
                          </td>
                          <td className="py-1.5 text-emerald-700">
                            {tb.new_value ?? '—'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {report.metadata_diffs.bom_diffs.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Bill of Materials Changes
                </h3>
                <div className="mt-2 overflow-x-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead>
                      <tr className="text-left text-slate-500">
                        <th className="py-1.5 pr-4">Change</th>
                        <th className="py-1.5 pr-4">Part Number</th>
                        <th className="py-1.5">Details</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {report.metadata_diffs.bom_diffs.map((bom, idx) => (
                        <tr key={`${bom.part_number}-${idx}`}>
                          <td className="py-1.5 pr-4">
                            <StatusBadge status={bom.change_type} />
                          </td>
                          <td className="py-1.5 pr-4 font-mono font-medium text-slate-900">
                            {bom.part_number}
                          </td>
                          <td className="py-1.5 text-slate-700">
                            {bom.changes.join('; ')}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {report.metadata_diffs.annotation_diffs.length > 0 && (
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Dimension &amp; GD&amp;T Changes
                </h3>
                <ul className="mt-2 space-y-1 text-xs text-slate-700">
                  {report.metadata_diffs.annotation_diffs.map((ann, idx) => (
                    <li key={idx} className="flex items-center gap-2">
                      <StatusBadge status={ann.change_type} />
                      <span className="font-mono uppercase text-slate-500">
                        [{ann.annotation_type}]
                      </span>
                      <span>
                        {ann.old_text ?? '—'} → {ann.new_text ?? '—'}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        )}
        </>
      )}
    </div>
  );
};
