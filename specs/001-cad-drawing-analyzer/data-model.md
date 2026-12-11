# Data Model: CAD & Engineering Drawing Analyzer

**Feature**: `001-cad-drawing-analyzer` | **Database**: Supabase (PostgreSQL)

All normalized bounding boxes use `[0.0, 1.0]` coordinates `(bbox_x, bbox_y, bbox_w, bbox_h)` relative to the drawing's top-left origin, stored alongside `width` and `height` on `drawings` so pixel coordinates are computed deterministically without duplicating binary image files in Supabase (PostgreSQL).

## Core Entities

### 1. `annotation_classes`
Reference table seeded with the 30 `Voxel51/FloorPlanCAD` classes.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `SERIAL` | `PRIMARY KEY` | Internal class ID |
| `name` | `VARCHAR(64)` | `UNIQUE, NOT NULL` | Canonical class label (e.g., `single_door`, `wall`) |
| `category_group` | `VARCHAR(64)` | `NOT NULL` | Group (`doors`, `windows_openings`, `stairs`, `appliances`, `furniture`, `equipment`, `structural`) |
| `is_stuff` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | `TRUE` for `wall` and `parking`, `FALSE` for 28 countable thing classes |
| `display_color` | `VARCHAR(16)` | `NOT NULL` | Hex color for UI overlays |

### 2. `drawings`
Represents any ingested FloorPlanCAD image, user-uploaded PNG/JPG, or supplementary sample drawing.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PRIMARY KEY` | Drawing identifier |
| `filename` | `VARCHAR(255)` | `NOT NULL` | Original filename |
| `source_type` | `VARCHAR(32)` | `NOT NULL` | `floorplancad` \| `user_upload` \| `supplementary` |
| `file_path` | `TEXT` | `NOT NULL` | Relative path under `STORAGE_ROOT/originals/` |
| `mime_type` | `VARCHAR(64)` | `NOT NULL` | `image/png` \| `image/jpeg` |
| `width` | `INTEGER` | `NOT NULL` | Image width in pixels |
| `height` | `INTEGER` | `NOT NULL` | Image height in pixels |
| `channels` | `INTEGER` | `NOT NULL` | Channel count (e.g., 3 or 4) |
| `has_ground_truth` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | `FALSE` for unannotated user uploads |
| `processing_status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'pending'` | `pending` \| `processing` \| `completed` \| `failed` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Creation timestamp |

- **Indexes**: `idx_drawings_source_type` on `(source_type)`, `idx_drawings_status` on `(processing_status)`.

### 3. `drawing_samples`
Links FloorPlanCAD-sourced drawings to their dataset metadata.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PRIMARY KEY` | Sample record ID |
| `drawing_id` | `UUID` | `UNIQUE, NOT NULL, FK -> drawings.id ON DELETE CASCADE` | Associated drawing |
| `sample_id` | `VARCHAR(128)` | `UNIQUE, NOT NULL` | FloorPlanCAD / FiftyOne sample identifier |
| `dataset_name` | `VARCHAR(128)` | `NOT NULL DEFAULT 'Voxel51/FloorPlanCAD'` | Source dataset identifier |
| `split` | `VARCHAR(32)` | `NOT NULL DEFAULT 'test'` | Dataset split |
| `source_metadata` | `JSONB` | `NOT NULL DEFAULT '{}'` | Raw FiftyOne metadata (filepath, tags) |
| `ingested_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Ingestion timestamp |

### 4. `drawing_objects`
Extracted architectural objects/regions. Preserves `original_label` separately from `current_label` and distinguishes `ground_truth` from `prediction`.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PRIMARY KEY` | Object ID |
| `drawing_id` | `UUID` | `NOT NULL, FK -> drawings.id ON DELETE CASCADE` | Parent drawing |
| `class_id` | `INTEGER` | `NOT NULL, FK -> annotation_classes.id` | Current effective class |
| `original_label` | `VARCHAR(64)` | `NOT NULL` | Immutable original class label |
| `current_label` | `VARCHAR(64)` | `NOT NULL` | Current displayed label (updated on correction) |
| `annotation_source` | `VARCHAR(32)` | `NOT NULL` | `ground_truth` \| `prediction` |
| `source_sample_id` | `VARCHAR(128)` | `NULL` | Preserved FloorPlanCAD sample ID |
| `bbox_x` | `DOUBLE PRECISION` | `NOT NULL` | Normalized top-left X `[0, 1]` |
| `bbox_y` | `DOUBLE PRECISION` | `NOT NULL` | Normalized top-left Y `[0, 1]` |
| `bbox_w` | `DOUBLE PRECISION` | `NOT NULL` | Normalized width `(0, 1]` |
| `bbox_h` | `DOUBLE PRECISION` | `NOT NULL` | Normalized height `(0, 1]` |
| `mask_data` | `JSONB` | `NULL` | Optional polygon points or RLE/mask metadata |
| `confidence` | `DOUBLE PRECISION` | `NULL` | Model confidence (`NULL` for ground truth) |
| `is_corrected` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Whether manually corrected |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Extraction timestamp |

- **Indexes**: `idx_drawing_objects_drawing_id` on `(drawing_id)`, `idx_drawing_objects_class` on `(drawing_id, current_label)`.

