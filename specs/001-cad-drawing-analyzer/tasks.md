---

description: "Actionable, dependency-ordered task list for CAD & Engineering Drawing Analyzer POC"
---

# Tasks: CAD & Engineering Drawing Analyzer

**Input**: Design documents from `specs/001-cad-drawing-analyzer/`
**Prerequisites**: [plan.md](file:///c:/Users/dpdll/OneDrive/Desktop/Moksh_Assessment/specs/001-cad-drawing-analyzer/plan.md), [spec.md](file:///c:/Users/dpdll/OneDrive/Desktop/Moksh_Assessment/specs/001-cad-drawing-analyzer/spec.md), [research.md](file:///c
:/Users/dpdll/OneDrive/Desktop/Moksh_Assessment/specs/001-cad-drawing-analyzer/research.md), [data-model.md](file:///c:/Users/dpdll/OneDrive/Desktop/Moksh_Assessment/specs/001-cad-drawing-analyzer/data-model.md), [openapi-summary.md](file:///c:/Users/dpdll/OneDrive/Desktop/Moksh_Assessment/specs/001-cad-drawing-analyzer/contracts/openapi-summary.md)

**Tests**: Automated tests are explicitly requested in `spec.md` (Module 9) and `plan.md` (§10) and are included in each phase using deterministic `sample_data/` fixtures.

**Organization**: Tasks are organized by phase and User Story (`US1`–`US5`) so each story is independently implementable and testable while preserving the existing `frontend/`, `backend/`, `sample_data/`, `docs/`, `specs/`, and `notebooks/` repository layout.

---

## Phase 1: Project Initialization (Setup)

**Purpose**: Initialize separate `frontend/` and `backend/` applications, Supabase (PostgreSQL) connectivity via `DATABASE_URL`, environment configuration, CORS, and health-check verification.

- [X] T001 [Backend] Create `backend/requirements.txt` with FastAPI, Uvicorn, Pydantic v2, pydantic-settings, SQLAlchemy 2.0, Alembic, `psycopg[binary]`, `opencv-python`, Pillow, NumPy, `fiftyone`, `python-multipart`, Pytest, and `httpx` in `backend/requirements.txt`
- [X] T002 [P] [Frontend] Initialize React + TypeScript + Vite configuration and install `react`, `react-dom`, `react-router-dom`, `axios`, `tailwindcss`, `vitest`, `@testing-library/react`, and `jsdom` in `frontend/package.json` and `frontend/vite.config.ts`
- [X] T003 [P] [Frontend] Configure Tailwind CSS (`frontend/tailwind.config.js`, `frontend/postcss.config.js`, `frontend/src/index.css`) and base TypeScript config (`frontend/tsconfig.json`)
- [X] T004 [P] [Backend] Populate `.env.example` with `DATABASE_URL` (Supabase PostgreSQL template), `STORAGE_ROOT`, `CORS_ORIGINS`, `DEFAULT_USER_IDENTITY`, `FLOORPLANCAD_SUBSET_LIMIT`, and `VITE_API_BASE_URL` in `.env.example`
- [X] T005 [P] [Database] Verify Supabase `DATABASE_URL` connection in `.env` (SSL enabled) and ensure `backend/app/core/database.py` supports Supabase pooler/PostgreSQL connection strings
- [X] T006 [Backend] Implement settings loader (`pydantic-settings`) and local storage directory initializer (`originals/`, `processed/`, `overlays/`) in `backend/app/core/config.py` and `backend/app/core/storage.py` (depends on T001, T004)
- [X] T007 [Backend] Initialize FastAPI app factory with CORS middleware (`CORS_ORIGINS`) and router mounting in `backend/app/main.py` (depends on T006)
- [X] T008 [Backend] Implement `GET /api/v1/health` endpoint checking database connectivity in `backend/app/api/health.py` (depends on T007)
- [X] T009 [P] [Frontend] Create typed Axios API client (`VITE_API_BASE_URL`) and health check helper in `frontend/src/services/api.ts` (depends on T002, T004)
- [X] T010 [Frontend] Create shared `AppLayout`, `StatusBadge`, `ErrorBanner`, and `EmptyState` components and router shell in `frontend/src/components/` and `frontend/src/App.tsx` (depends on T003, T009)
- [X] T011 [Testing] Add health-check API smoke test in `backend/tests/integration/test_health_api.py` and verify frontend/backend start independently (depends on T008, T010)

**Checkpoint**: Backend (`uvicorn`) and Frontend (`vite`) run independently, Supabase (PostgreSQL) is reachable via `DATABASE_URL`, and `GET /api/v1/health` returns `200 OK`.

---

## Phase 2: Database and Backend Foundation (Foundational)

**Purpose**: Core SQLAlchemy 2.0 models, Alembic migrations, 30-class FloorPlanCAD taxonomy seeding, Pydantic schemas, shared error handling, and lightweight job runner.

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete.

- [X] T012 [Database] Configure SQLAlchemy 2.0 engine, `SessionLocal`, `Base`, and `get_db` dependency in `backend/app/core/database.py` (depends on T006)
- [X] T013 [Backend] Define canonical 30-class FloorPlanCAD taxonomy constant (28 thing classes + 2 stuff classes `wall`, `parking`, category groups, and display hex colors) in `backend/app/core/classes.py`
- [X] T014 [Database] Create SQLAlchemy ORM models for `annotation_classes`, `drawings`, `drawing_samples`, and `drawing_objects` in `backend/app/models/drawing.py` citing constrained fields in `data-model.md` (`drawings.source_type`, `drawings.mime_type`, `drawings.processing_status`, `drawing_objects.annotation_source`, `drawing_objects.bbox_x`, `drawing_objects.bbox_y`, `drawing_objects.bbox_w`, `drawing_objects.bbox_h`) (depends on T012)
- [X] T015 [P] [Database] Create SQLAlchemy ORM models for `revisions`, `revision_diffs`, `corrections`, and `processing_jobs` in `backend/app/models/revision.py` and `backend/app/models/job.py` citing constrained fields in `data-model.md` (`revisions.revision_label`, `revision_diffs.change_type`, `processing_jobs.job_type`, `processing_jobs.status`) (depends on T012)
- [X] T016 [Database] Initialize Alembic and create initial Supabase (PostgreSQL) migration + 30-class `annotation_classes` seed script in `backend/alembic/` and `backend/app/core/seed.py` (depends on T013, T014, T015)
- [X] T017 [P] [Backend] Define common Pydantic v2 schemas (standard `ErrorResponse`, `AnnotationClass`, `DrawingSummary`, `DrawingDetail`, `ProcessingJob`) in `backend/app/schemas/common.py` and `backend/app/schemas/drawing.py` (depends on T014, T015)
- [X] T018 [P] [Backend] Implement global FastAPI exception handlers returning `{ "detail", "code" }` JSON errors in `backend/app/core/errors.py` and register in `backend/app/main.py` (depends on T007, T017)
- [X] T019 [Backend] Implement lightweight `BackgroundTasks` job runner (`create_job`, `mark_processing`, `mark_completed`, `mark_failed`, `append_log`, `retry_job`) in `backend/app/workers/job_runner.py` (depends on T015, T018)
- [X] T020 [Backend] Implement `GET /api/v1/jobs/{job_id}` and `POST /api/v1/jobs/{job_id}/retry` endpoints in `backend/app/api/jobs.py` (depends on T019)
- [X] T021 [Testing] Add database model persistence and 30-class seed verification tests in `backend/tests/unit/test_models_and_seed.py` (depends on T016, T019)

**Checkpoint**: Database schema migrated, 30 FloorPlanCAD classes seeded, error handling and job runner operational.

---

## Phase 3: User Story 1 — Browse FloorPlanCAD Drawings & Inspect Extracted Objects (Priority: P1) 🎯 MVP

**Goal**: Ingest a manageable `Voxel51/FloorPlanCAD` subset (via FiftyOne/Hugging Face or local `sample_data/floorplancad_subset/`), extract 30-class ground-truth annotations, convert normalized boxes to pixel coordinates, and display them in an interactive pan/zoom React viewer with counts, class filtering, and object-to-location navigation.

**Independent Test**: Ingest `sample_data/floorplancad_subset/`, open Dataset Browser, select a sample in Drawing Viewer, toggle bounding boxes & masks, filter by class (e.g., `single_door`, `wall`), verify counts match ground truth, and click an object row to pan/highlight on the drawing.

### Tests for User Story 1

- [X] T022 [P] [US1] [Testing] Write unit tests for normalized-to-pixel coordinate conversion and out-of-bounds clamping (`[0, 1]`) in `backend/tests/unit/test_coordinates.py`
- [X] T023 [P] [US1] [Testing] Write unit tests for FloorPlanCAD 30-class `ground_truth` annotation parsing, missing masks, and invalid sample skipping in `backend/tests/unit/test_annotation_parser.py`
- [X] T024 [P] [US1] [Testing] Write integration tests for `POST /dataset/ingest`, `GET /dataset/samples`, `GET /drawings/{id}/objects`, and `GET /drawings/{id}/objects/counts` in `backend/tests/integration/test_dataset_api.py`

### Dataset & Backend Implementation for User Story 1

- [X] T025 [US1] [Dataset] Prepare deterministic local FloorPlanCAD sample subset (representative PNGs + `ground_truth` JSONs) in `sample_data/floorplancad_subset/` and exploratory notebook in `notebooks/dataset_exploration.ipynb`
- [X] T026 [US1] [Backend] Implement image reading and dimension/channel extraction (`width`, `height`, `channels`) using OpenCV/Pillow in `backend/app/services/image_processing/io.py`
- [X] T027 [US1] [Backend] Implement normalized `[x, y, w, h]` to pixel coordinate converter and `[0, 1]` clamping in `backend/app/services/extraction/coordinates.py` (depends on T022)
- [X] T028 [US1] [Backend] Implement FloorPlanCAD `ground_truth.detections` parser (class label, normalized box, optional mask, `source_sample_id`, `annotation_source="ground_truth"`) in `backend/app/services/extraction/annotation_parser.py` (depends on T013, T027)
- [X] T029 [US1] [Backend] Implement per-class and category-group object counter in `backend/app/services/extraction/counter.py` (depends on T013, T014)
- [X] T030 [US1] [Backend] Implement FloorPlanCAD subset loader supporting both `fiftyone.utils.huggingface.load_from_hub("Voxel51/FloorPlanCAD")` (with `limit`) and `sample_data/floorplancad_subset/`, logging and skipping invalid/unavailable samples in `backend/app/services/ingestion/floorplancad_loader.py` (depends on T026, T028)
- [X] T031 [US1] [Backend] Define Pydantic schemas for samples, extracted objects, and class counts in `backend/app/schemas/dataset.py` and `backend/app/schemas/objects.py`
- [X] T032 [US1] [Backend] Implement Dataset endpoints (`POST /dataset/ingest`, `GET /dataset/samples`, `GET /dataset/samples/{sample_id}`, `GET /dataset/samples/{sample_id}/annotations`) in `backend/app/api/dataset.py` (depends on T030, T031)
- [X] T033 [US1] [Backend] Implement Object & Dashboard endpoints (`GET /drawings/{id}/objects`, `GET /drawings/{id}/objects/counts`, `GET /objects/{id}`, `GET /classes`, `GET /drawings/{id}/image`, `GET /dashboard/summary`) in `backend/app/api/objects.py` and `backend/app/api/dashboard.py` (depends on T029, T031)

### Frontend Implementation for User Story 1

- [X] T034 [P] [US1] [Frontend] Define TypeScript interfaces for `Drawing`, `DatasetSample`, `DrawingObject`, `ClassCount`, and `AnnotationClass` in `frontend/src/types/drawing.ts`
- [X] T035 [P] [US1] [Frontend] Implement dataset, drawing, object, and dashboard API service functions in `frontend/src/services/datasetService.ts` and `frontend/src/services/drawingService.ts` (depends on T009, T034)
- [X] T036 [US1] [Frontend] Build `DashboardPage` with summary metric cards, loading, empty, and error states in `frontend/src/pages/DashboardPage.tsx` (depends on T010, T035)
- [X] T037 [US1] [Frontend] Build `DatasetBrowserPage` with subset ingest trigger, sample list (`sample_id`, dimensions, object count), class filter, and "Open Drawing" navigation in `frontend/src/pages/DatasetBrowserPage.tsx` (depends on T010, T035)
- [X] T038 [US1] [Frontend] Build reusable `DrawingCanvas` component supporting pan, wheel zoom, fit/reset, bounding-box overlays, segmentation-mask overlays, class labels, and programmatic pan-to-box in `frontend/src/components/DrawingCanvas.tsx` (depends on T034)
- [X] T039 [US1] [Frontend] Build `DrawingViewerPage` integrating `DrawingCanvas`, `OverlayToolbar`, `ClassFilterSidebar` (30 classes + counts), `ObjectInspectorPanel` (ground-truth badge, pixel/normalized coords, click-to-navigate), and `ObjectAnalysis` view in `frontend/src/pages/DrawingViewerPage.tsx` and `frontend/src/pages/ObjectAnalysisPage.tsx` (depends on T035, T038)
- [X] T040 [P] [US1] [Testing] Write Vitest component tests for `DrawingCanvas` overlay rendering and class filtering in `frontend/tests/DrawingCanvas.test.tsx` (depends on T038)

**Checkpoint**: User Story 1 (MVP) is complete and independently verifiable end-to-end.

---

## Phase 4: User Story 2 — Upload New Drawings & Monitor Processing Status (Priority: P2)

**Goal**: Enable PNG/JPG drawing uploads with file validation, dimension extraction, separate `originals/` storage, `has_ground_truth=false` isolation, processing status tracking, readable errors, and retry support.

**Independent Test**: Upload a valid PNG/JPG (verify dimensions, `completed` status, and unannotated viewer banner) and an invalid/corrupt file (verify `400`/`415` error and readable UI message).

- [X] T041 [P] [US2] [Testing] Write integration tests for valid PNG/JPG upload, invalid MIME/corrupt image rejection, `has_ground_truth=false`, and `GET /drawings/{id}/status` in `backend/tests/integration/test_uploads_api.py`
- [X] T042 [US2] [Backend] Implement PNG/JPG validation (extension, Pillow header verify, non-empty size), dimension extraction, and `STORAGE_ROOT/originals/` persistence in `backend/app/services/ingestion/upload_handler.py` citing `drawings.source_type`, `drawings.mime_type`, `drawings.has_ground_truth`, and `processing_jobs.status` in `data-model.md` (depends on T026)
- [X] T043 [US2] [Backend] Implement Drawing & Upload endpoints (`POST /drawings/upload`, `GET /drawings`, `GET /drawings/{id}`, `GET /drawings/{id}/status`) in `backend/app/api/drawings.py` (depends on T019, T042)
- [X] T044 [P] [US2] [Frontend] Add upload and job polling API functions in `frontend/src/services/uploadService.ts` (depends on T009, T034)
- [X] T045 [US2] [Frontend] Build `UploadDrawingPage` with `FileDropzone`, upload progress bar, `ProcessingJobTracker`, retry button, readable error banner, and "Open in Viewer" link in `frontend/src/pages/UploadDrawingPage.tsx` (depends on T010, T044)
- [X] T046 [P] [US2] [Testing] Write Vitest tests for `UploadDrawingPage` validation error display and completed upload state in `frontend/tests/UploadDrawingPage.test.tsx` (depends on T045)

**Checkpoint**: User Story 2 works independently alongside User Story 1.

---

## Phase 5: User Story 3 — Compare Synthetic Revision A & Revision B Drawings (Priority: P3)

**Goal**: Create deterministic synthetic Revision A / B pairs with change manifests, implement alignment + class-aware IoU matching + supporting OpenCV pixel differencing + difference overlay generation, and build the Revision Comparison frontend.

**Independent Test**: Select a synthetic Revision A / B pair, run comparison, and verify added, removed, and moved objects and difference overlay match `sample_data/change_manifests/` 100%.

### Synthetic Revision Data & Backend Diff Engine

- [X] T047 [P] [US3] [Dataset] Select representative FloorPlanCAD samples and create synthetic Revision A (`sample_data/synthetic_revision_a/`), modified Revision B (`sample_data/synthetic_revision_b/`), and JSON change manifests (`sample_data/change_manifests/` + `sample_data/expected_annotations/`) documenting expected additions, removals, and movements
- [X] T048 [P] [US3] [Testing] Write unit tests for IoU calculation, centroid displacement, and 1-to-1 class-aware matching (`added`, `removed`, `moved`, `unchanged`) in `backend/tests/unit/test_iou_and_matcher.py`
- [X] T049 [P] [US3] [Testing] Write unit tests for OpenCV image alignment, `absdiff` supporting signal, and difference overlay PNG generation in `backend/tests/unit/test_image_processing.py`
- [X] T050 [US3] [Backend] Implement OpenCV image alignment (`alignment.py`), supporting pixel differencing (`differencing.py`), and color-coded difference overlay rendering (`overlay.py`) in `backend/app/services/image_processing/` (depends on T026)
- [X] T051 [US3] [Backend] Implement pure IoU + centroid distance utilities (`iou.py`) and 1-to-1 class-aware object matcher (`matcher.py`) with configurable `iou_match_threshold`, `iou_unchanged_threshold`, and `move_threshold_px` in `backend/app/services/revision_diff/`
- [X] T052 [US3] [Backend] Implement `RevisionDiffEngine` orchestrating alignment, IoU matching, supporting pixel diff (`modified_region`), overlay saving to `STORAGE_ROOT/overlays/`, and `revision_diffs` persistence in `backend/app/services/revision_diff/engine.py` citing `revisions.is_synthetic` and `revision_diffs.change_type` in `data-model.md` (depends on T050, T051)
- [X] T053 [US3] [Backend] Define Pydantic schemas (`backend/app/schemas/revisions.py`) and implement Revision API endpoints (`GET /revisions`, `POST /revisions/pairs`, `POST /revisions/compare`, `GET /revisions/comparisons/{id}`, `GET /revisions/comparisons/{id}/overlay`) in `backend/app/api/revisions.py` (depends on T052)
- [ ] T054 [US3] [Testing] Write integration tests comparing synthetic Rev A/B pairs against `sample_data/change_manifests/` expected additions, removals, and movements in `backend/tests/integration/test_revisions_api.py` (depends on T047, T053)

### Revision Comparison Frontend

- [X] T055 [P] [US3] [Frontend] Define revision/diff TypeScript types (`frontend/src/types/revision.ts`) and API service (`frontend/src/services/revisionService.ts`) (depends on T009)
- [X] T056 [US3] [Frontend] Build `RevisionComparisonPage` with synthetic pair selector (explicit `Synthetic Pair` badge), side-by-side Rev A / Rev B viewers, difference overlay toggle, added/removed/moved summary cards, clickable diff table, and loading/empty/error states in `frontend/src/pages/RevisionComparisonPage.tsx` (depends on T038, T055)
- [X] T057 [P] [US3] [Testing] Write Vitest tests for `RevisionComparisonPage` diff summary and overlay toggle in `frontend/tests/RevisionComparisonPage.test.tsx` (depends on T056)

**Checkpoint**: User Story 3 works independently with deterministic synthetic revision pairs.

---

## Phase 6: User Story 4 — Correct Annotations & Inspect Audit History (Priority: P4)

**Goal**: Allow users to select an existing annotation, correct its class label, preserve the original annotation value, persist timestamped audit records with local/default user identity, and display correction history.

**Independent Test**: Correct an object's class label in the UI, reload the drawing, and verify `original_label` is preserved, `current_label` and class counts are updated, and the chronological audit entry appears.

- [X] T058 [P] [US4] [Testing] Write integration tests for `POST /objects/{id}/corrections`, `GET /drawings/{id}/corrections`, `GET /corrections`, `original_label` preservation, and invalid class rejection in `backend/tests/integration/test_corrections_api.py`
- [X] T059 [US4] [Backend] Implement `CorrectionService` validating class label against `annotation_classes`, preserving `drawing_objects.original_label`, updating `drawing_objects.current_label` and `is_corrected`, and appending immutable `corrections` row with `DEFAULT_USER_IDENTITY` in `backend/app/services/corrections/service.py` citing `data-model.md` (depends on T014, T015)
- [X] T060 [US4] [Backend] Define Pydantic schemas (`backend/app/schemas/corrections.py`) and implement Correction API endpoints (`POST /objects/{id}/corrections`, `GET /drawings/{id}/corrections`, `GET /corrections`) in `backend/app/api/corrections.py` (depends on T059)
- [X] T061 [P] [US4] [Frontend] Define correction TypeScript types (`frontend/src/types/correction.ts`) and API service (`frontend/src/services/correctionService.ts`) (depends on T009)
- [X] T062 [US4] [Frontend] Build `AnnotationEditForm` drawer inside `DrawingViewerPage` and `CorrectionsPage` displaying original vs. corrected values and chronological audit history in `frontend/src/components/AnnotationEditForm.tsx` and `frontend/src/pages/CorrectionsPage.tsx` (depends on T039, T061)
- [ ] T063 [P] [US4] [Testing] Write Vitest tests for `CorrectionsPage` audit table and `AnnotationEditForm` submission in `frontend/tests/CorrectionsPage.test.tsx` (depends on T062)

**Checkpoint**: User Story 4 works independently; audit trail persists across reloads.

---

## Phase 7: User Story 5 — Supplementary Engineering Drawing Features (Priority: P5)

**Goal**: Demonstrate title-block, BOM, dimension, and GD&T records using strictly isolated supplementary engineering drawing samples (`sample_data/supplementary_drawings/`), never assumed from FloorPlanCAD.

**Independent Test**: Open Supplementary Drawings view and verify title-block, BOM, dimension, and GD&T data display with explicit "Supplementary Sample — Not from FloorPlanCAD" attribution.

- [X] T064 [P] [US5] [Dataset] Prepare supplementary engineering drawing sample(s) and expected JSON (`title_block`, `bom_items`, `annotations`) in `sample_data/supplementary_drawings/`
- [X] T065 [P] [US5] [Database] Create SQLAlchemy ORM models for `title_blocks`, `bom_items`, and `annotations` in `backend/app/models/supplementary.py` and Alembic migration (depends on T014)
- [X] T066 [US5] [Backend] Implement isolated supplementary loader and `GET /api/v1/supplementary/drawings` + `GET /api/v1/supplementary/drawings/{id}` endpoints in `backend/app/api/supplementary.py` (depends on T064, T065)
- [X] T067 [US5] [Frontend] Build `SupplementaryPage` displaying title-block, BOM table, and dimension/GD&T annotations with prominent FloorPlanCAD separation banner in `frontend/src/pages/SupplementaryPage.tsx` (depends on T010, T066)
- [X] T068 [P] [US5] [Testing] Write integration test verifying supplementary endpoints return expected fields and reject FloorPlanCAD drawing IDs in `backend/tests/integration/test_supplementary_api.py` (depends on T066)

**Checkpoint**: Supplementary demonstration is isolated and verified.

---

## Phase 8: Cross-Cutting Testing, Documentation & Finalization

**Purpose**: End-to-end validation, full `README.md` and `docs/ARCHITECTURE.md` documentation, and `quickstart.md` verification.

- [X] T069 [P] [Testing] Run full Pytest suite (`backend/tests/`) and Vitest suite (`frontend/tests/`) to verify all FRs (`FR-001`–`FR-035`) and SCs (`SC-001`–`SC-008`) pass without skipped assertions
- [X] T070 [P] [Docs] Write comprehensive `docs/ARCHITECTURE.md` covering modular monolith architecture, frontend/backend REST communication, FloorPlanCAD ingestion & 30-class taxonomy, normalized-to-pixel coordinate mapping, OpenCV processing & overlay generation, IoU revision comparison algorithm, Supabase (PostgreSQL) schema, local filesystem storage separation, dataset limitations, and post-MVP extensions in `docs/ARCHITECTURE.md`
- [X] T071 [P] [Docs] Write `README.md` covering prerequisites, `.env.example` and Supabase `DATABASE_URL` configuration, backend/frontend installation and startup, dataset subset ingestion, and testing instructions in `README.md`
- [X] T072 [Docs] Execute end-to-end smoke validation following `specs/001-cad-drawing-analyzer/quickstart.md` and verify clean startup and workflows (depends on T069, T070, T071)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)** → **Phase 2 (Foundational)**: Sequential; Phase 2 blocks all User Stories (`US1`–`US5`).
- **Phase 3 (`US1` — Dataset, Extraction & Viewer, P1)**: Starts after Phase 2. Delivers standalone MVP.
- **Phase 4 (`US2` — Uploads & Status, P2)**: Starts after Phase 2 (reuses `io.py` from `T026` and `DrawingCanvas` from `T038` for viewing).
- **Phase 5 (`US3` — Synthetic Revisions & Diff Engine, P3)**: Starts after Phase 2 + `T026`/`T038`.
- **Phase 6 (`US4` — Corrections & Audit, P4)**: Starts after Phase 2 + `T039` (viewer integration).
- **Phase 7 (`US5` — Supplementary Pack, P5)**: Starts after Phase 2; completely isolated from `US1`–`US4`.
- **Phase 8 (Testing, Docs & Finalization)**: Starts after desired user stories are complete.

### Parallel Opportunities

- Within **Phase 1**: `T002`, `T003`, `T004`, `T005` can run in parallel with `T001`.
- Within **Phase 2**: `T015`, `T017`, `T018` can run in parallel once `T012`/`T014` are defined.
- Within **User Stories**: Unit/integration tests (`[P]`) and TypeScript types/services (`[P]`) can run in parallel with backend service implementation.
- **Cross-Story**: Once `US1` (`T026`, `T038`) is complete, `US2`, `US3`, `US4`, and `US5` can be developed in parallel.

### Implementation Strategy

1. **MVP First**: Complete Phase 1 + Phase 2 + Phase 3 (`US1`) and validate independently.
2. **Incremental Delivery**: Add `US2` (Uploads) → `US3` (Synthetic Revision Comparison) → `US4` (Corrections & Audit) → `US5` (Supplementary Demo) → Phase 8 (Docs & Full Validation).
