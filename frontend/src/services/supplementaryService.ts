import { apiClient } from './api';
import { DrawingDetail, ProcessingJob } from '../types/drawing';

export interface TitleBlock {
  id: string;
  drawing_number: string;
  title: string;
  revision: string;
  author: string | null;
  date: string | null;
  scale: string | null;
  units: string | null;
  material?: string | null;
  bbox_x?: number | null;
  bbox_y?: number | null;
  bbox_w?: number | null;
  bbox_h?: number | null;
  sheet_number?: number;
}

export interface BomItem {
  id: string;
  parent_item_id?: string | null;
  assembly_level?: number;
  item_number: number;
  part_number: string;
  description: string;
  quantity: number;
  material: string | null;
  bbox_x?: number | null;
  bbox_y?: number | null;
  bbox_w?: number | null;
  bbox_h?: number | null;
  sheet_number?: number;
}

export interface SupplementaryAnnotation {
  id: string;
  annotation_type: 'dimension' | 'gdt' | 'note';
  text: string;
  bbox_x: number;
  bbox_y: number;
  bbox_w: number;
  bbox_h: number;
  sheet_number?: number;
  rotation_deg?: number | null;
}

export interface SupplementaryDrawingSummary {
  id: string;
  filename: string;
  width: number;
  height: number;
  attribution: string;
  title_block_title: string | null;
  drawing_number: string | null;
  bom_count: number;
  annotation_count: number;
  created_at: string;
}

export interface SupplementaryDrawingListResponse {
  items: SupplementaryDrawingSummary[];
}

export interface SupplementaryDrawingDetailResponse {
  drawing: DrawingDetail;
  attribution: string;
  extraction_method?: string | null;
  title_block: TitleBlock | null;
  bom_items: BomItem[];
  annotations: SupplementaryAnnotation[];
}

export type ExtractionMode = 'auto' | 'hybrid' | 'gemini' | 'ocr';

export async function listSupplementaryDrawings(): Promise<
  SupplementaryDrawingSummary[]
> {
  const response = await apiClient.get<SupplementaryDrawingListResponse>(
    '/supplementary/drawings'
  );
  return response.data.items;
}

export async function getSupplementaryDrawingDetail(
  drawingId: string
): Promise<SupplementaryDrawingDetailResponse> {
  const response = await apiClient.get<SupplementaryDrawingDetailResponse>(
    `/supplementary/drawings/${encodeURIComponent(drawingId)}`
  );
  return response.data;
}

export async function extractSupplementaryWithOcr(
  drawingId: string,
  mode: ExtractionMode = 'auto'
): Promise<SupplementaryDrawingDetailResponse> {
  const response = await apiClient.post<SupplementaryDrawingDetailResponse>(
    `/supplementary/drawings/${encodeURIComponent(drawingId)}/extract`,
    undefined,
    { params: { mode } }
  );
  return response.data;
}

export async function extractSupplementaryAsync(
  drawingId: string,
  mode: ExtractionMode = 'auto'
): Promise<ProcessingJob> {
  const response = await apiClient.post<ProcessingJob>(
    `/supplementary/drawings/${encodeURIComponent(drawingId)}/extract-async`,
    undefined,
    { params: { mode } }
  );
  return response.data;
}

export async function getJobStatus(jobId: string): Promise<ProcessingJob> {
  const response = await apiClient.get<ProcessingJob>(
    `/jobs/${encodeURIComponent(jobId)}`
  );
  return response.data;
}

export async function updateTitleBlock(
  drawingId: string,
  payload: Partial<Omit<TitleBlock, 'id'>> & {
    user_identity?: string;
    notes?: string;
  }
): Promise<TitleBlock> {
  const response = await apiClient.patch<TitleBlock>(
    `/supplementary/drawings/${encodeURIComponent(drawingId)}/title-block`,
    payload
  );
  return response.data;
}

export async function updateBomItem(
  bomItemId: string,
  payload: Partial<
    Pick<
      BomItem,
      'part_number' | 'description' | 'quantity' | 'material' | 'assembly_level'
    >
  > & { user_identity?: string; notes?: string }
): Promise<BomItem> {
  const response = await apiClient.patch<BomItem>(
    `/supplementary/bom-items/${encodeURIComponent(bomItemId)}`,
    payload
  );
  return response.data;
}

export async function updateSupplementaryAnnotation(
  annotationId: string,
  payload: Partial<Pick<SupplementaryAnnotation, 'annotation_type' | 'text'>> & {
    user_identity?: string;
    notes?: string;
  }
): Promise<SupplementaryAnnotation> {
  const response = await apiClient.patch<SupplementaryAnnotation>(
    `/supplementary/annotations/${encodeURIComponent(annotationId)}`,
    payload
  );
  return response.data;
}
