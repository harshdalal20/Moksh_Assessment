# Implementation Plan: CAD & Engineering Drawing Analyzer

**Branch**: `001-cad-drawing-analyzer` | **Date**: 2026-12-09 | **Spec**: [spec.md](file:///c:/Users/dpdll/OneDrive/Desktop/Moksh_Assessment/specs/001-cad-drawing-analyzer/spec.md)

**Input**: Feature specification from `/specs/001-cad-drawing-analyzer/spec.md`

## Summary

Build a local Proof of Concept (POC) full-stack web application for analyzing architectural CAD floor-plan drawings using `Voxel51/FloorPlanCAD` as the primary dataset. The system uses a modular monolithic FastAPI backend with Supabase (PostgreSQL via `DATABASE_URL`) and local filesystem storage, paired with an independent React + TypeScript + Tailwind CSS frontend. It supports ingesting a FloorPlanCAD subset via FiftyOne/Hugging Face (with a deterministic local subset fallback), uploading PNG/JPG drawings, extracting and visualizing 30-class ground-truth annotations (bounding boxes, masks, counts, class filtering, pan/zoom), comparing synthetic Revision A / Revision B pairs using class-aware IoU matching and OpenCV difference overlays, recording manual annotation corrections with audit history, and demonstrating supplementary engineering drawing fields separately.

## Technical Context

**Language/Version**: Python 3.11+ (backend), TypeScript 5+ / React 18+ (frontend)
**Primary Dependencies**:
- Backend: FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `psycopg[binary]`, OpenCV (`opencv-python`), Pillow, NumPy, `fiftyone`, `python-multipart`
- Frontend: React, TypeScript, Vite, Tailwind CSS, `react-router-dom`, `axios`
**Storage**: Supabase (PostgreSQL via `DATABASE_URL` in `.env`; metadata, objects, revisions, diffs, corrections, jobs) + local filesystem (`STORAGE_ROOT/originals/`, `processed/`, `overlays/`)
**Testing**: Pytest + `httpx` (`TestClient`) for backend; Vitest + `@testing-library/react` for frontend
**Target Platform**: Local development (Windows/Linux/macOS) connected to Supabase PostgreSQL via `DATABASE_URL`
**Project Type**: Web application (separate `frontend/` and `backend/` directories)
**Performance Goals**: Interactive pan/zoom rendering at 60fps for single-page floor-plan PNGs; synchronous or background-task ingestion of 50-sample subset and single-pair revision comparison completing within seconds locally
**Constraints**: Local POC only; no microservices, no Redis/Celery, no enterprise auth/RBAC, no mandatory model training or LLM APIs; ground-truth annotations never labeled as predictions
**Scale/Scope**: 50–200 FloorPlanCAD samples for local dev, 30 annotation classes, synthetic Revision A/B pairs in `sample_data/`, 7 frontend pages

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I. POC-First Development**: PASS — Uses simple REST endpoints, synchronous/FastAPI `BackgroundTasks`, and custom SVG-over-image viewer.
- **II. Requirement Completeness**: PASS — Every FR (`FR-001`–`FR-035`) maps to frontend pages, backend services, DB tables, and tests.
- **III. Dataset Accuracy**: PASS — `annotation_source` explicitly distinguishes `ground_truth` from `prediction`.
- **IV. Honest Data Handling**: PASS — Supplementary title-block/BOM/dimension/GD&T features are isolated to `source_type = 'supplementary'` and `sample_data/supplementary_drawings/`.
- **V. Revision Data Accuracy**: PASS — `revisions.is_synthetic` defaults `TRUE`, linked to `sample_data/change_manifests/`.
- **VI. Separation of Concerns**: PASS — Clear layering: `api/` -> `services/` -> `models/`/`schemas/` in backend; `pages/` -> `features/`/`components/` -> `services/` in frontend.
- **VII. Simple Architecture**: PASS — Modular monolithic FastAPI; no Redis, Celery, or microservices.
- **VIII. Database Simplicity**: PASS — Direct SQLAlchemy 2.0 models over 8 core tables (+3 supplementary tables).
- **IX. File Storage**: PASS — Local filesystem separated into `originals/`, `processed/`, and `overlays/`.
- **X. Error Handling**: PASS — Standardized JSON error schema, `processing_jobs` table, and readable UI error banners.
- **XI. Testability**: PASS — Pure Python modules for coordinate conversion, annotation parsing, IoU matching, and OpenCV alignment/diffing.
- **XII. Documentation**: PASS — Plan includes `README.md` and `docs/ARCHITECTURE.md` updates.
- **XIII. Development Simplicity**: PASS — Local/default user identity (`local-engineer`), basic file validation only.
- **XIV. Code Quality**: PASS — Typed Pydantic/TypeScript schemas, modular services.
- **XV. Existing Folder Structure**: PASS — Preserves exact `frontend/`, `backend/`, `sample_data/`, `docs/`, `specs/`, `notebooks/` layout.
- **XVI–XVII. Traceability & Incremental Development**: PASS — Supports phased implementation with deterministic test data.

*Post-Design Re-Check*: All Phase 1 artifacts (`data-model.md`, `contracts/openapi-summary.md`, `quickstart.md`) adhere to all 17 principles with zero violations.

## 1. Project Directory Structure

Preserves the existing repository layout without relocating or duplicating directories:

```text
Moksh_Assessment/
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/       # Shared UI primitives (Layout, StatusBadge, ErrorBanner, EmptyState, DrawingCanvas)
│   │   ├── features/         # Feature modules (dataset, viewer, upload, analysis, revisions, corrections, supplementary)
│   │   ├── pages/            # Route-level pages (DashboardPage, DatasetBrowserPage, DrawingViewerPage, etc.)
│   │   ├── services/         # Typed Axios API client & domain service wrappers
│   │   ├── types/            # TypeScript interfaces matching backend schemas
│   │   ├── App.tsx
│   │   └── main.tsx
│   ├── tests/                # Vitest + React Testing Library specs
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── api/              # FastAPI routers (health, dashboard, dataset, drawings, objects, revisions, corrections, jobs, supplementary)
│   │   ├── core/             # Config (pydantic-settings), DB session, logging, storage paths, class taxonomy constants
│   │   ├── models/           # SQLAlchemy 2.0 ORM models
│   │   ├── schemas/          # Pydantic v2 request/response schemas
│   │   ├── services/
│   │   │   ├── ingestion/    # FloorPlanCAD FiftyOne/local subset loader & PNG/JPG upload handler
│   │   │   ├── extraction/   # Ground-truth parser, normalized->pixel converter, class counter
│   │   │   ├── image_processing/ # OpenCV/Pillow reading, alignment, absdiff, overlay rendering
│   │   │   ├── revision_diff/    # IoU calculation, 1-to-1 matching, added/removed/moved classifier, report builder
│   │   │   └── corrections/  # Original preservation, label update, audit trail queries
│   │   ├── workers/          # FastAPI BackgroundTasks runner + job state/log updater
│   │   └── main.py           # FastAPI app factory, CORS, router registration
│   ├── alembic/              # Database migrations
│   ├── tests/                # Pytest unit & API integration tests
│   └── requirements.txt
├── sample_data/
│   ├── floorplancad_subset/  # Deterministic sample PNGs + ground_truth JSONs for offline/CI tests
│   ├── synthetic_revision_a/ # Baseline synthetic Revision A images & annotations
│   ├── synthetic_revision_b/ # Modified synthetic Revision B images & annotations
│   ├── change_manifests/     # Expected added/removed/moved JSON manifests per pair
│   ├── supplementary_drawings/ # Separate engineering drawings + title-block/BOM/GD&T JSON
│   └── expected_annotations/ # Expected parsed outputs for test assertions
├── docs/
│   └── ARCHITECTURE.md
├── specs/
│   └── 001-cad-drawing-analyzer/
├── notebooks/
├── README.md
└── .env.example
```

## 2. System Architecture

The system is a **modular monolith** with strict frontend/backend separation:
- **Frontend (`frontend/`)**: React + TypeScript SPA served by Vite, communicating exclusively over REST JSON/multipart APIs (`/api/v1/*`).
- **Backend (`backend/`)**: Single FastAPI application handling request validation (Pydantic), dataset ingestion, file uploads, OpenCV/Pillow image processing, annotation extraction, IoU-based revision diffing, correction persistence, and SQLAlchemy database operations.
- **Database**: Supabase (PostgreSQL) stores all structured metadata, normalized coordinates, revision relationships, diff results, correction audit logs, and job states.
- **File Storage**: Local filesystem (`STORAGE_ROOT`) stores original images (`originals/`), aligned/working images (`processed/`), and difference overlays (`overlays/`).

## 3. Frontend Implementation Plan

All pages share a persistent navigation shell (`AppLayout`) with links to Dashboard, Dataset Browser, Upload Drawing, Revision Comparison, Corrections Audit, and Supplementary Demo.

### A. Dashboard (`DashboardPage`)
- **Components**: `SummaryMetricCard`, `RecentComparisonsTable`, `StatusBadge`, `ErrorBanner`.
- **API Dependencies**: `GET /api/v1/dashboard/summary`.
- **State**: `summary` data, `loading`, `error`.
- **Interactions**: Click metric cards to navigate to filtered views; click a recent comparison row to open its report.
- **States**: Skeleton/spinner while loading; empty state prompting dataset ingestion or upload when counts are 0; retryable error banner on API failure.

### B. Dataset Browser (`DatasetBrowserPage`)
- **Components**: `IngestSubsetModal` / trigger bar, `SampleCardGrid`, `SampleMetadataRow`, `ClassFilterSelect`.
- **API Dependencies**: `GET /api/v1/dataset/samples`, `POST /api/v1/dataset/ingest`, `GET /api/v1/classes`.
- **State**: `samples`, `total`, `pagination`, `selectedClassFilter`, `ingestJobStatus`, `loading`, `error`.
- **Interactions**: Trigger subset ingestion (`local_subset` or `huggingface` with limit), filter by class, click "Open Drawing" to route to `/drawings/:id`.
- **States**: Loading spinner during fetch/ingestion; empty state with "Ingest FloorPlanCAD Subset" CTA; error banner for network/ingestion failures.

### C. Drawing Viewer (`DrawingViewerPage`)
- **Components**: `DrawingCanvas` (image + SVG bounding-box/mask overlay + pan/zoom controls), `OverlayToolbar` (toggle boxes, masks, labels, reset zoom), `ClassFilterSidebar` (30-class checklist + counts), `ObjectInspectorPanel` (selected object details + quick-edit trigger).
- **API Dependencies**: `GET /api/v1/drawings/{id}`, `GET /api/v1/drawings/{id}/image`, `GET /api/v1/drawings/{id}/objects`, `GET /api/v1/drawings/{id}/objects/counts`.
- **State**: `drawing`, `objects`, `counts`, `visibleClasses` (Set), `showBoxes`, `showMasks`, `showLabels`, `selectedObjectId`, `zoomTransform` (`scale`, `x`, `y`), `loading`, `error`.
- **Interactions**: Wheel zoom, drag pan, fit-to-screen, toggle overlays, filter by class, click object in list -> pans/highlights box on canvas; click box on canvas -> highlights row in list; badge clearly displays `Ground Truth` vs `Unannotated Upload`.
- **States**: Loading overlay while image/objects load; explicit empty/info banner for unannotated user uploads (`has_ground_truth: false`); error state if drawing or image missing.

### D. Upload Drawing (`UploadDrawingPage`)
- **Components**: `FileDropzone` (PNG/JPG client-side extension/size pre-check), `UploadProgressBar`, `ProcessingJobTracker` (polls `GET /drawings/{id}/status` until `completed` or `failed`), `ErrorBanner`.
- **API Dependencies**: `POST /api/v1/drawings/upload`, `GET /api/v1/drawings/{id}/status`, `POST /api/v1/jobs/{jobId}/retry`.
- **State**: `selectedFile`, `uploadProgress`, `uploadedDrawing`, `jobStatus`, `error`.
- **Interactions**: Drag/select PNG or JPG, submit upload, watch status transitions, click "Retry" on failed job, click "Open in Viewer" when `completed`.
- **States**: Uploading progress state; empty/initial dropzone prompt; readable error state for invalid MIME/corrupted file (`400`/`415`).

### E. Object Analysis (`ObjectAnalysisPage` / integrated tab)
- **Components**: `ClassCountSummaryChart` / table, `CategoryGroupFilter`, `ObjectDataTable` (class, category group, source badge, normalized + pixel bbox, corrected indicator).
- **API Dependencies**: `GET /api/v1/drawings/{id}/objects`, `GET /api/v1/drawings/{id}/objects/counts`, `GET /api/v1/classes`.
- **State**: `objects`, `counts`, `selectedCategory`, `sortBy`, `loading`, `error`.
- **Interactions**: Filter by category group (`Doors`, `Windows`, `Furniture`, etc.) or class, sort by count, click row to jump to Drawing Viewer focused on that object.
- **States**: Loading skeleton; empty state when no objects exist (e.g., unannotated upload); error banner.

### F. Revision Comparison (`RevisionComparisonPage`)
- **Components**: `RevisionPairSelector` (clearly displays `Synthetic Pair` badge + manifest link), `ThresholdControls` (optional IoU / movement px), `SideBySideViewer` (Rev A, Rev B, Difference Overlay toggle), `DiffSummaryCards` (Added, Removed, Moved counts), `DiffItemsTable`.
- **API Dependencies**: `GET /api/v1/revisions`, `POST /api/v1/revisions/compare`, `GET /api/v1/revisions/comparisons/{id}`, `GET /api/v1/revisions/comparisons/{id}/overlay`.
- **State**: `pairs`, `selectedPair`, `comparisonReport`, `activeOverlayMode`, `selectedDiffId`, `comparing`, `error`.
- **Interactions**: Select synthetic pair (or Rev A & Rev B), run comparison, toggle between side-by-side and difference overlay, click a diff row (`added`/`removed`/`moved`) to highlight its bounding box.
- **States**: Loading/comparing spinner; empty state when no pairs are registered; error banner if alignment/comparison fails.

### G. Correction Interface (`CorrectionsPage` & Viewer Drawer)
- **Components**: `AnnotationEditForm` (30-class dropdown, notes, local user identity display), `OriginalVsCorrectedBadge`, `CorrectionAuditTable`.
- **API Dependencies**: `POST /api/v1/objects/{id}/corrections`, `GET /api/v1/drawings/{id}/corrections`, `GET /api/v1/corrections`.
- **State**: `selectedObject`, `correctedLabel`, `notes`, `auditHistory`, `submitting`, `error`.
- **Interactions**: Select object, choose new class label, submit correction, immediately see updated label/counts and new chronological audit entry with preserved `original_label`.
- **States**: Submitting spinner; empty state when no corrections have been recorded; validation error banner.

*(Supplementary View: `SupplementaryPage` — read-only tab displaying `sample_data/supplementary_drawings/` title blocks, BOM items, dimensions, and GD&T annotations with a prominent "Supplementary Engineering Sample — Not from FloorPlanCAD" banner.)*

## 4. Backend Implementation Plan

- **`ingestion/`**:
  - `floorplancad_loader.py`: Loads configurable subset (`limit`, default 50) via `fiftyone.utils.huggingface.load_from_hub("Voxel51/FloorPlanCAD")` or local `sample_data/floorplancad_subset/`. Validates image readability, extracts dimensions, copies/references file into `STORAGE_ROOT/originals/`, creates `drawings` + `drawing_samples` rows, logs & skips invalid samples.
  - `upload_handler.py`: Validates PNG/JPG MIME + magic bytes/Pillow verification, extracts `(width, height, channels)`, writes original to `STORAGE_ROOT/originals/`, creates `drawings` (`has_ground_truth=False`) + `processing_jobs`.
- **`extraction/`**:
  - `annotation_parser.py`: Parses FiftyOne `ground_truth.detections` (`label`, `bounding_box` `[x, y, w, h]`, optional `mask`), clamps out-of-bounds normalized values to `[0.0, 1.0]`, maps to seeded `annotation_classes` (all 30 classes), preserves `sample_id` and `annotation_source="ground_truth"`.
  - `coordinates.py`: Pure functions converting normalized `[x, y, w, h]` to pixel `[x1, y1, x2, y2]` and `[px_x, px_y, px_w, px_h]` using drawing `(width, height)`.
  - `counter.py`: Computes per-class and per-category-group object counts.
- **`image_processing/`**:
  - `io.py`: OpenCV/Pillow image reading and dimension/channel extraction.
  - `alignment.py`: Dimension check and optional OpenCV ORB/ECC alignment when Revision A and B have minor spatial shifts.
  - `differencing.py`: OpenCV `absdiff` + grayscale threshold + morphological contour extraction for supporting pixel-level difference signals.
  - `overlay.py`: Renders color-coded difference overlay PNGs (green = added, red = removed, amber = moved, blue/gray = supporting pixel diff) saved to `STORAGE_ROOT/overlays/`.
- **`revision_diff/`**:
  - `iou.py`: Pure IoU and box-centroid Euclidean distance functions.
  - `matcher.py`: Class-aware one-to-one matching and classification (`added`, `removed`, `moved`, `unchanged`).
  - `engine.py`: Orchestrates alignment, object matching, supporting pixel differencing, overlay generation, and `revision_diffs` persistence.
- **`corrections/`**:
  - `service.py`: Validates target class against `annotation_classes`, preserves `original_label`, updates `current_label` and `is_corrected=True` on `drawing_objects`, appends immutable row to `corrections` with `user_identity` (default `local-engineer`) and timestamp.
- **`workers/`**:
  - `job_runner.py`: Lightweight wrapper around FastAPI `BackgroundTasks` updating `processing_jobs` (`pending` -> `processing` -> `completed` | `failed`), appending structured log entries, and supporting `retry`.

## 5. API Design

Full endpoint specifications, request/response schemas, status codes, and error payloads are documented in [contracts/openapi-summary.md](file:///c:/Users/dpdll/OneDrive/Desktop/Moksh_Assessment/specs/001-cad-drawing-analyzer/contracts/openapi-summary.md). All routes are prefixed with `/api/v1` and grouped into:
- **Dataset**: `POST /dataset/ingest`, `GET /dataset/samples`, `GET /dataset/samples/{sample_id}`, `GET /dataset/samples/{sample_id}/annotations`
- **Drawings**: `POST /drawings/upload`, `GET /drawings`, `GET /drawings/{drawing_id}`, `GET /drawings/{drawing_id}/image`, `GET /drawings/{drawing_id}/status`
- **Objects**: `GET /drawings/{drawing_id}/objects`, `GET /drawings/{drawing_id}/objects/counts`, `GET /objects/{object_id}`, `GET /classes`
- **Revisions**: `GET /revisions`, `POST /revisions/pairs`, `POST /revisions/compare`, `GET /revisions/comparisons/{comparison_id}`, `GET /revisions/comparisons/{comparison_id}/overlay`
- **Corrections**: `POST /objects/{object_id}/corrections`, `GET /drawings/{drawing_id}/corrections`, `GET /corrections`
- **Jobs & Supplementary**: `GET /jobs/{job_id}`, `POST /jobs/{job_id}/retry`, `GET /supplementary/drawings`, `GET /supplementary/drawings/{drawing_id}`

## 6. Database Design

Full table definitions, data types, foreign keys, and indexes are documented in [data-model.md](file:///c:/Users/dpdll/OneDrive/Desktop/Moksh_Assessment/specs/001-cad-drawing-analyzer/data-model.md). Summary:
- **Core Tables**: `annotation_classes`, `drawings`, `drawing_samples`, `drawing_objects`, `revisions`, `revision_diffs`, `corrections`, `processing_jobs`.
- **Supplementary Tables (Supplementary Pack Only)**: `title_blocks`, `bom_items`, `annotations`.
- Normalized bounding boxes (`[0, 1]`) and image dimensions (`width`, `height`) are stored in Supabase (PostgreSQL); original and overlay images remain on the local filesystem.

## 7. Revision Difference Algorithm

Implemented in `backend/app/services/revision_diff/engine.py`:

1. **Load Revisions**: Fetch Revision A and Revision B records, their `drawings` metadata, and image files.
2. **Retrieve Objects**: Load `drawing_objects` for Revision A and Revision B (using `current_label` and normalized/pixel boxes).
3. **Align Images (if needed)**: Verify dimensions match; if shifted or slightly mismatched, run OpenCV alignment (`alignment.py`) and record transformation; reject with `400` if dimensions are fundamentally incompatible.
4. **Compute Pairwise IoU & Displacement**: Within each `class_name`, compute `IoU(box_A, box_B)` and centroid distance `d_px` for all pairs `(a, b)`.
5. **One-to-One Matching**: Sort candidate pairs by descending IoU and greedily assign 1-to-1 matches where `IoU >= iou_match_threshold` (default `0.30`).
6. **Identify Additions**: Unmatched Revision B objects -> `change_type = "added"`.
7. **Identify Removals**: Unmatched Revision A objects -> `change_type = "removed"`.
8. **Identify Moved vs. Unchanged**: For matched pairs:
   - If `IoU >= iou_unchanged_threshold` (default `0.85`) AND `d_px <= move_threshold_px` (default `10.0`): classify as unchanged (omitted from diffs).
   - Otherwise (matched same-class object with `IoU >= iou_match_threshold` and `d_px > move_threshold_px` or `IoU < iou_unchanged_threshold`): classify as `change_type = "moved"` with `iou_score` and `displacement_px`.
9. **Supporting Pixel Differencing**: Run OpenCV `absdiff` + threshold + contour extraction on Revision A vs. Revision B. Record `modified_region` only for significant contours that do not already correspond to a matched semantic diff, explicitly tagged as supporting image-level evidence (never sole semantic truth).
10. **Generate Difference Overlay**: Render bounding boxes and semi-transparent highlights onto a composite PNG saved to `STORAGE_ROOT/overlays/{comparison_id}.png`.
11. **Persist Results**: Save all `revision_diffs` rows and return the `RevisionComparisonReport`.

## 8. Dataset Handling

- **Subset Loading**: Default `limit=50` (configurable up to 200) via `fiftyone.utils.huggingface.load_from_hub("Voxel51/FloorPlanCAD")`, plus `sample_data/floorplancad_subset/` for deterministic offline loading.
- **FiftyOne Inspection**: Read `sample.id`, `sample.filepath`, `sample.metadata` (or Pillow dimensions), and `sample.ground_truth.detections` (`label`, `bounding_box` `[x, y, w, h]`, optional `mask`).
- **Coordinate Mapping**: FloorPlanCAD normalized `[x, y, w, h]` values are clamped to `[0, 1]` and multiplied by `(drawing.width, drawing.height)` when rendering pixel coordinates.
- **Constraints**: Do not assume original SVG files are present in the Hugging Face converted package; do not assume FloorPlanCAD contains historical revision pairs; use `sample_data/synthetic_revision_a/`, `synthetic_revision_b/`, and `change_manifests/` for all revision testing.

## 9. Environment and Execution

- **Backend**: `cd backend && uvicorn app.main:app --reload --port 8000`
- **Frontend**: `cd frontend && npm run dev` (Vite on `http://localhost:5173`)
- **Database (Supabase)**: Connected via `DATABASE_URL` in `.env` (e.g., `postgresql+psycopg://<user>:<password>@<host>:5432/postgres?sslmode=require`); no local PostgreSQL or Docker Compose setup required.
- **`.env.example`**: Defines `DATABASE_URL` (Supabase connection string), `STORAGE_ROOT`, `CORS_ORIGINS`, `DEFAULT_USER_IDENTITY`, `FLOORPLANCAD_SUBSET_LIMIT`, and `VITE_API_BASE_URL`.
- **CORS**: FastAPI `CORSMiddleware` configured from `CORS_ORIGINS` (default `http://localhost:5173`).

## 10. Testing Strategy

- **Backend Unit Tests (`backend/tests/unit/`)**:
  - `test_coordinates.py`: Normalized-to-pixel conversion and clamping edge cases.
  - `test_annotation_parser.py`: 30-class parsing, missing masks, invalid/corrupt sample handling.
  - `test_iou_and_matcher.py`: IoU math, 1-to-1 matching, added/removed/moved thresholds.
  - `test_image_processing.py`: Dimension extraction, invalid file rejection, `absdiff` + overlay generation.
- **Backend API & DB Integration Tests (`backend/tests/integration/`)**:
  - `test_dataset_api.py`: Local subset ingestion, sample listing, annotations endpoint.
  - `test_uploads_api.py`: Valid PNG/JPG upload (`has_ground_truth=False`), invalid file rejection, job status & retry.
  - `test_revisions_api.py`: Synthetic Rev A/B comparison against `sample_data/change_manifests/` expected results, overlay streaming.
  - `test_corrections_api.py`: Label correction, `original_label` preservation, audit history persistence.
- **Frontend Tests (`frontend/tests/`)**:
  - Component tests for `DrawingCanvas` (overlays, class filtering), `UploadDrawingPage` (error/status rendering), `RevisionComparisonPage` (diff summary), and `CorrectionsPage` (audit history display).

## 11. Documentation

- **`docs/ARCHITECTURE.md`**: Documents overall modular monolith architecture, frontend/backend REST communication, FloorPlanCAD ingestion & 30-class taxonomy, normalized-to-pixel coordinate mapping, OpenCV preprocessing & overlay generation, IoU-based revision comparison algorithm, Supabase (PostgreSQL) schema, local filesystem storage separation, dataset limitations (no title blocks/BOMs/revisions, license note), and post-MVP extensions.
- **`README.md`**: Documents prerequisites, `.env` / `.env.example` and Supabase `DATABASE_URL` configuration, Alembic migration & class seeding, running backend & frontend locally, running Pytest & Vitest, and smoke-testing with `sample_data/`.
