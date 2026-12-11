# CAD & Engineering Drawing Analyzer (FloorPlanCAD POC)

A local Proof-of-Concept (POC) full-stack application for analyzing architectural CAD floor-plan drawings using `Voxel51/FloorPlanCAD`. Built with a **FastAPI** modular monolith backend, **Supabase (PostgreSQL)** persistence, **OpenCV/Pillow** image processing, and a **React + TypeScript + Tailwind CSS** interactive viewer.

---

## Key Capabilities

- **FloorPlanCAD Dataset Ingestion**: Ingest a configurable subset (`local_subset` from `sample_data/floorplancad_subset/` or `Voxel51/FloorPlanCAD` via FiftyOne/Hugging Face) with all 30 canonical annotation classes and `ground_truth` provenance.
- **Interactive Drawing Viewer**: Pan, wheel zoom, fit/reset, toggle bounding boxes, segmentation masks, and class labels, filter by any of the 30 classes, and click objects to jump to their region.
- **Multi-format Drawing Upload**: Upload PNG/JPG, multi-page PDF, SVG, DXF, and STEP/STP files (up to 50 MB). Originals are preserved separately from per-sheet previews and programmatic vector text.
- **STEP Assemblies & 3D Viewer**: Resolve product-definition and assembly-occurrence references into nested BOM rows, including repeated-component quantities. STEP drawings open in an interactive solid/surface viewport with orbit, pan, zoom, component isolation, and fit/reset. Open CASCADE WebAssembly tessellates the original in a browser worker; Three.js renders the resulting meshes.
- **Hybrid Engineering Extraction**: Parse vector text programmatically, crop title blocks and BOM tables, and tile large raster drawings before selective LLM extraction. OCR is available when Tesseract is installed. Title-block/BOM/callout overrides retain audit history.
- **Restart Recovery**: Async extraction requests and checkpoints are stored in PostgreSQL. A recovery worker resumes pending jobs and jobs whose processing lease expired after an interruption. See the recovery details below.
- **Synthetic Revision A & B Comparison**: Compare deterministic synthetic Revision A / Revision B pairs (`sample_data/synthetic_revision_a/`, `synthetic_revision_b/`, `change_manifests/`) using class-aware 1-to-1 IoU matching, supporting OpenCV `absdiff` signals, and color-coded difference overlay PNGs.
- **Annotation Corrections & Audit Trail**: Relabel objects while preserving `original_label`, updating class counts, and recording immutable `corrections` audit entries.
- **Supplementary Engineering Drawing Demo**: Strictly isolated demonstration of title-block metadata, BOM tables, and dimension/GD&T annotations (`sample_data/supplementary_drawings/`), never fabricated from FloorPlanCAD.

---

## Prerequisites

- **Python** 3.11+
- **Node.js** 20+ and **npm**
- **Supabase** PostgreSQL project (connection string configured as `DATABASE_URL` in `.env`)

---

## Environment Configuration

Create a `.env` file in the repository root with the settings below and configure your Supabase PostgreSQL `DATABASE_URL`:

```env
DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:5432/postgres?sslmode=require
STORAGE_ROOT=./storage
CORS_ORIGINS=http://localhost:5173
DEFAULT_USER_IDENTITY=local-engineer
FLOORPLANCAD_SUBSET_LIMIT=50
VITE_API_BASE_URL=http://localhost:8000/api/v1
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.sandbase.ai/v1
DEEPSEEK_MODEL=deepseek/deepseek-v4.1-flash:free
LLM_TIMEOUT_SECONDS=60
LLM_MAX_RETRIES=3
```

The LLM client uses the SandBase key in `DEEPSEEK_API_KEY` for object analysis,
engineering extraction, and revision summaries, including asynchronous jobs,
retries, and restart recovery. Use the exact model ID above, not its display name.
All credentials stay on the backend; the frontend displays only **LLM**.
When `DEEPSEEK_API_KEY` is empty, the legacy `GEMINI_API_KEY` and `GEMINI_MODEL`
settings remain supported. Keep provider keys out of `VITE_*` variables.

---

## Backend Setup & Startup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
cd backend

# Apply Alembic migrations to Supabase PostgreSQL and seed the 30 FloorPlanCAD classes
alembic upgrade head
python -m app.core.seed

# Start FastAPI server (http://localhost:8000)
uvicorn app.main:app --reload --port 8000
```

Verify health check: `GET http://localhost:8000/api/v1/health` -> `{"status":"ok","database":"connected"}`.

---

## Frontend Setup & Startup

```powershell
cd frontend
npm install

# Start Vite dev server (http://localhost:5173)
npm run dev
```

---

## Production Deployment (Vercel Frontend + Render Backend)

Create a Render Blueprint from `render.yaml` in this repository. It builds the
backend Docker image with Python 3.12 and Tesseract, mounts a persistent disk at
`/var/data`, checks `/api/v1/health`, and starts one API process after applying
migrations and seeding the class catalog. Review Render's paid `starter` service
and 1 GB disk charges before creating the Blueprint; persistent disks are not
available on free services. Increase the service memory if your dataset workload
requires it.

Provide your Supabase `DATABASE_URL` and the exact Vercel frontend origin for
`CORS_ORIGINS` when Render prompts. Add `DEEPSEEK_API_KEY` in the Render environment
to enable AI extraction. The Blueprint keeps the existing Supabase database;
it does not create another database. After Render is healthy, use its assigned
HTTPS service URL as the frontend API host below.

