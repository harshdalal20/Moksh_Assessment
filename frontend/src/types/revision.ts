export type RevisionLabel = 'A' | 'B';

export type DiffChangeType = 'added' | 'removed' | 'moved' | 'modified_region';

export interface RevisionInfo {
  id: string;
  pair_key: string;
  revision_label: RevisionLabel;
  drawing_id: string;
  is_synthetic: boolean;
  manifest_path: string | null;
  notes: string | null;
  created_at: string;
}

export interface RevisionPairSummary {
  pair_key: string;
  is_synthetic: boolean;
  revision_a: RevisionInfo;
  revision_b: RevisionInfo;
  manifest_path: string | null;
  notes: string | null;
}

export interface RevisionPairListResponse {
  pairs: RevisionPairSummary[];
}

export interface RevisionPairCreateRequest {
  pair_key: string;
  revision_a_drawing_id: string;
  revision_b_drawing_id: string;
  manifest_path?: string | null;
  notes?: string | null;
}

export interface RevisionCompareRequest {
  revision_a_id: string;
  revision_b_id: string;
  iou_match_threshold?: number;
  iou_unchanged_threshold?: number;
  move_threshold_px?: number;
}

export interface RevisionDiffItem {
  id: string;
  change_type: DiffChangeType;
  object_class: string;
  source_object_a_id: string | null;
  source_object_b_id: string | null;
  bbox_x: number;
  bbox_y: number;
  bbox_w: number;
  bbox_h: number;
  iou_score: number | null;
  displacement_px: number | null;
  overlay_path: string | null;
  created_at: string;
}

export interface RevisionComparisonSummaryCounts {
  added: number;
  removed: number;
  moved: number;
  modified_region: number;
  total_changes: number;
}

export interface TitleBlockDiffItem {
  field: string;
  change_type: 'added' | 'removed' | 'modified';
  old_value: string | null;
  new_value: string | null;
}

export interface BomDiffItem {
  change_type: 'added' | 'removed' | 'modified';
  part_number: string;
  item_number: number;
  description: string;
  old_quantity: number | null;
  new_quantity: number | null;
  old_material: string | null;
  new_material: string | null;
  changes: string[];
}

export interface AnnotationDiffItem {
  change_type: 'added' | 'removed' | 'modified';
  annotation_type: string;
  old_text: string | null;
  new_text: string | null;
  bbox: number[];
}

export interface MetadataDiffReport {
  title_block_diffs: TitleBlockDiffItem[];
  bom_diffs: BomDiffItem[];
  annotation_diffs: AnnotationDiffItem[];
  total_metadata_changes: number;
}

export interface RevisionComparisonReport {
  comparison_id: string;
  pair_key: string;
  revision_a_id: string;
  revision_b_id: string;
  is_synthetic: boolean;
  was_aligned: boolean;
  summary: RevisionComparisonSummaryCounts;
  metadata_diffs?: MetadataDiffReport;
  overlay_url: string;
  diffs: RevisionDiffItem[];
  created_at: string;
}
