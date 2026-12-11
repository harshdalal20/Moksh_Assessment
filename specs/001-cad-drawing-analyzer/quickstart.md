# Quickstart & Validation Guide: CAD & Engineering Drawing Analyzer

**Feature**: `001-cad-drawing-analyzer`

## Prerequisites

- Python 3.11+
- Node.js 20+ and npm
- Supabase project (PostgreSQL connection string already configured as `DATABASE_URL` in `.env`)

## 1. Environment Setup

1. Ensure `.env` (copied from `.env.example` if not already present) has `DATABASE_URL` configured for your Supabase instance, along with:
   - `DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:5432/postgres?sslmode=require`
   - `STORAGE_ROOT=./storage`
   - `CORS_ORIGINS=http://localhost:5173`
   - `VITE_API_BASE_URL=http://localhost:8000/api/v1`

2. Verify Supabase database connectivity (no local PostgreSQL or Docker Compose startup required).

## 2. Backend Setup & Validation

1. Navigate to `backend/`, create/activate a virtual environment, and install dependencies (`fastapi`, `uvicorn`, `sqlalchemy`, `alembic`, `psycopg[binary]`, `pydantic-settings`, `opencv-python`, `pillow`, `numpy`, `fiftyone`, `pytest`, `httpx`).
2. Run Alembic migrations to initialize the Supabase (PostgreSQL) schema and seed the 30 `annotation_classes`.
3. Start the FastAPI server (`uvicorn app.main:app --reload --port 8000`).
4. Verify `GET http://localhost:8000/api/v1/health` returns `200 OK`.
5. Run backend tests: `pytest` inside `backend/`.

## 3. Frontend Setup & Validation

1. Navigate to `frontend/` and run `npm install`.
2. Start the Vite dev server (`npm run dev` on port `5173`).
3. Run frontend tests: `npm test` (Vitest + React Testing Library).

## 4. End-to-End Smoke Validation

1. **Dataset Ingestion**: Trigger ingestion of the local FloorPlanCAD subset (`sample_data/floorplancad_subset/`) or Hugging Face subset (`limit=50`). Confirm samples appear in Dataset Browser.
2. **Viewer & Extraction**: Open a sample in Drawing Viewer, verify pan/zoom, toggle bounding-box and mask overlays, filter by class, and click an object to jump to its location.
3. **Drawing Upload**: Upload a valid PNG/JPG in Upload Drawing; verify `completed` status and `has_ground_truth: false`. Upload an invalid file; verify `failed`/rejected error message.
4. **Revision Comparison**: Open Revision Comparison, select a synthetic Revision A / Revision B pair, run compare, and verify detected added/removed/moved objects match the pair's `sample_data/change_manifests/` file.
5. **Corrections & Audit**: Edit an object's class label in Drawing Viewer / Correction Interface, save, reload, and verify both original label preservation and the new audit history entry.
6. **Supplementary Pack**: Open the Supplementary Drawings view and verify title-block/BOM/dimension/GD&T records load separately from FloorPlanCAD.