### 5. `revisions`
Tracks synthetic Revision A / Revision B drawings and their relationships.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PRIMARY KEY` | Revision record ID |
| `pair_key` | `VARCHAR(128)` | `NOT NULL` | Groups a Rev A / Rev B pair (e.g., `pair_001`) |
| `revision_label` | `VARCHAR(32)` | `NOT NULL` | `A` \| `B` |
| `drawing_id` | `UUID` | `NOT NULL, FK -> drawings.id ON DELETE CASCADE` | Drawing for this revision |
| `parent_revision_id` | `UUID` | `NULL, FK -> revisions.id` | Points to Revision A when `revision_label = 'B'` |
| `is_synthetic` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` | Always `TRUE` for FloorPlanCAD synthetic pairs |
| `manifest_path` | `TEXT` | `NULL` | Path to change manifest JSON (for Rev B / pair) |
| `notes` | `TEXT` | `NULL` | Human-readable revision description |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Registration timestamp |

- **Indexes**: `idx_revisions_pair_key` on `(pair_key, revision_label)`.

### 6. `revision_diffs`
Stores object-level and supporting image-level comparison results between Revision A and Revision B.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PRIMARY KEY` | Diff record ID |
| `comparison_id` | `UUID` | `NOT NULL` | Groups all diff items from one comparison run |
| `revision_a_id` | `UUID` | `NOT NULL, FK -> revisions.id ON DELETE CASCADE` | Baseline revision |
| `revision_b_id` | `UUID` | `NOT NULL, FK -> revisions.id ON DELETE CASCADE` | Target revision |
| `change_type` | `VARCHAR(32)` | `NOT NULL` | `added` \| `removed` \| `moved` \| `modified_region` |
| `object_class` | `VARCHAR(64)` | `NOT NULL` | Class label (or `region` for image-level diff) |
| `source_object_a_id` | `UUID` | `NULL, FK -> drawing_objects.id` | Matched/removed object in Rev A |
| `source_object_b_id` | `UUID` | `NULL, FK -> drawing_objects.id` | Matched/added object in Rev B |
| `bbox_x` | `DOUBLE PRECISION` | `NOT NULL` | Normalized X of change region |
| `bbox_y` | `DOUBLE PRECISION` | `NOT NULL` | Normalized Y of change region |
| `bbox_w` | `DOUBLE PRECISION` | `NOT NULL` | Normalized W of change region |
| `bbox_h` | `DOUBLE PRECISION` | `NOT NULL` | Normalized H of change region |
| `iou_score` | `DOUBLE PRECISION` | `NULL` | IoU between matched A and B boxes |
| `displacement_px` | `DOUBLE PRECISION` | `NULL` | Centroid displacement in pixels (for `moved`) |
| `overlay_path` | `TEXT` | `NULL` | Path to generated difference overlay image |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Comparison timestamp |

- **Indexes**: `idx_revision_diffs_comparison` on `(comparison_id)`, `idx_revision_diffs_pair` on `(revision_a_id, revision_b_id)`.

### 7. `corrections`
Immutable audit trail for manual annotation edits.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PRIMARY KEY` | Correction audit ID |
| `object_id` | `UUID` | `NOT NULL, FK -> drawing_objects.id ON DELETE CASCADE` | Corrected object |
| `drawing_id` | `UUID` | `NOT NULL, FK -> drawings.id ON DELETE CASCADE` | Parent drawing |
| `original_value` | `JSONB` | `NOT NULL` | Snapshot before correction (e.g., `{"label": "chair"}`) |
| `corrected_value` | `JSONB` | `NOT NULL` | New value (e.g., `{"label": "sofa"}`) |
| `user_identity` | `VARCHAR(128)` | `NOT NULL DEFAULT 'local-engineer'` | Local/default POC user identity |
| `notes` | `TEXT` | `NULL` | Optional reviewer reason |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Correction timestamp |

- **Indexes**: `idx_corrections_drawing_id` on `(drawing_id, created_at DESC)`, `idx_corrections_object_id` on `(object_id)`.

### 8. `processing_jobs`
Tracks ingestion, upload processing, and revision comparison jobs.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `id` | `UUID` | `PRIMARY KEY` | Job ID |
| `job_type` | `VARCHAR(32)` | `NOT NULL` | `dataset_ingestion` \| `drawing_upload` \| `revision_compare` |
| `target_id` | `UUID` | `NULL` | Associated `drawing_id` or `comparison_id` |
| `status` | `VARCHAR(32)` | `NOT NULL DEFAULT 'pending'` | `pending` \| `processing` \| `completed` \| `failed` |
| `error_message` | `TEXT` | `NULL` | Readable error message on failure |
| `logs` | `JSONB` | `NOT NULL DEFAULT '[]'` | Basic timestamped log entries |
| `retry_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Number of retries attempted |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Job creation time |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Last status update time |

- **Indexes**: `idx_processing_jobs_status` on `(status, created_at DESC)`.

## Supplementary Engineering Drawing Entities (Supplementary Pack Only)

Used **exclusively** for `source_type = 'supplementary'` drawings; never populated from FloorPlanCAD.

- **`title_blocks`**: `id (UUID PK)`, `drawing_id (UUID FK -> drawings.id)`, `drawing_number`, `title`, `revision_code`, `author`, `drawn_date`, `scale`.
- **`bom_items`**: `id (UUID PK)`, `drawing_id (UUID FK -> drawings.id)`, `item_number`, `part_name`, `quantity`, `material`, `notes`.
- **`annotations`**: `id (UUID PK)`, `drawing_id (UUID FK -> drawings.id)`, `annotation_type` (`dimension` \| `gdt` \| `note`), `text_value`, `bbox_x`, `bbox_y`, `bbox_w`, `bbox_h`.
