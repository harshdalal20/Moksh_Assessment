import { DrawingObject } from './drawing';

export interface CorrectionCreateRequest {
  corrected_label: string;
  user_identity?: string | null;
  notes?: string | null;
}

export interface CorrectionRecord {
  id: string;
  object_id: string | null;
  entity_type?: string;
  entity_id?: string | null;
  drawing_id: string;
  original_value: {
    label?: string;
    [key: string]: unknown;
  };
  corrected_value: {
    label?: string;
    [key: string]: unknown;
  };
  user_identity: string;
  notes: string | null;
  created_at: string;
}

export interface CorrectionCreateResponse {
  object: DrawingObject;
  correction: CorrectionRecord;
}

export interface DrawingCorrectionListResponse {
  items: CorrectionRecord[];
}

export interface GlobalCorrectionListResponse {
  items: CorrectionRecord[];
  total: number;
}
