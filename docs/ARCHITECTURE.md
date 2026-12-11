# System Architecture: CAD & Engineering Drawing Analyzer

## 1. Overview & Modular Monolith Design

The **CAD & Engineering Drawing Analyzer** is a local Proof-of-Concept (POC) web application built as a **modular monolith** with strict separation between the frontend SPA and backend REST API:

- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, and Tailwind CSS. Communicates exclusively with the backend over `/api/v1/*` JSON/multipart REST endpoints via Axios (`frontend/src/services/api.ts`).
- **Backend (`backend/`)**: Python FastAPI modular monolith (`backend/app/main.py`), organized into cleanly separated layers:
  - `api/` — FastAPI route handlers (`health`, `jobs`, `dataset`, `drawings`, `objects`, `revisions`, `corrections`, `supplementary`, `dashboard`).
  - `schemas/` — Pydantic v2 request/response contracts.
  - `models/` — SQLAlchemy 2.0 ORM models backed by Supabase (PostgreSQL via `DATABASE_URL`).
  - `services/` — Domain logic for dataset/upload ingestion, coordinate conversion & annotation parsing, OpenCV image processing, IoU revision comparison, and annotation corrections.
  - `workers/` — Job status/checkpoints, atomic extraction claims, heartbeats, and restart discovery backed by `processing_jobs`, with response background tasks as the fast path.

No microservices, message brokers (Redis/Celery), Kubernetes, or enterprise auth layers are used, keeping the POC simple, deterministic, and easy to run locally.

```
┌──────────────────────────────────┐       REST (/api/v1/*)       ┌───────────────────────────────────┐
│        Frontend (Vite/React)     │ ◄──────────────────────────► │      Backend (FastAPI Monolith)   │
│  Dashboard │ Dataset │ Viewer    │                              │  api/ -> services/ -> models/     │
│  Upload    │ Revisions │ Audit   │                              └────────┬─────────────────┬────────┘
│  Supplementary Demo              │                                       │                 │
└──────────────────────────────────┘                                       ▼                 ▼
                                                            ┌──────────────────┐   ┌──────────────────┐
                                                            │ Supabase (PG)    │   │ Local Storage    │
                                                            │ DATABASE_URL     │   │ originals/       │
                                                            │ 12 app tables    │   │ processed/       │
                                                            └──────────────────┘   │ overlays/        │
                                                                                   └──────────────────┘
```

---

## 2. FloorPlanCAD Ingestion & 30-Class Taxonomy

- **Ingestion (`backend/app/services/ingestion/floorplancad_loader.py`)**:
  - Supports `local_subset` (`sample_data/floorplancad_subset/`) for deterministic offline testing and `huggingface` (`fiftyone.utils.huggingface.load_from_hub("Voxel51/FloorPlanCAD", max_samples=limit)`).
  - Extracts `width`, `height`, and `channels` using Pillow/OpenCV (`backend/app/services/image_processing/io.py`).
  - Parses `ground_truth.detections` via `annotation_parser.py`, recording `annotation_source = "ground_truth"` and `drawings.has_ground_truth = True`.
  - Ground-truth annotations are **never** labeled or misrepresented as model predictions.
  - Missing, corrupt, or invalid samples are logged and skipped without crashing the ingestion batch.
- **30-Class Taxonomy (`backend/app/core/classes.py`, seeded into `annotation_classes`)**:
  - 28 *thing* classes across `doors_windows`, `furniture`, `appliances_fixtures`, and `architectural_elements`.
  - 2 *stuff* classes (`wall`, `parking`) in `structure`.
  - Each class has a canonical `id` (1–30), `category_group`, `is_stuff` flag, and hex `display_color`.

---

## 3. Normalized-to-Pixel Coordinate Mapping

FloorPlanCAD supplies normalized bounding boxes `[x, y, w, h]` in `[0, 1]` relative to image dimensions `(W, H)`.

- **Clamping & Conversion (`backend/app/services/extraction/coordinates.py`)**:
  1. `clamp_normalized_bbox(x, y, w, h)` clamps origins and extents to `[0.0, 1.0]` so out-of-bounds or negative coordinates never produce invalid boxes.
  2. `normalized_to_pixel_bbox(x, y, w, h, image_width, image_height)` maps normalized coordinates to integer pixel rectangles `(x_px, y_px, w_px, h_px)` clamped within `[0, W] × [0, H]`.
  3. Segmentation masks (`mask_data`) are preserved when supplied and gracefully omitted (`null`) when absent.

---

## 4. OpenCV Processing & Difference Overlay Generation

All image-processing routines live in `backend/app/services/image_processing/`:

