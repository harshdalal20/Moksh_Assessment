# Phase 0 Research: CAD & Engineering Drawing Analyzer

**Feature**: `001-cad-drawing-analyzer` | **Date**: 2026-12-09

## 1. Interactive Drawing Viewer (Pan, Zoom, Overlays)

- **Decision**: Implement a custom React + TypeScript `DrawingCanvas` component using an HTML `<img>` layered with an aligned `<svg>` overlay inside a CSS-transformed viewport container (wheel zoom, pointer drag pan, reset/fit controls, and programmatic pan-to-box).
- **Rationale**: Floor-plan images are raster PNG/JPGs with normalized `[0, 1]` bounding boxes and optional polygon/bitmap masks. A lightweight SVG-over-image container maps normalized boxes directly via `x * width`, `y * height`, `w * width`, `h * height` with crisp vector borders, click hit-testing, and zero third-party canvas-library lock-in.
- **Alternatives Considered**:
  - *Konva / Fabric.js*: Adds heavy imperative canvas state management and bundle size unnecessary for read-only overlays + click selection.
  - *OpenSeadragon*: Optimized for multi-gigapixel tiled pyramidal images, overkill for FloorPlanCAD PNGs.

## 2. Frontend HTTP Client, Routing, and Testing

- **Decision**: Use `axios` (wrapped in `frontend/src/services/api.ts`) with `react-router-dom` for page navigation, and `vitest` + `@testing-library/react` + `jsdom` for component and service tests.
- **Rationale**: `axios` provides clean multipart upload progress, typed responses, and centralized error normalization for readable UI error states. `vitest` integrates natively with Vite.
- **Alternatives Considered**:
  - *Native Fetch*: Viable, but requires boilerplate for upload progress and consistent JSON error extraction.
  - *Jest*: Slower ESM/Vite configuration compared to Vitest.

## 3. Backend ORM, Migrations, and Background Processing

- **Decision**: Use FastAPI + Pydantic v2 + SQLAlchemy 2.0 (synchronous `psycopg` v3 driver) + Alembic for schema migrations, and FastAPI `BackgroundTasks` backed by the `processing_jobs` table in Supabase (PostgreSQL) for asynchronous tasks.
- **Rationale**: Constitution Principles VII and VIII require a modular monolithic FastAPI backend without Redis/Celery unless demonstrated necessary. FastAPI `BackgroundTasks` with a `processing_jobs` table in Supabase (PostgreSQL) provides status tracking (`pending`, `processing`, `completed`, `failed`), basic logs, error messages, and retry support with zero extra broker infrastructure.
- **Alternatives Considered**:
  - *Celery + Redis*: Explicitly deferred by Constitution Principle VII for this local POC.

## 4. Dataset Ingestion (`Voxel51/FloorPlanCAD`)

- **Decision**: Support two ingestion modes in `backend/app/services/ingestion/`:
  1. **Primary Hub Mode**: `fiftyone.utils.huggingface.load_from_hub("Voxel51/FloorPlanCAD")` with a configurable `limit` (default 50, max 200) to avoid downloading/loading all 5,308 samples at once.
  2. **Local Subset Mode**: Ingesting pre-exported samples + JSON annotations from `sample_data/floorplancad_subset/` for deterministic offline development and automated Pytest runs.
- **Rationale**: Downloading from Hugging Face requires network access and time; supporting a local subset directory ensures CI/Pytest and offline demos work deterministically while preserving the exact FiftyOne `ground_truth.detections` schema.
- **Alternatives Considered**:
  - *Hugging Face `datasets` library directly without FiftyOne*: The `Voxel51/FloorPlanCAD` repo is structured for FiftyOne (`load_from_hub`); using FiftyOne matches the dataset card's documented integration.

## 5. Revision Comparison Algorithm

- **Decision**: Implement a two-stage comparison in `backend/app/services/revision_diff/`:
  1. **Optional Image Alignment**: Check dimensions; if mismatched or slightly shifted, apply OpenCV ECC / ORB homography alignment (or resize/pad validation) and record alignment metadata.
  2. **Semantic Object Matching (Primary)**: Group objects by `class_name` (and optionally allow cross-class matching only if flagged, defaulting to same-class matching). Compute pairwise IoU between Revision A and Revision B pixel/normalized boxes. Solve one-to-one greedy/Hungarian matching:
     - Matched pair with `IoU >= iou_unchanged_threshold` (default `0.85`) and centroid shift `<= move_threshold_px` (default `10px`): **unchanged**.
     - Matched pair with `IoU >= iou_match_threshold` (default `0.30`) and centroid shift `> move_threshold_px` (or `IoU < 0.85`): **moved**.
     - Unmatched Revision B object: **added**.
     - Unmatched Revision A object: **removed**.
  3. **Supporting Pixel Differencing (Secondary)**: Compute OpenCV `absdiff` + morphological thresholding to highlight pixel-level changed contours as a supporting visual overlay (`modified_region` only when corroborated by overlapping geometry change, never as sole semantic truth).
- **Rationale**: Pixel differencing alone cannot distinguish a moved door from an added wall or noise; IoU-based object matching provides deterministic, manifest-verifiable semantic diffs.
- **Alternatives Considered**:
  - *Pure OpenCV pixel diff*: Rejected because it cannot classify added/removed/moved architectural objects reliably.

## 6. Local File Storage Layout

- **Decision**: Store files on the local filesystem under a configurable `STORAGE_ROOT` (default `./storage/`), strictly separated into:
  - `storage/originals/` (uploaded PNG/JPGs and copied/referenced dataset images)
  - `storage/processed/` (aligned or normalized working images)
  - `storage/overlays/` (generated revision difference overlay PNGs)
- **Rationale**: Satisfies Constitution Principle IX and avoids bloating Supabase (PostgreSQL) with binary blobs.
