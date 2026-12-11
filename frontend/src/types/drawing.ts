export type DrawingSourceType = 'floorplancad' | 'user_upload' | 'supplementary';

export type DrawingMimeType = 'image/png' | 'image/jpeg';

export type ProcessingStatus =
  | 'pending'
  | 'processing'
  | 'completed'
  | 'failed';

export type AnnotationSource = 'ground_truth' | 'prediction';

export type DatasetIngestSource = 'local_subset' | 'huggingface';

export interface AnnotationClass {
  id: number;
  name: string;
  category_group: string;
  is_stuff: boolean;
  display_color: string;
}

export interface AnnotationClassListResponse {
  items: AnnotationClass[];
}

export interface Drawing {
  id: string;
  filename: string;
  source_type: DrawingSourceType;
  source_format?: string;
  mime_type: DrawingMimeType;
  width: number;
  height: number;
  channels: number;
  parent_drawing_id?: string | null;
  sheet_number?: number;
  total_sheets?: number;
  has_ground_truth: boolean;
  processing_status: ProcessingStatus;
  created_at: string;
}

export interface DrawingDetail extends Drawing {
  file_path: string;
  original_file_path?: string | null;
  vector_metadata?: Record<string, unknown> | null;
}

export interface DrawingListResponse {
  items: Drawing[];
  total: number;
}

export interface DatasetSample {
  id: string;
  drawing_id: string;
  sample_id: string;
  dataset_name: string;
  split: string;
  filename: string;
  width: number;
  height: number;
  channels: number;
  object_count: number;
  has_ground_truth: boolean;
  ingested_at: string;
}

export interface SampleDetail extends DatasetSample {
  file_path: string;
  mime_type: string;
  source_metadata: Record<string, unknown>;
}

export interface SampleListResponse {
  items: DatasetSample[];
  total: number;
}

export interface DatasetIngestRequest {
  source: DatasetIngestSource;
  limit: number;
}

export interface DatasetIngestResponse {
  job_id: string;
  status: 'pending' | 'completed';
  ingested_count: number;
  skipped_count: number;
  warnings: string[];
}

export interface PixelBBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface DrawingObject {
  id: string;
  drawing_id: string;
  class_id: number;
  original_label: string;
  current_label: string;
  category_group: string;
  is_stuff: boolean;
  display_color: string;
  annotation_source: AnnotationSource;
  source_sample_id: string | null;
  bbox_x: number;
  bbox_y: number;
  bbox_w: number;
  bbox_h: number;
  pixel_bbox: PixelBBox;
  mask_data: Record<string, unknown> | unknown[] | null;
  confidence: number | null;
  is_corrected: boolean;
  created_at: string;
}

export interface DrawingObjectListResponse {
  drawing_id: string;
  has_ground_truth: boolean;
  items: DrawingObject[];
}

export interface SampleAnnotationsResponse {
  sample_id: string;
  drawing_id: string;
  annotation_source: 'ground_truth';
  items: DrawingObject[];
}

export interface ClassCount {
  class_name: string;
  category_group: string;
  is_stuff: boolean;
  display_color: string;
  count: number;
}

export interface CategoryGroupCount {
  category_group: string;
  count: number;
}

export interface DrawingObjectCountsResponse {
  drawing_id: string;
  total: number;
  by_class: ClassCount[];
  by_category_group: CategoryGroupCount[];
}

export interface DashboardComparisonSummary {
  comparison_id: string;
  revision_a_id: string;
  revision_b_id: string;
  diff_count: number;
  created_at: string;
}

export interface DashboardSummary {
  total_drawings: number;
  dataset_samples: number;
  uploaded_drawings: number;
  processed_drawings: number;
  total_objects: number;
  recent_comparisons: DashboardComparisonSummary[];
}

export type JobType =
  | 'dataset_ingestion'
  | 'drawing_upload'
  | 'revision_compare'
  | 'hybrid_extraction';

export interface ProcessingJobLogEntry {
  timestamp: string;
  level: string;
  message: string;
}

export interface ProcessingJob {
  id: string;
  job_type: JobType;
  target_id: string | null;
  status: ProcessingStatus;
  error_message: string | null;
  logs: ProcessingJobLogEntry[];
  checkpoints?: {
    completed_steps?: string[];
    data?: Record<string, unknown>;
  };
  total_steps?: number;
  completed_steps?: number;
  retry_count: number;
  created_at: string;
  updated_at: string;
}

export interface DrawingUploadResponse {
  drawing: DrawingDetail;
  job: ProcessingJob;
  sheets?: DrawingDetail[];
}