- **Image Reading & Validation (`io.py`)**: Validates PNG/JPEG headers with Pillow (`probe.verify()` + `img.load()`), rejects empty/corrupt/unsupported files (`400`/`415`), and extracts `(width, height, channels)`.
- **Alignment (`alignment.py`)**: `align_revision_images` checks aspect-ratio compatibility (rejecting incompatible dimensions with `400`), resizes Revision B if slightly scaled, and estimates translational shifts via `cv2.phaseCorrelate` + `cv2.warpAffine` when shifted.
- **Supporting Pixel Differencing (`differencing.py`)**: `compute_pixel_diff_regions` runs `cv2.absdiff` on grayscale images, thresholds (`threshold=25`), dilates, and extracts external contours above `min_area_px`. Used strictly as supporting evidence (`modified_region`) where no semantic object diff already overlaps.
- **Composite Difference Overlay (`overlay.py`)**: `render_difference_overlay` renders color-coded semi-transparent regions and borders onto Revision B (green = `added`, red = `removed`, amber = `moved` with displacement arrow, cyan = `modified_region`) and writes a PNG to `STORAGE_ROOT/overlays/{comparison_id}.png`.

---

## 5. IoU Revision Comparison Algorithm

Implemented in `backend/app/services/revision_diff/`:

1. **Class-Aware Partitioning (`matcher.py`)**: Objects from Revision A and Revision B are grouped by `current_label` so objects of different classes never match across classes.
2. **Pairwise IoU & Displacement (`iou.py`)**: For each same-class pair `(a, b)`, computes `IoU(box_A, box_B)` and Euclidean centroid displacement `d_px` in pixels.
3. **Greedy 1-to-1 Assignment**: Candidate pairs with `IoU >= iou_match_threshold` (default `0.30`) are sorted by descending IoU (tie-broken by ascending `d_px`) and matched 1-to-1.
4. **Change Classification**:
   - `unchanged`: Matched pair with `IoU >= iou_unchanged_threshold` (default `0.85`) and `d_px <= move_threshold_px` (default `10.0` px) — omitted from diff rows.
   - `moved`: Matched pair with `IoU >= 0.30` that exceeded movement/IoU thresholds.
   - `removed`: Unmatched Revision A object.
   - `added`: Unmatched Revision B object.
   - `modified_region`: Supporting OpenCV `absdiff` region not overlapping any semantic diff (`IoU < 0.15`).

---

## 6. Database Schema (Supabase / PostgreSQL)

Managed via SQLAlchemy 2.0 and Alembic (`backend/alembic/versions/`):

| Table | Purpose |
|---|---|
| `annotation_classes` | 30 canonical FloorPlanCAD classes (`name`, `category_group`, `is_stuff`, `display_color`) |
| `drawings` | Unified drawing metadata (`source_type` in `floorplancad \| user_upload \| supplementary`, `has_ground_truth`, dimensions, `processing_status`) |
| `drawing_samples` | FloorPlanCAD provenance (`sample_id`, `dataset_name`, `split`, `source_metadata`) |
| `drawing_objects` | Extracted objects (`original_label` preserved, `current_label` mutable, `annotation_source`, normalized bbox, `mask_data`, `is_corrected`) |
| `revisions` | Synthetic Revision A / B records (`pair_key`, `revision_label`, `is_synthetic`, `manifest_path`) |
| `revision_diffs` | Comparison results (`comparison_id`, `change_type`, `iou_score`, `displacement_px`, `overlay_path`) |
| `corrections` | Immutable append-only audit trail (`original_value`, `corrected_value`, `user_identity`, `notes`) |
| `processing_jobs` | Job status, logs, retry count, saved request mode/checkpoints, step progress and heartbeat timestamp |
| `revision_comparison_metadata` | Alignment status and title-block/BOM/annotation comparison reports |
| `title_blocks`, `bom_items`, `annotations` | Isolated supplementary engineering drawing metadata (never populated from FloorPlanCAD) |

---

## 7. Local Filesystem Storage Separation

`STORAGE_ROOT` (default `./storage`) separates original inputs from derived artifacts (`backend/app/core/storage.py`):

- `STORAGE_ROOT/originals/` — Original dataset/sample images and user-uploaded PNG/JPG/PDF/SVG/DXF/STEP files.
- `STORAGE_ROOT/processed/` — Rendered sheets, high-resolution crops/tiles and other intermediate outputs.
- `STORAGE_ROOT/overlays/` — Generated composite revision comparison PNGs (`{comparison_id}.png`).

---

## 8. Dataset Limitations & Honest Data Handling

