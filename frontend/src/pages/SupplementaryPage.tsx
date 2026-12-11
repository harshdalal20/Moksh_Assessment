import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { DrawingCanvas, FocusRequest } from '../components/DrawingCanvas';
import { StepViewer } from '../components/StepViewer';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { StatusBadge } from '../components/StatusBadge';
import { extractApiErrorMessage } from '../services/api';
import {
  getDrawingDetail,
  getDrawingImageUrl,
  getDrawingSheets,
  listDrawings,
} from '../services/drawingService';
import {
  BomItem,
  ExtractionMode,
  extractSupplementaryAsync,
  extractSupplementaryWithOcr,
  getJobStatus,
  getSupplementaryDrawingDetail,
  listSupplementaryDrawings,
  SupplementaryAnnotation,
  SupplementaryDrawingDetailResponse,
  SupplementaryDrawingSummary,
  TitleBlock,
  updateBomItem,
  updateSupplementaryAnnotation,
  updateTitleBlock,
} from '../services/supplementaryService';
import { retryJob } from '../services/uploadService';
import { Drawing, DrawingDetail, DrawingObject, ProcessingJob } from '../types/drawing';

const ANNOTATION_COLORS: Record<'dimension' | 'gdt' | 'note', string> = {
  dimension: '#0284C7',
  gdt: '#9333EA',
  note: '#0D9488',
};

