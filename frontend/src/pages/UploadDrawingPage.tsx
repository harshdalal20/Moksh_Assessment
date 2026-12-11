import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { EmptyState } from '../components/EmptyState';
import { ErrorBanner } from '../components/ErrorBanner';
import { StatusBadge } from '../components/StatusBadge';
import { analyzeDrawingObjects } from '../services/aiService';
import { extractApiErrorMessage } from '../services/api';
import { deleteDrawing, listDrawings } from '../services/drawingService';
import {
  getDrawingStatus,
  retryJob,
  uploadDrawing,
} from '../services/uploadService';
import { Drawing, DrawingDetail, ProcessingJob } from '../types/drawing';

const ALLOWED_EXTENSIONS = [
  '.png',
  '.jpg',
  '.jpeg',
  '.pdf',
  '.svg',
  '.dxf',
  '.step',
  '.stp',
];
const ALLOWED_MIME_TYPES = [
  'image/png',
  'image/jpeg',
  'image/jpg',
  'application/pdf',
  'image/svg+xml',
  'application/dxf',
  'image/vnd.dxf',
  'application/step',
  'application/sla',
  'text/plain',
  'application/octet-stream',
];

function validateLocalFile(file: File): string | null {
  const lowerName = file.name.toLowerCase();
  const hasValidExt = ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
  const mime = file.type.toLowerCase();
  const hasValidMime = !mime || ALLOWED_MIME_TYPES.includes(mime);

  if (!hasValidExt || (!hasValidMime && !hasValidExt)) {
    return `Unsupported file "${file.name}". Supported formats: PNG, JPG, PDF, SVG, DXF, STEP.`;
  }
  if (file.size === 0) {
    return `File "${file.name}" is empty (0 bytes).`;
  }
  return null;
}

export interface UploadDrawingPageProps {
  embedded?: boolean;
  onDrawingsChanged?: () => void;
  onDrawingUploaded?: (drawingId: string) => void;
}