Import `harshdalal20/Moksh_Assessment` into Vercel, select `main` as the
production branch, and set the **Root Directory** to `frontend`. The included
`frontend/vercel.json` configures the Vite build and React Router page fallback.
The install command is `npm ci`, the build command is `npm run build`, and the
output directory is `dist`.

Set `VITE_API_BASE_URL` in Vercel to your deployed backend's public HTTPS URL
including `/api/v1` (for example, `https://api.example.com/api/v1`). Set it for
each deployment environment you use and redeploy after changing it: Vite embeds
this value at build time. Never put database credentials or an LLM API key in
any `VITE_` variable. The frontend alone does not provide the API.

Run the FastAPI backend on a host with persistent disk storage and a continuously
running process. Its current filesystem uploads and polling recovery worker are
not compatible with Vercel Functions without an architectural change. Configure
`DATABASE_URL`, `DEEPSEEK_API_KEY` (for LLM extraction), an absolute persistent
`STORAGE_ROOT`, and `CORS_ORIGINS` containing the exact Vercel frontend origin.
Preview deployment origins must also be allowed if previews access the API.
Install Tesseract on the backend host to enable OCR. On Windows, install
`UB-Mannheim.TesseractOCR` using WinGet, or set `TESSERACT_CMD` in `.env` to the
full path of an installed `tesseract.exe`. The backend also detects the default
Windows installation directories and `.tools/tesseract/tesseract.exe` in the
repository. The Render Docker image already installs Tesseract.

From the repository root, install `backend/requirements.txt`. Then, from
`backend/`, run `alembic upgrade head` and `python -m app.core.seed`, followed by:

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Use the port supplied by your backend host if it differs. Preserve the same
storage mount across deployments and keep the database available. When moving
an existing installation, copy its `storage/` files separately and verify that
stored drawing paths resolve on the new host; Git does not transfer uploads.

`.gitignore` excludes real `.env` files, uploaded data, local dependency folders,
and generated output. Keep `sample_data/`, Alembic migrations, lockfiles, and
`frontend/public/licenses/`: application features or deployment builds use them.
Tests are retained for application maintenance. Development documents,
notebooks, assignment files, and environment examples are excluded from Git.

---

## Dataset Subset Ingestion

1. Open the app at `http://localhost:5173` and navigate to **Dataset Browser**.
2. Choose **Local Sample Subset (`sample_data/floorplancad_subset`)** or **Hugging Face (`Voxel51/FloorPlanCAD`)**, set a sample limit (e.g. `50`), and click **Ingest Subset**.
3. Alternatively, trigger via REST:
   ```bash
   curl -X POST http://localhost:8000/api/v1/dataset/ingest \
     -H "Content-Type: application/json" \
     -d '{"source": "local_subset", "limit": 50}'
   ```

---

## Running Automated Tests

### Backend (Pytest)
```powershell
cd backend
..\.venv\Scripts\python.exe -m pytest -v
```

### Frontend (Vitest, TypeScript, Production Build)
```powershell
cd frontend
npm test
npm run typecheck
npm run build
```

## Engineering Drawings, STEP & Recovery

Upload files in the Dataset Browser, then open the drawing viewer or Drawing Details. PDF packages expose sheet selection. STEP/STP files with valid solid or surface geometry load the 3D viewport automatically. A STEP file containing only product metadata can still supply BOM information, but has no surface mesh to display. Older STEP uploads must be uploaded again to rebuild their BOM using the reference-based assembly parser.

Drawing Details offers synchronous and asynchronous extraction, job progress, checkpoint status, retry, and field overrides. Configure `DEEPSEEK_API_KEY` for LLM/hybrid extraction; install the Tesseract executable for OCR mode. Revision Comparison reports title-block, BOM and annotation changes alongside visual differences.

The recovery worker polls committed async extraction jobs every two seconds. A job is claimed atomically; its lease is renewed every five seconds. After a server crash, a processing job becomes eligible for recovery when its last heartbeat is over 30 seconds old. Pending jobs can resume immediately. The selected extraction mode is persisted, and completed title-block, BOM and tile steps are reused. Failed jobs remain available for explicit retry. Recovery retries database access after outages without preventing the API from starting.

Use one API process for this local POC. Recovery provides at-least-once execution: an AI request interrupted before its checkpoint was saved may run again. Synchronous uploads, ingestion and comparisons remain request-driven; the restart worker handles checkpointed async engineering extraction. Keep the database and original files available across restarts. This does not require Redis or a separate worker service.

The viewer dependencies are [Three.js](https://threejs.org/) and [occt-import-js](https://github.com/kovacsv/occt-import-js). Their license notices are included under `frontend/public/licenses/` and shipped with the frontend build.

---

## Repository Layout

- `frontend/` — React + TypeScript + Vite + Tailwind CSS SPA
- `backend/` — FastAPI modular monolith, SQLAlchemy 2.0 models, Alembic migrations, OpenCV & IoU services, Pytest suite
- `sample_data/` — Deterministic FloorPlanCAD subset, synthetic Revision A/B pairs, change manifests, and isolated supplementary engineering drawing samples
- `deploy/` — Backend startup script used by the Render container
