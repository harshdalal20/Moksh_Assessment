import { API_BASE_URL, apiClient } from './api';
import {
  RevisionCompareRequest,
  RevisionComparisonReport,
  RevisionPairCreateRequest,
  RevisionPairListResponse,
  RevisionPairSummary,
} from '../types/revision';

export async function listRevisionPairs(
  pairKey?: string
): Promise<RevisionPairSummary[]> {
  const response = await apiClient.get<RevisionPairListResponse>('/revisions', {
    params: pairKey ? { pair_key: pairKey } : undefined,
  });
  return response.data.pairs;
}

export async function createRevisionPair(
  payload: RevisionPairCreateRequest
): Promise<RevisionPairSummary> {
  const response = await apiClient.post<RevisionPairSummary>(
    '/revisions/pairs',
    payload
  );
  return response.data;
}

export async function compareRevisions(
  payload: RevisionCompareRequest
): Promise<RevisionComparisonReport> {
  const response = await apiClient.post<RevisionComparisonReport>(
    '/revisions/compare',
    payload
  );
  return response.data;
}

export async function getComparisonReport(
  comparisonId: string
): Promise<RevisionComparisonReport> {
  const response = await apiClient.get<RevisionComparisonReport>(
    `/revisions/comparisons/${encodeURIComponent(comparisonId)}`
  );
  return response.data;
}

export function getComparisonOverlayUrl(comparisonId: string): string {
  const base = API_BASE_URL.replace(/\/+$/, '');
  return `${base}/revisions/comparisons/${encodeURIComponent(comparisonId)}/overlay`;
}