export const UploadDrawingPage: React.FC<UploadDrawingPageProps> = ({
  embedded = false,
  onDrawingsChanged,
  onDrawingUploaded,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState<boolean>(false);

  const [uploading, setUploading] = useState<boolean>(false);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [error, setError] = useState<string | null>(null);

  const [uploadedDrawing, setUploadedDrawing] = useState<DrawingDetail | null>(
    null
  );
  const [uploadedSheetsCount, setUploadedSheetsCount] = useState<number>(1);
  const [job, setJob] = useState<ProcessingJob | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [retrying, setRetrying] = useState<boolean>(false);
  const [analyzingAi, setAnalyzingAi] = useState<boolean>(false);
  const [aiResultMsg, setAiResultMsg] = useState<string | null>(null);

  const [recentUploads, setRecentUploads] = useState<Drawing[]>([]);
  const [loadingRecent, setLoadingRecent] = useState<boolean>(true);

  const loadRecentUploads = useCallback(async () => {
    setLoadingRecent(true);
    try {
      const res = await listDrawings({ source_type: 'user_upload', limit: 20 });
      setRecentUploads(res.items);
    } catch {
      // Non-blocking: upload flow still works independently
    } finally {
      setLoadingRecent(false);
    }
  }, []);

  useEffect(() => {
    void loadRecentUploads();
  }, [loadRecentUploads]);

  const handleSelectFile = (file: File | null) => {
    setError(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const validationError = validateLocalFile(file);
    if (validationError) {
      setSelectedFile(null);
      setError(validationError);
      return;
    }
    setSelectedFile(file);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0] ?? null;
    handleSelectFile(file);
  };

  const handleUpload = async () => {
    if (!selectedFile) {
      setError('Please select a PNG or JPG drawing file before uploading.');
      return;
    }

    setUploading(true);
    setUploadProgress(0);
    setError(null);

    try {
      const response = await uploadDrawing(selectedFile, (pct) =>
        setUploadProgress(pct)
      );
      setUploadProgress(100);
      setUploadedDrawing(response.drawing);
      setUploadedSheetsCount(response.sheets?.length || response.drawing.total_sheets || 1);
      setJob(response.job);
      setAiResultMsg(null);
      setSelectedFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = '';
      }
      await loadRecentUploads();
      onDrawingsChanged?.();
      onDrawingUploaded?.(response.drawing.id);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteDrawing = async (drawingId: string) => {
    setDeletingId(drawingId);
    setError(null);
    try {
      await deleteDrawing(drawingId);
      setRecentUploads((prev) => prev.filter((item) => item.id !== drawingId));
      if (uploadedDrawing?.id === drawingId) {
        setUploadedDrawing(null);
        setJob(null);
      }
      onDrawingsChanged?.();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setDeletingId(null);
    }
  };

  const handleRefreshStatus = async () => {
    if (!uploadedDrawing) {
      return;
    }
    try {
      const updated = await getDrawingStatus(uploadedDrawing.id);
      setJob(updated);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleRetryJob = async () => {
    if (!job) {
      return;
    }
    setRetrying(true);
    setError(null);
    try {
      const updated = await retryJob(job.id);
      setJob(updated);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setRetrying(false);
    }
  };

  const handleAnalyzeUploadedWithGemini = async () => {
    if (!uploadedDrawing) {
      return;
    }
    setAnalyzingAi(true);
    setError(null);
    setAiResultMsg(null);
    try {
      const res = await analyzeDrawingObjects(uploadedDrawing.id);
      setAiResultMsg(
        `Gemini (${res.model}) detected ${res.predicted_count} object(s). Open in Viewer to inspect or correct predictions.`
      );
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setAnalyzingAi(false);
    }
  };

  return (
    <div className="space-y-6">
      {!embedded && (
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Upload Drawing</h1>
          <p className="mt-1 text-sm text-slate-600">
            Upload a PNG or JPG floor-plan drawing. Uploaded drawings are stored
            in originals/ and marked as unannotated user uploads (not FloorPlanCAD
            ground truth).
          </p>
        </div>
      )}

      {/* FileDropzone */}
      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        {embedded && (
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                Upload Drawings &amp; CAD Files
              </h2>
              <p className="text-xs text-slate-500">
                PNG, JPG, multi-page PDF, SVG, DXF, or 3D STEP (max 50 MB).
              </p>
            </div>
          </div>
        )}
        <div
          data-testid="file-dropzone"
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className={`flex ${
            embedded
              ? 'flex-wrap items-center justify-between gap-3 px-4 py-4'
              : 'flex-col items-center justify-center px-6 py-10 text-center'
          } rounded-lg border-2 border-dashed transition-colors ${
            isDragging
              ? 'border-indigo-500 bg-indigo-50/50'
              : 'border-slate-300 bg-slate-50/60'
          }`}
        >
          <div className={embedded ? 'text-left' : 'text-center'}>
            <p className="text-sm font-medium text-slate-900">
              Drag and drop a drawing or CAD file here
            </p>
            {!embedded && (
              <p className="mt-1 text-xs text-slate-500">
                Supported formats: .png, .jpg, .pdf, .svg, .dxf, .step, .stp (max 50 MB)
              </p>
            )}
            {selectedFile && (
              <div className="mt-1.5 inline-block rounded-md border border-indigo-200 bg-indigo-50 px-2.5 py-1 text-xs text-indigo-900">
                Selected:{' '}
                <span className="font-semibold">{selectedFile.name}</span> (
                {(selectedFile.size / 1024).toFixed(1)} KB)
              </div>
            )}
          </div>

          <div
            className={`flex items-center gap-2 ${embedded ? '' : 'mt-4'}`}
          >
            <label
              htmlFor="drawing-file-input"
              className="cursor-pointer rounded-md border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Choose File
            </label>
            <input
              ref={fileInputRef}
              id="drawing-file-input"
              data-testid="drawing-file-input"
              type="file"
              accept=".png,.jpg,.jpeg,.pdf,.svg,.dxf,.step,.stp,image/png,image/jpeg,application/pdf,image/svg+xml"
              onChange={(e) =>
                handleSelectFile(e.target.files?.[0] ?? null)
              }
              className="sr-only"
            />
            {embedded && (
              <button
                type="button"
                disabled={!selectedFile || uploading}
                onClick={() => void handleUpload()}
                className="rounded-md bg-indigo-600 px-4 py-2 text-xs font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {uploading ? 'Uploading…' : 'Upload Drawing'}
              </button>
            )}
          </div>
        </div>

        {(!embedded || uploading) && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-4">
            {!embedded && (
              <button
                type="button"
                disabled={!selectedFile || uploading}
                onClick={() => void handleUpload()}
                className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {uploading ? 'Uploading…' : 'Upload Drawing'}
              </button>
            )}

          {uploading && (
            <div className="flex flex-1 items-center gap-3">
              <div className="h-2.5 flex-1 overflow-hidden rounded-full bg-slate-200">
                <div
                  role="progressbar"
                  aria-valuenow={uploadProgress}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  className="h-full rounded-full bg-indigo-600 transition-all"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
              <span className="font-mono text-xs text-slate-700">
                {uploadProgress}%
              </span>
            </div>
          )}
          </div>
        )}

        {error && (
          <ErrorBanner
            className="mt-4"
            title="Upload validation failed"
            message={error}
          />
        )}
      </section>

      {/* ProcessingJobTracker */}
      {uploadedDrawing && job && (
        <section
          aria-label="Processing job status"
          className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm"
        >
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-semibold text-slate-900">
                  {uploadedDrawing.filename}
                </h2>
                <StatusBadge status={job.status} />
                <StatusBadge
                  status="unannotated"
                  label="Unannotated User Upload"
                />
              </div>
              <p className="mt-1 text-xs text-slate-600">
                {uploadedDrawing.width} × {uploadedDrawing.height} px •{' '}
                {uploadedDrawing.channels} channels • {uploadedDrawing.mime_type}
                {uploadedSheetsCount > 1 && ` • ${uploadedSheetsCount} sheets`}
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => void handleRefreshStatus()}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
              >
                Refresh Status
              </button>
              {job.status === 'failed' && (
                <button
                  type="button"
                  disabled={retrying}
                  onClick={() => void handleRetryJob()}
                  className="rounded-md bg-amber-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-amber-700 disabled:opacity-50"
                >
                  {retrying ? 'Retrying…' : 'Retry Job'}
                </button>
              )}
              {uploadedDrawing.processing_status === 'completed' && (
                <>
                  <button
                    type="button"
                    disabled={analyzingAi}
                    onClick={() => void handleAnalyzeUploadedWithGemini()}
                    className="rounded-md border border-indigo-300 bg-indigo-50 px-3 py-1.5 text-xs font-medium text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
                  >
                    {analyzingAi ? 'Analyzing…' : 'Analyze with Gemini'}
                  </button>
                  <Link
                    to={`/drawings/${uploadedDrawing.id}`}
                    className="rounded-md bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700"
                  >
                    Open in Viewer
                  </Link>
                </>
              )}
            </div>
          </div>

          {aiResultMsg && (
            <div className="mt-3 rounded-md border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
              {aiResultMsg}
            </div>
          )}

          {job.error_message && (
            <ErrorBanner
              className="mt-4"
              title="Processing error"
              message={job.error_message}
              onRetry={() => void handleRetryJob()}
              retryLabel="Retry Job"
            />
          )}

          {job.logs.length > 0 && (
            <div className="mt-4 rounded-md border border-slate-200 bg-slate-50 p-3">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Processing Logs
              </h3>
              <ul className="mt-2 space-y-1 font-mono text-xs text-slate-700">
                {job.logs.map((entry, idx) => (
                  <li key={idx}>
                    [{entry.level}] {entry.message}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      {/* Recent User Uploads */}
      {(!embedded || recentUploads.length > 0) && (
        <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">
            Uploaded Drawings
          </h2>
        <div className="mt-4">
          {loadingRecent ? (
            <div className="h-16 animate-pulse rounded bg-slate-100" />
          ) : recentUploads.length === 0 ? (
            <EmptyState
              title="No uploaded drawings yet"
              description="Uploaded PNG and JPG drawings will appear here once processed."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="min-w-full divide-y divide-slate-200 text-sm">
                <thead>
                  <tr className="text-left text-xs font-semibold uppercase tracking-wide text-slate-500">
                    <th className="py-2 pr-4">Filename</th>
                    <th className="py-2 pr-4">Dimensions</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4">Annotations</th>
                    <th className="py-2 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {recentUploads.map((item) => (
                    <tr key={item.id}>
                      <td className="py-2.5 pr-4 font-medium text-slate-900">
                        {item.filename}
                      </td>
                      <td className="py-2.5 pr-4 text-slate-600">
                        {item.width} × {item.height} px
                      </td>
                      <td className="py-2.5 pr-4">
                        <StatusBadge status={item.processing_status} />
                      </td>
                      <td className="py-2.5 pr-4">
                        <StatusBadge
                          status="unannotated"
                          label="Unannotated"
                        />
                      </td>
                      <td className="py-2.5 text-right">
                        <div className="inline-flex items-center gap-2">
                          <Link
                            to={`/drawings/${item.id}`}
                            className="rounded-md bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700 hover:bg-indigo-100"
                          >
                            Open in Viewer
                          </Link>
                          <button
                            type="button"
                            disabled={deletingId === item.id}
                            onClick={() => void handleDeleteDrawing(item.id)}
                            className="rounded-md bg-red-50 px-3 py-1 text-xs font-medium text-red-700 hover:bg-red-100 disabled:cursor-not-allowed disabled:opacity-50"
                          >
                            {deletingId === item.id ? 'Deleting…' : 'Delete'}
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
      )}
    </div>
  );
};