export const SupplementaryPage: React.FC = () => {
  const [summaries, setSummaries] = useState<SupplementaryDrawingSummary[]>([]);
  const [availableDrawings, setAvailableDrawings] = useState<Drawing[]>([]);
  const [sheets, setSheets] = useState<DrawingDetail[]>([]);
  const [selectedId, setSelectedId] = useState<string>('');
  const selectedIdRef = useRef<string>('');
  selectedIdRef.current = selectedId;
  const [extractionMode, setExtractionMode] = useState<ExtractionMode>('auto');

  const [showTitleBlockOverlay, setShowTitleBlockOverlay] = useState<boolean>(true);
  const [showBomOverlay, setShowBomOverlay] = useState<boolean>(true);
  const [showAnnotationOverlay, setShowAnnotationOverlay] = useState<boolean>(true);

  const [selectedOverlayId, setSelectedOverlayId] = useState<string | null>(null);
  const [focusReq, setFocusReq] = useState<FocusRequest | null>(null);

  const [detail, setDetail] =
    useState<SupplementaryDrawingDetailResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [extracting, setExtracting] = useState<boolean>(false);
  const [asyncJob, setAsyncJob] = useState<ProcessingJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [auditMessage, setAuditMessage] = useState<string | null>(null);

  // Inline editing state for Title Block, BOM rows, and Annotations
  const [editingTb, setEditingTb] = useState<boolean>(false);
  const [tbForm, setTbForm] = useState<Partial<TitleBlock>>({});
  const [editingBomId, setEditingBomId] = useState<string | null>(null);
  const [bomForm, setBomForm] = useState<Partial<BomItem>>({});
  const [editingAnnId, setEditingAnnId] = useState<string | null>(null);
  const [annForm, setAnnForm] = useState<Partial<SupplementaryAnnotation>>({});
  const [savingEdit, setSavingEdit] = useState<boolean>(false);

  const loadDrawingDetails = useCallback(async (id: string) => {
    setEditingTb(false);
    setEditingBomId(null);
    setEditingAnnId(null);
    try {
      const [det, sheetList] = await Promise.all([
        getSupplementaryDrawingDetail(id),
        getDrawingSheets(id).catch(() => [] as DrawingDetail[]),
      ]);
      setDetail(det);
      setSheets(sheetList);
    } catch {
      const [drawing, sheetList] = await Promise.all([
        getDrawingDetail(id),
        getDrawingSheets(id).catch(() => [] as DrawingDetail[]),
      ]);
      setSheets(sheetList);
      setDetail({
        drawing,
        attribution:
          drawing.source_type === 'user_upload'
            ? `${(drawing.source_format ?? 'image').toUpperCase()} Upload — Click "Extract Details" to run hybrid extraction`
            : `${drawing.source_type} — Click "Extract Details" to populate fields`,
        title_block: null,
        bom_items: [],
        annotations: [],
      });
    }
  }, []);

  const loadData = useCallback(
    async (overrideSelectedId?: string) => {
      setLoading(true);
      setError(null);
      try {
        const [suppList, drawingsRes] = await Promise.all([
          listSupplementaryDrawings(),
          listDrawings({ status: 'completed', limit: 100 }).catch(() => ({
            items: [] as Drawing[],
            total: 0,
          })),
        ]);
        setSummaries(suppList);
        setAvailableDrawings(drawingsRes.items);

        const targetId = overrideSelectedId || selectedIdRef.current;
        const candidateId =
          targetId &&
          (suppList.some((s) => s.id === targetId) ||
            drawingsRes.items.some((d) => d.id === targetId))
            ? targetId
            : suppList[0]?.id ?? drawingsRes.items[0]?.id ?? '';

        if (candidateId) {
          setSelectedId(candidateId);
          await loadDrawingDetails(candidateId);
        } else {
          setDetail(null);
        }
      } catch (err) {
        setError(extractApiErrorMessage(err));
      } finally {
        setLoading(false);
      }
    },
    [loadDrawingDetails]
  );

  useEffect(() => {
    void loadData();
  }, [loadData]);

  // Poll async extraction job until completed or failed
  useEffect(() => {
    if (!asyncJob || (asyncJob.status !== 'pending' && asyncJob.status !== 'processing')) {
      return;
    }
    const timer = window.setInterval(() => {
      void getJobStatus(asyncJob.id)
        .then((updated) => {
          setAsyncJob(updated);
          if (updated.status === 'completed' && selectedId) {
            void loadDrawingDetails(selectedId);
          }
        })
        .catch(() => {
          // Transient polling error ignored
        });
    }, 1200);
    return () => window.clearInterval(timer);
  }, [asyncJob, loadDrawingDetails, selectedId]);

  const handleSelectDrawing = async (id: string) => {
    setSelectedId(id);
    setAsyncJob(null);
    setAuditMessage(null);
    setError(null);
    try {
      await loadDrawingDetails(id);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleRunSyncExtract = async (drawingId: string) => {
    if (!drawingId) {
      return;
    }
    setExtracting(true);
    setError(null);
    setAuditMessage(null);
    try {
      const extracted = await extractSupplementaryWithOcr(drawingId, extractionMode);
      setSelectedId(drawingId);
      setSelectedOverlayId(null);
      setDetail(extracted);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setExtracting(false);
    }
  };

  const handleRunAsyncExtract = async (drawingId: string) => {
    if (!drawingId) {
      return;
    }
    setError(null);
    setAuditMessage(null);
    try {
      const job = await extractSupplementaryAsync(drawingId, extractionMode);
      setAsyncJob(job);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleRetryAsyncJob = async () => {
    if (!asyncJob) {
      return;
    }
    try {
      const retried = await retryJob(asyncJob.id);
      setAsyncJob(retried);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const focusOverlayBox = (overlayId: string) => {
    setSelectedOverlayId(overlayId);
    setFocusReq((prev) => ({
      objectId: overlayId,
      nonce: (prev?.nonce ?? 0) + 1,
    }));
  };

  const handleSaveTitleBlock = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail) {
      return;
    }
    setSavingEdit(true);
    setError(null);
    try {
      const updated = await updateTitleBlock(detail.drawing.id, {
        drawing_number: tbForm.drawing_number,
        title: tbForm.title,
        revision: tbForm.revision,
        author: tbForm.author ?? null,
        date: tbForm.date ?? null,
        scale: tbForm.scale ?? null,
        units: tbForm.units ?? null,
        material: tbForm.material ?? null,
        notes: 'Manual engineer override from Drawing Details',
      });
      setDetail({ ...detail, title_block: updated });
      setEditingTb(false);
      setAuditMessage('Title Block override saved and recorded in Audit History.');
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSavingEdit(false);
    }
  };

  const handleSaveBomItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail || !editingBomId) {
      return;
    }
    setSavingEdit(true);
    setError(null);
    try {
      const updated = await updateBomItem(editingBomId, {
        part_number: bomForm.part_number,
        description: bomForm.description,
        quantity: Number(bomForm.quantity),
        material: bomForm.material ?? null,
        assembly_level: Number(bomForm.assembly_level ?? 0),
        notes: 'Manual BOM override from Drawing Details',
      });
      setDetail({
        ...detail,
        bom_items: detail.bom_items.map((b) => (b.id === updated.id ? updated : b)),
      });
      setEditingBomId(null);
      setAuditMessage(`BOM item ${updated.part_number} override saved in Audit History.`);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSavingEdit(false);
    }
  };

  const handleSaveAnnotation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!detail || !editingAnnId) {
      return;
    }
    setSavingEdit(true);
    setError(null);
    try {
      const updated = await updateSupplementaryAnnotation(editingAnnId, {
        annotation_type: annForm.annotation_type,
        text: annForm.text,
        notes: 'Manual GD&T / annotation override from Drawing Details',
      });
      setDetail({
        ...detail,
        annotations: detail.annotations.map((a) => (a.id === updated.id ? updated : a)),
      });
      setEditingAnnId(null);
      setAuditMessage('Dimension / GD&T override saved in Audit History.');
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSavingEdit(false);
    }
  };

  const canvasOverlayObjects: DrawingObject[] = useMemo(() => {
    if (!detail) {
      return [];
    }
    const w = detail.drawing.width || 1000;
    const h = detail.drawing.height || 800;
    const overlays: DrawingObject[] = [];

    if (
      showTitleBlockOverlay &&
      detail.title_block &&
      detail.title_block.bbox_x != null &&
      detail.title_block.bbox_y != null &&
      detail.title_block.bbox_w &&
      detail.title_block.bbox_h
    ) {
      const tb = detail.title_block;
      overlays.push({
        id: `tb-${tb.id}`,
        drawing_id: detail.drawing.id,
        class_id: 0,
        original_label: 'title_block',
        current_label: `Title Block: ${tb.drawing_number}`,
        category_group: 'supplementary',
        is_stuff: false,
        display_color: '#7C3AED',
        annotation_source: 'prediction',
        source_sample_id: null,
        bbox_x: tb.bbox_x!,
        bbox_y: tb.bbox_y!,
        bbox_w: tb.bbox_w!,
        bbox_h: tb.bbox_h!,
        pixel_bbox: {
          x: Math.round(tb.bbox_x! * w),
          y: Math.round(tb.bbox_y! * h),
          width: Math.max(1, Math.round(tb.bbox_w! * w)),
          height: Math.max(1, Math.round(tb.bbox_h! * h)),
        },
        mask_data: null,
        confidence: null,
        is_corrected: false,
        created_at: detail.drawing.created_at,
      });
    }

    if (showBomOverlay) {
      for (const bom of detail.bom_items) {
        if (
          bom.bbox_x == null ||
          bom.bbox_y == null ||
          !bom.bbox_w ||
          !bom.bbox_h
        ) {
          continue;
        }
        overlays.push({
          id: `bom-${bom.id}`,
          drawing_id: detail.drawing.id,
          class_id: 0,
          original_label: 'bom_item',
          current_label: `BOM #${bom.item_number}: ${bom.part_number}`,
          category_group: 'supplementary',
          is_stuff: false,
          display_color: '#059669',
          annotation_source: 'prediction',
          source_sample_id: null,
          bbox_x: bom.bbox_x,
          bbox_y: bom.bbox_y,
          bbox_w: bom.bbox_w,
          bbox_h: bom.bbox_h,
          pixel_bbox: {
            x: Math.round(bom.bbox_x * w),
            y: Math.round(bom.bbox_y * h),
            width: Math.max(1, Math.round(bom.bbox_w * w)),
            height: Math.max(1, Math.round(bom.bbox_h * h)),
          },
          mask_data: null,
          confidence: null,
          is_corrected: false,
          created_at: detail.drawing.created_at,
        });
      }
    }

    if (showAnnotationOverlay) {
      for (const ann of detail.annotations) {
        overlays.push({
          id: ann.id,
          drawing_id: detail.drawing.id,
          class_id: 0,
          original_label: ann.annotation_type,
          current_label: `${ann.annotation_type}: ${ann.text.slice(0, 28)}`,
          category_group: 'supplementary',
          is_stuff: false,
          display_color: ANNOTATION_COLORS[ann.annotation_type] ?? '#0284C7',
          annotation_source: 'prediction',
          source_sample_id: null,
          bbox_x: ann.bbox_x,
          bbox_y: ann.bbox_y,
          bbox_w: ann.bbox_w,
          bbox_h: ann.bbox_h,
          pixel_bbox: {
            x: Math.round(ann.bbox_x * w),
            y: Math.round(ann.bbox_y * h),
            width: Math.max(1, Math.round(ann.bbox_w * w)),
            height: Math.max(1, Math.round(ann.bbox_h * h)),
          },
          mask_data: null,
          confidence: null,
          is_corrected: false,
          created_at: detail.drawing.created_at,
        });
      }
    }

    return overlays;
  }, [detail, showAnnotationOverlay, showBomOverlay, showTitleBlockOverlay]);

  return (
    <div className="space-y-6">
      {(summaries.length > 0 || availableDrawings.length > 0) && (
        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex flex-wrap items-end gap-4">
            <div className="min-w-[240px] flex-1">
              <label
                htmlFor="supplementary-drawing-select"
                className="block text-xs font-medium text-slate-700"
              >
                Select Drawing
              </label>
              <select
                id="supplementary-drawing-select"
                aria-label="Select supplementary drawing"
                value={selectedId}
                onChange={(e) => void handleSelectDrawing(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none"
              >
                {summaries.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.drawing_number ?? item.filename} —{' '}
                    {item.title_block_title ?? item.filename} (Supplementary)
                  </option>
                ))}
                {availableDrawings
                  .filter((d) => !summaries.some((s) => s.id === d.id))
                  .map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.filename} ({(d.source_format ?? d.source_type).toUpperCase()},{' '}
                      {d.width}×{d.height})
                    </option>
                  ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="extraction-mode-select"
                className="block text-xs font-medium text-slate-700"
              >
                Extractor
              </label>
              <select
                id="extraction-mode-select"
                value={extractionMode}
                onChange={(e) =>
                  setExtractionMode(e.target.value as ExtractionMode)
                }
                className="mt-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none"
              >
                <option value="auto">Hybrid Auto (Vector + Cropped Gemini / OCR)</option>
                <option value="hybrid">Hybrid Tiled (Gemini Crops)</option>
                <option value="gemini">Gemini Full-Sheet Vision</option>
                <option value="ocr">Tesseract OCR Only</option>
              </select>
            </div>

            <button
              type="button"
              disabled={!selectedId || extracting}
              onClick={() => void handleRunSyncExtract(selectedId)}
              className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {extracting ? 'Extracting…' : 'Extract Details'}
            </button>

            <button
              type="button"
              disabled={!selectedId || extracting}
              onClick={() => void handleRunAsyncExtract(selectedId)}
              className="rounded-md border border-indigo-300 bg-indigo-50 px-4 py-2 text-sm font-medium text-indigo-700 hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-60"
            >
              Extract Async (Checkpointed)
            </button>
          </div>

          {sheets.length > 1 && (
            <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 text-xs">
              <span className="font-medium text-slate-600">Sheets:</span>
              {sheets.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => void handleSelectDrawing(s.id)}
                  className={`rounded px-2.5 py-1 font-medium ${
                    s.id === selectedId
                      ? 'bg-indigo-600 text-white'
                      : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  Sheet {s.sheet_number ?? 1}/{s.total_sheets ?? sheets.length}
                </button>
              ))}
            </div>
          )}

          {asyncJob && (
            <div className="mt-4 rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-semibold text-slate-800">
                    Async Job ({asyncJob.completed_steps ?? 0}/
                    {asyncJob.total_steps ?? 1} steps)
                  </span>
                  <StatusBadge status={asyncJob.status} />
                </div>
                {asyncJob.status === 'failed' && (
                  <button
                    type="button"
                    onClick={() => void handleRetryAsyncJob()}
                    className="rounded bg-amber-600 px-2.5 py-1 font-medium text-white hover:bg-amber-700"
                  >
                    Resume from Checkpoint
                  </button>
                )}
              </div>
              {asyncJob.checkpoints?.completed_steps &&
                asyncJob.checkpoints.completed_steps.length > 0 && (
                  <p className="mt-1.5 text-slate-600">
                    Checkpoints:{' '}
                    <span className="font-mono">
                      {asyncJob.checkpoints.completed_steps.join(', ')}
                    </span>
                  </p>
                )}
              {asyncJob.error_message && (
                <p className="mt-1 text-red-700">{asyncJob.error_message}</p>
              )}
            </div>
          )}
        </section>
      )}

      {auditMessage && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
          <span>{auditMessage}</span>
          <Link
            to="/corrections"
            className="font-semibold text-emerald-800 underline hover:text-emerald-950"
          >
            View Audit History
          </Link>
        </div>
      )}

      {loading ? (
        <div className="space-y-4" aria-busy="true">
          <div className="h-48 animate-pulse rounded-lg bg-slate-200" />
          <div className="h-40 animate-pulse rounded-lg bg-slate-200" />
        </div>
      ) : error ? (
        <ErrorBanner
          title="Unable to load supplementary drawings"
          message={error}
          onRetry={() => void loadData()}
        />
      ) : !detail ? (
        <EmptyState
          title="No supplementary drawing samples found"
          description="Place supplementary engineering drawing samples in sample_data/supplementary_drawings/ or upload a CAD/PDF/image drawing."
        />
      ) : (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Interactive DrawingCanvas Preview with Overlays */}
            <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm lg:col-span-7">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-slate-900">
                  {detail.drawing.filename} ({detail.drawing.width} ×{' '}
                  {detail.drawing.height} px)
                </h2>
                <StatusBadge
                  status="supplementary"
                  label={detail.attribution}
                />
              </div>

              <div className="mb-3 flex flex-wrap items-center gap-4 text-xs text-slate-700">
                <label className="inline-flex cursor-pointer items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={showTitleBlockOverlay}
                    onChange={(e) => setShowTitleBlockOverlay(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                  />
                  <span>Title Block</span>
                </label>
                <label className="inline-flex cursor-pointer items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={showBomOverlay}
                    onChange={(e) => setShowBomOverlay(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                  />
                  <span>BOM Items</span>
                </label>
                <label className="inline-flex cursor-pointer items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={showAnnotationOverlay}
                    onChange={(e) => setShowAnnotationOverlay(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-indigo-600"
                  />
                  <span>Dimensions &amp; GD&amp;T</span>
                </label>
              </div>

              {detail.drawing.source_format === 'step' ? <StepViewer drawingId={detail.drawing.id} /> : <DrawingCanvas
                imageUrl={getDrawingImageUrl(detail.drawing.id)}
                imageWidth={detail.drawing.width}
                imageHeight={detail.drawing.height}
                objects={canvasOverlayObjects}
                showBoxes={true}
                showMasks={false}
                showLabels={true}
                selectedObjectId={selectedOverlayId}
                focusRequest={focusReq}
                onSelectObject={(obj) => setSelectedOverlayId(obj.id)}
              />}
            </section>

            {/* Title Block Card with Override & Audit */}
            <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm lg:col-span-5">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">
                  Title Block Metadata
                </h2>
                {detail.title_block && !editingTb && (
                  <div className="flex items-center gap-2">
                    {detail.title_block.bbox_x != null && (
                      <button
                        type="button"
                        onClick={() =>
                          focusOverlayBox(`tb-${detail.title_block!.id}`)
                        }
                        className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-50"
                      >
                        Locate
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => {
                        setTbForm({ ...detail.title_block! });
                        setEditingTb(true);
                      }}
                      className="rounded bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                    >
                      Edit
                    </button>
                  </div>
                )}
              </div>

              {editingTb && detail.title_block ? (
                <form
                  onSubmit={(e) => void handleSaveTitleBlock(e)}
                  className="mt-4 space-y-2.5 text-xs"
                >
                  {(
                    [
                      ['drawing_number', 'Drawing Number'],
                      ['title', 'Title'],
                      ['revision', 'Revision'],
                      ['material', 'Material'],
                      ['author', 'Author'],
                      ['date', 'Date'],
                      ['scale', 'Scale'],
                      ['units', 'Units'],
                    ] as const
                  ).map(([key, label]) => (
                    <div key={key}>
                      <label className="block font-medium text-slate-600">
                        {label}
                      </label>
                      <input
                        type="text"
                        value={(tbForm[key] as string | undefined) ?? ''}
                        onChange={(e) =>
                          setTbForm((prev) => ({
                            ...prev,
                            [key]: e.target.value,
                          }))
                        }
                        className="mt-0.5 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs text-slate-900"
                      />
                    </div>
                  ))}
                  <div className="flex justify-end gap-2 pt-2">
                    <button
                      type="button"
                      onClick={() => setEditingTb(false)}
                      className="rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={savingEdit}
                      className="rounded bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
                    >
                      {savingEdit ? 'Saving…' : 'Save Override'}
                    </button>
                  </div>
                </form>
              ) : detail.title_block ? (
                <dl className="mt-4 divide-y divide-slate-100 text-sm">
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Drawing Number</dt>
                    <dd className="font-mono font-medium text-slate-900">
                      {detail.title_block.drawing_number}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Title</dt>
                    <dd className="font-medium text-slate-900">
                      {detail.title_block.title}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Revision</dt>
                    <dd className="font-medium text-slate-900">
                      {detail.title_block.revision}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Material</dt>
                    <dd className="text-slate-900">
                      {detail.title_block.material ?? '—'}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Author</dt>
                    <dd className="text-slate-900">
                      {detail.title_block.author ?? '—'}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Date</dt>
                    <dd className="text-slate-900">
                      {detail.title_block.date ?? '—'}
                    </dd>
                  </div>
                  <div className="flex justify-between py-2">
                    <dt className="text-slate-500">Scale / Units</dt>
                    <dd className="text-slate-900">
                      {detail.title_block.scale ?? '—'} (
                      {detail.title_block.units ?? '—'})
                    </dd>
                  </div>
                </dl>
              ) : (
                <p className="mt-3 text-sm text-slate-500">
                  No title block recorded.
                </p>
              )}
            </section>
          </div>

          {/* Hierarchical BOM Table with Spatial Coordinates & Audit Edit */}
          <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900">
              Bill of Materials ({detail.bom_items.length})
            </h2>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead>
                  <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <th className="py-2 pr-4">Item #</th>
                    <th className="py-2 pr-4">Level</th>
                    <th className="py-2 pr-4">Part Number</th>
                    <th className="py-2 pr-4">Description</th>
                    <th className="py-2 pr-4">Qty</th>
                    <th className="py-2 pr-4">Material</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {detail.bom_items.map((item) => {
                    const isEditing = editingBomId === item.id;
                    const level = item.assembly_level ?? 0;
                    return (
                      <tr
                        key={item.id}
                        className={
                          selectedOverlayId === `bom-${item.id}`
                            ? 'bg-emerald-50/70'
                            : 'hover:bg-slate-50'
                        }
                      >
                        <td className="py-2.5 pr-4 font-mono text-slate-700">
                          {item.item_number}
                        </td>
                        <td className="py-2.5 pr-4">
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-xs text-slate-700">
                            L{level}
                          </span>
                        </td>
                        <td
                          className="py-2.5 pr-4 font-mono font-medium text-slate-900"
                          style={{ paddingLeft: `${level * 16}px` }}
                        >
                          {isEditing ? (
                            <input
                              type="text"
                              value={bomForm.part_number ?? ''}
                              onChange={(e) =>
                                setBomForm((p) => ({
                                  ...p,
                                  part_number: e.target.value,
                                }))
                              }
                              className="w-32 rounded border border-slate-300 px-2 py-1 text-xs"
                            />
                          ) : (
                            item.part_number
                          )}
                        </td>
                        <td className="py-2.5 pr-4 text-slate-800">
                          {isEditing ? (
                            <input
                              type="text"
                              value={bomForm.description ?? ''}
                              onChange={(e) =>
                                setBomForm((p) => ({
                                  ...p,
                                  description: e.target.value,
                                }))
                              }
                              className="w-48 rounded border border-slate-300 px-2 py-1 text-xs"
                            />
                          ) : (
                            item.description
                          )}
                        </td>
                        <td className="py-2.5 pr-4 font-medium text-slate-900">
                          {isEditing ? (
                            <input
                              type="number"
                              min={1}
                              value={bomForm.quantity ?? 1}
                              onChange={(e) =>
                                setBomForm((p) => ({
                                  ...p,
                                  quantity: Number(e.target.value),
                                }))
                              }
                              className="w-16 rounded border border-slate-300 px-2 py-1 text-xs"
                            />
                          ) : (
                            item.quantity
                          )}
                        </td>
                        <td className="py-2.5 pr-4 text-slate-600">
                          {isEditing ? (
                            <input
                              type="text"
                              value={bomForm.material ?? ''}
                              onChange={(e) =>
                                setBomForm((p) => ({
                                  ...p,
                                  material: e.target.value,
                                }))
                              }
                              className="w-32 rounded border border-slate-300 px-2 py-1 text-xs"
                            />
                          ) : (
                            item.material ?? '—'
                          )}
                        </td>
                        <td className="py-2.5 text-right">
                          <div className="inline-flex items-center gap-2">
                            {item.bbox_x != null && (
                              <button
                                type="button"
                                onClick={() => focusOverlayBox(`bom-${item.id}`)}
                                className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-50"
                              >
                                Locate
                              </button>
                            )}
                            {isEditing ? (
                              <>
                                <button
                                  type="button"
                                  disabled={savingEdit}
                                  onClick={(e) => void handleSaveBomItem(e)}
                                  className="rounded bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white"
                                >
                                  Save
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setEditingBomId(null)}
                                  className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700"
                                >
                                  Cancel
                                </button>
                              </>
                            ) : (
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingBomId(item.id);
                                  setBomForm({ ...item });
                                }}
                                className="rounded bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                              >
                                Edit
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* Dimensions & GD&T Annotations with Edit & Locate */}
          <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900">
              Dimensions &amp; GD&amp;T Annotations ({detail.annotations.length})
            </h2>
            <div className="mt-3 overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead>
                  <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <th className="py-2 pr-4">Type</th>
                    <th className="py-2 pr-4">Annotation Text</th>
                    <th className="py-2 pr-4">Rotation</th>
                    <th className="py-2 pr-4">Normalized Region</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {detail.annotations.map((ann) => {
                    const isEditing = editingAnnId === ann.id;
                    return (
                      <tr
                        key={ann.id}
                        onClick={() => {
                          if (!isEditing) {
                            focusOverlayBox(ann.id);
                          }
                        }}
                        className={`cursor-pointer transition-colors ${
                          selectedOverlayId === ann.id
                            ? 'bg-indigo-50'
                            : 'hover:bg-slate-50'
                        }`}
                      >
                        <td className="py-2.5 pr-4">
                          {isEditing ? (
                            <select
                              value={annForm.annotation_type ?? ann.annotation_type}
                              onChange={(e) =>
                                setAnnForm((p) => ({
                                  ...p,
                                  annotation_type: e.target
                                    .value as SupplementaryAnnotation['annotation_type'],
                                }))
                              }
                              className="rounded border border-slate-300 px-2 py-1 text-xs"
                            >
                              <option value="dimension">DIMENSION</option>
                              <option value="gdt">GDT</option>
                              <option value="note">NOTE</option>
                            </select>
                          ) : (
                            <StatusBadge
                              status="supplementary"
                              label={ann.annotation_type.toUpperCase()}
                            />
                          )}
                        </td>
                        <td className="py-2.5 pr-4 text-slate-900">
                          {isEditing ? (
                            <input
                              type="text"
                              value={annForm.text ?? ''}
                              onChange={(e) =>
                                setAnnForm((p) => ({ ...p, text: e.target.value }))
                              }
                              className="w-64 rounded border border-slate-300 px-2 py-1 text-xs"
                            />
                          ) : (
                            ann.text
                          )}
                        </td>
                        <td className="py-2.5 pr-4 font-mono text-xs text-slate-600">
                          {ann.rotation_deg != null
                            ? `${ann.rotation_deg.toFixed(1)}°`
                            : '0°'}
                        </td>
                        <td className="py-2.5 pr-4 font-mono text-xs text-slate-600">
                          [{ann.bbox_x.toFixed(2)}, {ann.bbox_y.toFixed(2)},{' '}
                          {ann.bbox_w.toFixed(2)}, {ann.bbox_h.toFixed(2)}]
                        </td>
                        <td
                          className="py-2.5 text-right"
                          onClick={(e) => e.stopPropagation()}
                        >
                          {isEditing ? (
                            <div className="inline-flex items-center gap-2">
                              <button
                                type="button"
                                disabled={savingEdit}
                                onClick={(e) => void handleSaveAnnotation(e)}
                                className="rounded bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white"
                              >
                                Save
                              </button>
                              <button
                                type="button"
                                onClick={() => setEditingAnnId(null)}
                                className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700"
                              >
                                Cancel
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() => {
                                setEditingAnnId(ann.id);
                                setAnnForm({ ...ann });
                              }}
                              className="rounded bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                            >
                              Edit
                            </button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </div>
  );
};
