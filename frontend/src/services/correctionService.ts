import { apiClient } from './api';
import {
  CorrectionCreateRequest,
  CorrectionCreateResponse,
  CorrectionRecord,
  DrawingCorrectionListResponse,
  GlobalCorrectionListResponse,
} from '../types/correction';

export async function createObjectCorrection(
  objectId: string,
  payload: CorrectionCreateRequest
): Promise<CorrectionCreateResponse> {
  const response = await apiClient.post<CorrectionCreateResponse>(
    `/objects/${encodeURIComponent(objectId)}/corrections`,
    payload
  );
  return response.data;
}

export async function listDrawingCorrections(
  drawingId: string
): Promise<CorrectionRecord[]> {
  const response = await apiClient.get<DrawingCorrectionListResponse>(
    `/drawings/${encodeURIComponent(drawingId)}/corrections`
  );
  return response.data.items;
}

export async function listAllCorrections(params?: {
  skip?: number;
  limit?: number;
}): Promise<GlobalCorrectionListResponse> {
  const response = await apiClient.get<GlobalCorrectionListResponse>(
    '/corrections',
    { params }
  );
  return response.data;
}
