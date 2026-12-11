import { apiClient } from './api';
import { DrawingObject } from '../types/drawing';

export interface AiStatus {
  provider: string;
  configured: boolean;
  model: string;
}

export interface DrawingAnalyzeResponse {
  drawing_id: string;
  model: string;
  predicted_count: number;
  job_id: string;
  items: DrawingObject[];
}

export interface RevisionAiSummary {
  comparison_id: string;
  pair_key: string;
  model: string;
  summary: string;
  highlights: string[];
  engineering_impact: string;
}

export async function getAiStatus(): Promise<AiStatus> {
  const response = await apiClient.get<AiStatus>('/ai/status');
  return response.data;
}

export async function analyzeDrawingObjects(
  drawingId: string
): Promise<DrawingAnalyzeResponse> {
  const response = await apiClient.post<DrawingAnalyzeResponse>(
    `/drawings/${encodeURIComponent(drawingId)}/analyze`
  );
  return response.data;
}

export async function summarizeComparison(
  comparisonId: string
): Promise<RevisionAiSummary> {
  const response = await apiClient.post<RevisionAiSummary>(
    `/revisions/comparisons/${encodeURIComponent(comparisonId)}/summarize`
  );
  return response.data;
}
