import { API_BASE_URL, apiClient } from './api';
import {
  AnnotationClass,
  AnnotationClassListResponse,
  AnnotationSource,
  DashboardSummary,
  DrawingDetail,
  DrawingListResponse,
  DrawingObject,
  DrawingObjectCountsResponse,
  DrawingObjectListResponse,
  DrawingSourceType,
  ProcessingStatus,
} from '../types/drawing';

export interface ListDrawingsParams {
  source_type?: DrawingSourceType;
  status?: ProcessingStatus;
  skip?: number;
  limit?: number;
}

export interface ListDrawingObjectsParams {
  classNames?: string[];
  source?: AnnotationSource;
}

export async function getDashboardSummary(): Promise<DashboardSummary> {
  const response = await apiClient.get<DashboardSummary>('/dashboard/summary');
  return response.data;
}

export async function listAnnotationClasses(): Promise<AnnotationClass[]> {
  const response =
    await apiClient.get<AnnotationClassListResponse>('/classes');
  return response.data.items;
}

export async function listDrawings(
  params?: ListDrawingsParams
): Promise<DrawingListResponse> {
  const response = await apiClient.get<DrawingListResponse>('/drawings', {
    params,
  });
  return response.data;
}

export async function getDrawingDetail(
  drawingId: string
): Promise<DrawingDetail> {
  const response = await apiClient.get<DrawingDetail>(
    `/drawings/${encodeURIComponent(drawingId)}`
  );
  return response.data;
}

export async function getDrawingSheets(
  drawingId: string
): Promise<DrawingDetail[]> {
  const response = await apiClient.get<DrawingDetail[]>(
    `/drawings/${encodeURIComponent(drawingId)}/sheets`
  );
  return response.data;
}

export async function listDrawingObjects(
  drawingId: string,
  params?: ListDrawingObjectsParams
): Promise<DrawingObjectListResponse> {
  const searchParams = new URLSearchParams();
  if (params?.classNames && params.classNames.length > 0) {
    for (const cls of params.classNames) {
      searchParams.append('class_name', cls);
    }
  }
  if (params?.source) {
    searchParams.set('source', params.source);
  }

  const response = await apiClient.get<DrawingObjectListResponse>(
    `/drawings/${encodeURIComponent(drawingId)}/objects`,
    { params: searchParams }
  );
  return response.data;
}

export async function getDrawingObjectCounts(
  drawingId: string
): Promise<DrawingObjectCountsResponse> {
  const response = await apiClient.get<DrawingObjectCountsResponse>(
    `/drawings/${encodeURIComponent(drawingId)}/objects/counts`
  );
  return response.data;
}

export async function getObjectDetail(objectId: string): Promise<DrawingObject> {
  const response = await apiClient.get<DrawingObject>(
    `/objects/${encodeURIComponent(objectId)}`
  );
  return response.data;
}

export function getDrawingImageUrl(drawingId: string): string {
  const base = API_BASE_URL.replace(/\/+$/, '');
  return `${base}/drawings/${encodeURIComponent(drawingId)}/image`;
}

export async function deleteDrawing(drawingId: string): Promise<void> {
  await apiClient.delete(`/drawings/${encodeURIComponent(drawingId)}`);
}