- **No Title Blocks, BOMs, Dimensions, or GD&T in FloorPlanCAD**: `Voxel51/FloorPlanCAD` is an architectural symbol-spotting dataset. The system never fabricates or assumes title-block, BOM, or GD&T data from FloorPlanCAD drawings. Supplementary engineering drawing features are strictly isolated in `sample_data/supplementary_drawings/`, dedicated ORM tables, and `/api/v1/supplementary/*` endpoints.
- **No Historical Revision Pairs in FloorPlanCAD**: Revision A / Revision B pairs are explicitly synthetic (`revisions.is_synthetic = True`), backed by deterministic manifests in `sample_data/change_manifests/`.
- **Dataset Licensing**: `Voxel51/FloorPlanCAD` is subject to its upstream dataset license and terms of use on Hugging Face / FiftyOne.

---

## 9. Post-MVP Extensions

- Specialized CAD symbol models and measured industrial-drawing accuracy beyond the existing Gemini inference path.
- DWG parsing and additional CAD entity types beyond the supported PDF/SVG/DXF/STEP paths.
- A dedicated distributed worker queue for multi-instance deployment and larger batch workloads.
- Multi-user authentication and role-based review sign-off.

## 10. Current Multi-format, Hybrid and STEP Implementation

`services/ingestion/vector_parser.py` parses multi-page PDF, SVG, DXF and STEP/STP uploads. PDF pages retain programmatic text bounds and rotation. PDF/vector inputs are rendered into per-sheet PNG previews while preserving their originals. `image_processing/tiling.py` detects table grids, generates title-block/BOM crops and overlapping high-resolution tiles, and maps crop-local boxes back to normalized sheet coordinates. `extraction/hybrid_extractor.py` combines programmatic records with selective Gemini calls. The Gemini client implements bounded retries and honors `Retry-After` for throttled requests.

STEP assembly parsing is handled by `ingestion/step_assembly.py`. Product-definition references are resolved through product-definition formations to PRODUCT records. NEXT_ASSEMBLY_USAGE_OCCURRENCE references establish actual parent-child relationships; repeated occurrences are counted per parent. Independent products remain separate roots. Shared subassemblies are expanded per parent; missing references and cycles are rejected. Expanded BOMs are limited to 10,000 rows and 100 hierarchy levels. This supports conventional explicit assembly references rather than inferring a hierarchy from the order of PRODUCT statements.

The original STEP file is served through `/api/v1/drawings/{id}/original`, restricted to uploaded STEP files within managed storage. `StepViewer.tsx` uses Open CASCADE (`occt-import-js`) in a Web Worker to tessellate the original B-rep into indexed meshes, then displays them with Three.js and OrbitControls. Engineers can rotate, pan, zoom, fit/reset and isolate a component. Meshes retain their source placement and available component colors. Resources and workers are disposed when navigating away. Unsupported or geometry-free STEP files display a clear error. Other drawing formats continue using the existing 2D canvas.

`revision_diff/metadata_diff.py` compares title-block fields, hierarchical BOM records and spatial annotations alongside the existing image/object diff. Engineering fields can be overridden through the supplementary endpoints and Drawing Details UI; the corrections table records entity type, entity reference, user identity and before/after values. These tables also store user-uploaded engineering extraction results; they are not restricted to the supplementary sample pack.

`STORAGE_ROOT/processed/` now contains rendered sheets and extraction crops/tiles, in addition to other intermediate outputs. `revision_comparison_metadata` stores persisted metadata/BOM reports and alignment status.

## 11. Checkpointed Job Recovery After Restart

`workers/recovery.py` starts with the API lifespan and polls the existing `processing_jobs` table every two seconds. Committed pending extraction jobs and processing jobs with a heartbeat older than 30 seconds are discovered without relying on the original HTTP request. Both the normal response background task and recovery path use the same atomic claim, preventing simultaneous execution of the same pending job. A separate heartbeat renews the lease every five seconds while a long AI request is running.

The job's extraction mode is saved in `checkpoints.request`; checkpoint data and completed steps survive restarts. The recovery path reuses completed extraction steps and current server credentials, without persisting API keys in job records. Failed jobs require explicit retry, preserving their failure information. Temporary database outages are retried by the discovery loop; they do not block API startup. The UI continues polling the original job ID.

This local POC is intended for one API process and provides at-least-once execution, not exactly-once AI calls. A call interrupted before checkpoint persistence may repeat. Original input files and the database must survive the restart. Synchronous uploads, dataset ingestion and comparisons remain request-driven; automatic checkpoint recovery applies to asynchronous hybrid engineering extraction. A dedicated distributed queue and stronger fencing across prolonged network partitions remain deployment-scale extensions.
