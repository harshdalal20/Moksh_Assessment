# Feature Specification: CAD & Engineering Drawing Analyzer

**Feature Branch**: `001-cad-drawing-analyzer`

**Created**: 2026-12-09

**Status**: Draft

**Input**: User description: "Create a comprehensive functional specification for the MokshTech Assignment 02 – CAD & Engineering Drawing Analyzer."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Browse FloorPlanCAD Drawings and Inspect Extracted Objects (Priority: P1)

An architectural or engineering reviewer opens the application dashboard, browses an ingested subset of `Voxel51/FloorPlanCAD` floor-plan drawings, selects a drawing, and inspects its architectural elements in an interactive viewer. The viewer displays the floor-plan image with pan and zoom, overlays ground-truth bounding boxes and available segmentation masks with class labels, shows per-class object counts, and lets the user filter by any of the 30 FloorPlanCAD classes or click an object record to jump directly to its location on the drawing.

**Why this priority**: This delivers the core end-to-end value of the FloorPlanCAD dataset—answering "What information is present in this drawing?" and "Where exactly in the source drawing is each item located?"—and serves as the baseline MVP even before uploads, revision diffing, or corrections are added.

**Independent Test**: Can be fully tested by ingesting a small `Voxel51/FloorPlanCAD` subset, opening a sample in the viewer, toggling bounding-box and mask overlays, filtering by a class such as `single_door` or `wall`, verifying object counts match the supplied ground truth, and clicking an object row to center/highlight it on the drawing.

**Acceptance Scenarios**:

1. **Given** a `Voxel51/FloorPlanCAD` subset has been ingested, **When** the user opens the dataset browser, **Then** each sample is listed with its sample identifier, source reference, image dimensions, and total annotated object count.
2. **Given** a FloorPlanCAD sample is open in the drawing viewer, **When** the user enables bounding-box and segmentation-mask overlays, **Then** all ground-truth objects are rendered at accurate pixel coordinates derived from their normalized boxes and labeled clearly as ground-truth annotations (never as model predictions).
3. **Given** a drawing has multiple object classes, **When** the user filters by one or more of the 30 FloorPlanCAD classes (e.g., `single_door`, `window`, `sofa`, `toilet`, `wall`), **Then** both the object list/counts and the viewer overlays update to show only matching objects.
4. **Given** an object is listed in the object analysis panel, **When** the user selects that object, **Then** the viewer highlights the object on the floor plan and pans/zooms to its bounding-box region.

---

### User Story 2 - Upload New Drawings and Monitor Processing Status (Priority: P2)

A user uploads a local PNG or JPG floor-plan drawing through the upload interface, tracks its validation and processing status, and opens the uploaded drawing in the viewer once ready. Uploaded drawings without supplied annotations are stored and displayed as unannotated user uploads rather than being misrepresented as annotated FloorPlanCAD dataset samples.

**Why this priority**: Supports user-provided floor-plan inputs beyond the pre-loaded dataset subset while enforcing honest separation between annotated dataset samples and unannotated uploads.

**Independent Test**: Can be tested independently by uploading a valid PNG/JPG image (verifying dimension extraction, original file preservation, `completed` status, and viewing) and uploading an invalid/corrupted file (verifying rejection, `failed` status, and a readable error message).

**Acceptance Scenarios**:

1. **Given** the user selects a valid PNG or JPG drawing file, **When** they submit the upload, **Then** the system validates the file, extracts image width, height, and channel count, stores the original file separately from derived outputs, creates a drawing record with source marked as user upload, and updates the processing status to completed.
2. **Given** a user uploads a PNG or JPG drawing without supplied annotations, **When** the drawing is viewed in the analyzer, **Then** it is clearly marked as having no ground-truth annotations and is not treated as a FloorPlanCAD dataset sample.
3. **Given** a user attempts to upload an unsupported file type, an empty file, or a corrupted image, **When** the upload is processed, **Then** the system rejects or marks the job as failed and displays a clear, actionable error message.
4. **Given** a processing job fails due to a transient error, **When** the user triggers a retry, **Then** the system re-runs the job and updates its status and basic processing log.

---

### User Story 3 - Compare Synthetic Revision A and Revision B Drawings (Priority: P3)

An engineer selects a clearly labeled synthetic Revision A / Revision B floor-plan pair and runs or views a revision comparison. The system aligns the images if needed, matches objects across revisions using class labels and spatial overlap (Intersection over Union / IoU), supplements object matching with image-level difference signals, and displays side-by-side views, a difference overlay, and a structured report of added, removed, and moved objects.

**Why this priority**: Answers the second core assignment question ("What changed between Revision A and Revision B?") using verifiable synthetic pairs with documented change manifests.

**Independent Test**: Can be tested independently by loading a synthetic Revision A / Revision B pair with a known change manifest, running comparison, and verifying that the detected added, removed, and moved objects and visual difference overlay match the manifest.

**Acceptance Scenarios**:

1. **Given** a synthetic Revision A and Revision B pair with a recorded change manifest, **When** the user opens the revision comparison view, **Then** both revisions are clearly labeled as synthetic test revisions (never as original dataset historical pairs) alongside their relationship metadata.
2. **Given** Revision B has known added, removed, and moved objects relative to Revision A, **When** comparison completes, **Then** the system classifies each change as `added`, `removed`, or `moved` using class-label and IoU matching, distinguishes object-level changes from image-level pixel differences, and records modified regions only where reliably supported.
3. **Given** comparison results are available, **When** the user inspects the difference overlay or selects a diff item, **Then** the viewer highlights the exact bounding-box location of the change on the drawing.

---

### User Story 4 - Correct Annotations and Inspect Audit History (Priority: P4)

During review, an engineer selects an existing annotation (or prediction, if present) in the drawing viewer, corrects its class label or supported attribute values, and saves the change. The system preserves the original annotation intact, stores the corrected value with a timestamp and local/default user identity, displays the updated annotation in the viewer, and maintains a viewable correction audit history.

**Why this priority**: Enables human-in-the-loop review and provides a verifiable audit trail without requiring enterprise authentication.

**Independent Test**: Can be tested independently by selecting an object on an ingested drawing, changing its class label (e.g., `chair` to `sofa`), saving, reloading the drawing, and confirming both the original preserved annotation and the new audit history entry are visible.

**Acceptance Scenarios**:

1. **Given** an annotated object is selected in the viewer or object panel, **When** the user submits a class label correction, **Then** the system preserves the original annotation value, saves the corrected value, records a timestamp and local/default user identity, and updates the displayed label and class counts.
2. **Given** one or more corrections have been saved for an object or drawing, **When** the user opens the correction history panel, **Then** all corrections are listed chronologically showing original value, corrected value, user identity, timestamp, and object/sample reference.

---

### User Story 5 - Demonstrate Supplementary Engineering Drawing Extraction (Priority: P5)

When demonstrating assignment capabilities not present in FloorPlanCAD—specifically title-block metadata, bill of materials (BOM) rows, manufacturing dimensions, and GD&T tolerances—a reviewer opens a separately labeled supplementary engineering drawing pack. The system displays those extracted fields while keeping them strictly isolated from FloorPlanCAD datasets and workflows.

**Why this priority**: Satisfies the assignment's supplementary engineering-drawing demonstration requirement without making false assumptions about FloorPlanCAD's anonymized symbol-spotting content.

**Independent Test**: Can be tested independently by loading a supplementary sample drawing with expected title-block/BOM/dimension/GD&T records and verifying the UI displays them with a clear "Supplementary Sample" label separate from FloorPlanCAD.

**Acceptance Scenarios**:

1. **Given** a supplementary engineering drawing sample is loaded, **When** the user views it in the supplementary tab/view, **Then** title-block fields, BOM items, dimensions, and GD&T annotations (where present in the sample) are displayed with clear attribution to the supplementary sample pack.
2. **Given** a FloorPlanCAD drawing is open, **When** the user inspects its extracted data, **Then** no title-block, BOM, or GD&T extraction is fabricated or assumed from FloorPlanCAD.

---

### Edge Cases

- **Unavailable or invalid FloorPlanCAD samples**: If a dataset sample is missing an image file, has corrupted image bytes, or contains malformed/missing `ground_truth` fields, the ingestion pipeline MUST skip or flag that sample with a recorded error rather than crashing the entire ingestion batch.
- **Missing segmentation masks**: Some detections or uploaded drawings may lack segmentation masks; the viewer and extractor MUST gracefully render bounding boxes without failing when masks are absent.
- **Zero-area or out-of-bounds normalized boxes**: Bounding boxes with negative values, values > 1.0, or zero width/height MUST be clamped or flagged during parsing so coordinate conversion never produces invalid pixel rectangles.
- **Unaligned or differently sized revision images**: If synthetic Revision A and Revision B differ slightly in resolution or alignment, the comparison workflow MUST align or normalize coordinates before computing IoU and pixel differences, or report an alignment error if dimensions are incompatible.
- **Ambiguous IoU matches in revision comparison**: When multiple objects of the same class overlap in a dense region, matching MUST use deterministic one-to-one assignment (highest IoU above threshold) rather than double-counting a single object as both unchanged and moved.
- **Unsupported upload formats or oversized files**: Non-PNG/JPG files (e.g., executable, corrupted binary, or unsupported CAD formats in MVP) MUST be rejected with a clear validation message.
- **Concurrent or repeated corrections**: Multiple sequential corrections to the same object MUST each append a new audit record while always preserving the original baseline annotation.

## Requirements *(mandatory)*

### Functional Requirements

#### Module 1: Dataset Ingestion

- **FR-001**: System MUST ingest a configurable, manageable subset (e.g., 50–200 samples) of `Voxel51/FloorPlanCAD` via Hugging Face / FiftyOne integration.
- **FR-002**: System MUST preserve each sample's dataset identifier (`sample_id`), source reference, image file path, and image metadata (width, height, channel count).
- **FR-003**: System MUST retrieve supplied `ground_truth` annotations for each ingested sample and record its provenance as `FloorPlanCAD` ground truth.
- **FR-004**: System MUST handle unavailable, missing, or malformed dataset samples gracefully by logging sample-level errors and continuing ingestion of valid samples.

#### Module 2: Drawing Upload

- **FR-005**: System MUST allow users to upload floor-plan drawing images in PNG and JPG formats.
- **FR-006**: System MUST validate uploaded files (file extension, readable image header/content, non-empty size) before accepting them.
- **FR-007**: System MUST extract and store image dimensions (width, height, channel count) for every uploaded drawing.
- **FR-008**: System MUST store original uploaded images separately from generated overlays and processed output files.
- **FR-009**: System MUST create a drawing record and associated processing status for each upload, and surface clear error messages when validation or processing fails.
- **FR-010**: System MUST NOT treat uploaded drawings without supplied annotations as annotated FloorPlanCAD dataset samples.

#### Module 3: Object Extraction

- **FR-011**: System MUST parse FloorPlanCAD `ground_truth` detections, extracting class labels, normalized bounding boxes (`x`, `y`, `width`, `height`), and segmentation masks when available.
- **FR-012**: System MUST convert normalized bounding-box coordinates (`[0, 1]`) into accurate image-pixel coordinates using the drawing's stored width and height.
- **FR-013**: System MUST support all 30 FloorPlanCAD classes (28 countable thing classes across doors, windows/openings, stairs, appliances, furniture, equipment, plus 2 stuff/region classes: `wall` and `parking`).
- **FR-014**: System MUST preserve sample IDs and source references on every extracted object record.
- **FR-015**: System MUST explicitly distinguish supplied ground-truth annotations from model predictions (if any prediction model is added) and MUST NEVER label ground truth as a model prediction.

#### Module 4: Object Visualization

- **FR-016**: System MUST provide an interactive drawing viewer supporting smooth pan and zoom on floor-plan images.
- **FR-017**: System MUST render toggleable bounding-box overlays, segmentation-mask overlays (when available), and class labels aligned to the drawing's pixel coordinates.
- **FR-018**: System MUST display per-class object counts and support filtering displayed objects and overlays by one or more of the 30 classes.
- **FR-019**: System MUST allow users to select an object in the object list or on the canvas and navigate directly between object records and their locations on the drawing.

#### Module 5: Revision Comparison

- **FR-020**: System MUST support clearly labeled synthetic Revision A and Revision B drawing pairs, storing their revision relationship and linking each synthetic pair to a documented change manifest and expected result.
- **FR-021**: System MUST align Revision A and Revision B images where necessary prior to comparison.
- **FR-022**: System MUST compare objects between Revision A and Revision B using class labels and spatial overlap (Intersection over Union / IoU) to detect `added`, `removed`, and `moved` objects.
- **FR-023**: System MUST classify modified regions only where the comparison method reliably supports that claim, and MUST clearly distinguish object-level changes from image-level pixel difference signals.
- **FR-024**: System MUST generate visual difference overlays and a structured revision comparison report persisted with class, location, change type, and source sample reference.

#### Module 6: Corrections

- **FR-025**: Users MUST be able to select an existing annotation (or prediction) and correct its class label or supported attribute values.
- **FR-026**: System MUST preserve the original annotation value unchanged while storing the corrected value for display.
- **FR-027**: System MUST record a timestamp, sample/object reference, and user identity (using a simple local/default user identity for this POC without requiring authentication) for every correction.
- **FR-028**: System MUST maintain and display a chronological correction audit history and reflect corrected values in the viewer and object counts.

#### Module 7: Processing Status

- **FR-029**: System MUST track processing states (`pending`, `processing`, `completed`, `failed`) for ingestion, upload, and comparison jobs without requiring complex distributed job infrastructure.
- **FR-030**: System MUST record and display readable error messages and basic processing logs when a job fails, and support retrying failed jobs where appropriate.

#### Module 8: Supplementary Drawing Features

- **FR-031**: Title-block extraction, BOM extraction, manufacturing dimensions, and GD&T tolerances MUST be treated strictly as supplementary functionality demonstrated only with separately prepared engineering drawing samples (`sample_data/supplementary_drawings/`).
- **FR-032**: System MUST NOT assume FloorPlanCAD drawings contain title blocks, BOMs, dimensions, or GD&T tolerances, and MUST clearly label supplementary views and data as separate from FloorPlanCAD.
- **FR-033**: In the MVP, supplementary support is scoped to displaying pre-verified/sample-pack title-block, BOM, dimension, and GD&T records for demonstration; full automated OCR/CAD parsing of arbitrary engineering drawings is optional/post-MVP.

#### Module 9: Testing and Evaluation

- **FR-034**: Automated tests MUST verify dataset loading, annotation parsing, normalized-to-pixel coordinate conversion, per-class object counts, PNG/JPG image uploads (valid and invalid), revision comparison (added/removed/moved detection and difference overlays), manual corrections, and correction audit history.
- **FR-035**: Model training and LLM integration MUST NOT be mandatory for the baseline POC; object-detection evaluation metrics (e.g., precision, recall, mAP, mask IoU) are required only if a prediction model is implemented.

### Key Entities

- **`drawings`**: Represents a user-uploaded or ingested drawing file, storing filename, source type (dataset vs. user upload vs. supplementary), file path, image width/height/channels, and creation timestamp.
- **`drawing_samples`**: Represents a `Voxel51/FloorPlanCAD` dataset sample, linking to `drawings` and storing `sample_id`, dataset split/subset reference, and source metadata.
- **`annotation_classes`**: Reference catalog of the 30 supported FloorPlanCAD classes (28 countable thing classes and 2 stuff/region classes: `wall`, `parking`), including category group.
- **`drawing_objects`**: Represents an extracted architectural object or region on a drawing, storing class reference, annotation origin (`ground_truth` vs. `prediction`), normalized bounding box, pixel bounding box, optional segmentation mask reference, confidence (for predictions), and current effective label.
- **`revisions`**: Represents a drawing revision (e.g., synthetic Revision A or Revision B), linking to its parent/baseline revision, drawing record, synthetic flag, and change manifest reference.
- **`revision_diffs`**: Represents a detected change between two revisions, storing comparison run reference, change type (`added`, `removed`, `moved`, `modified_region`), object class, bounding-box location, IoU/confidence signal, and difference overlay reference.
- **`corrections`**: Audit trail of manual annotation edits, storing object reference, original value, corrected value, user identity (local/default POC user), and timestamp.
- **`processing_jobs`**: Tracks ingestion, upload, and comparison job execution, storing job type, target reference, status (`pending`, `processing`, `completed`, `failed`), error message, retry count, and basic log entries.
- **Supplementary Entities (Supplementary Pack Only)**: `title_blocks` (drawing number, title, revision, author/date), `bom_items` (item number, part name, quantity, material), and `annotations` (manufacturing dimensions, GD&T tolerances, notes) linked exclusively to supplementary engineering drawings.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A subset of `Voxel51/FloorPlanCAD` (at least 50 samples) loads into the application with 100% of valid samples preserving `sample_id`, image dimensions, and source references, and any invalid samples logged without halting ingestion.
- **SC-002**: All 30 FloorPlanCAD classes are recognized and accurately counted per drawing, with normalized-to-pixel bounding-box conversions matching expected pixel coordinates within 1 pixel across test cases.
- **SC-003**: Users can upload valid PNG/JPG drawings, see image dimensions and `completed` status, and receive clear, readable error messages for invalid files within a single upload workflow.
- **SC-004**: Users can pan, zoom, toggle bounding-box and mask overlays, filter by class, and navigate from any object record to its exact drawing location in the interactive viewer.
- **SC-005**: On synthetic Revision A / Revision B test pairs with documented change manifests, the comparison engine achieves 100% identification of known added, removed, and moved objects and renders corresponding difference overlays.
- **SC-006**: Users can correct an annotation label and view both the preserved original value and the timestamped audit record immediately after saving and across page reloads.
- **SC-007**: All core backend and frontend behaviors (dataset loading, annotation parsing, coordinate conversion, counts, uploads, revision diffing, overlays, corrections, audit history) are covered by automated tests that pass cleanly.
- **SC-008**: Project documentation (`README.md` and `docs/ARCHITECTURE.md`) accurately describes setup, dependencies, coordinate mapping, revision comparison, dataset limitations, and supplementary sample separation.

## Scope Boundaries & Out-of-Scope Functionality

### Included in MVP

- `Voxel51/FloorPlanCAD` subset ingestion and ground-truth annotation visualization (30 classes).
- PNG/JPG drawing upload with validation, dimension extraction, and local file storage separation.
- Interactive pan-and-zoom viewer with bounding-box/mask overlays, class counts, class filtering, and object-to-location navigation.
- Synthetic Revision A / Revision B comparison with change manifests, IoU-based added/removed/moved detection, image-level difference overlays, and comparison reports.
- Manual annotation correction with original-value preservation and audit history using a local/default POC user.
- Job processing status tracking, readable errors, basic logs, and retry support.
- Supplementary engineering drawing demonstration using a separate sample pack (`sample_data/supplementary_drawings/`).
- Automated test suite and setup/architecture documentation.

### Optional Post-MVP Extensions

- Original SVG vector parsing (only if verified available in the downloaded samples).
- PDF or DXF drawing upload and parsing.
- Custom object-detection/segmentation model training and evaluation metrics (precision, recall, mAP, mask IoU).
- Automated OCR or vision-capable LLM interpretation for supplementary engineering drawings.

### Explicitly Out of Scope

- Enterprise authentication, role-based access control (RBAC), or multi-tenant user management.
- Distributed job queues, microservices, or cloud deployment/object-storage infrastructure.
- 3D CAD (STEP/IGES) geometry processing.
- Assuming or fabricating title blocks, BOMs, manufacturing dimensions, or GD&T tolerances from FloorPlanCAD samples.
- Commercial redistribution of `Voxel51/FloorPlanCAD` prior to resolving the `cc-by-sa-4.0` vs. `CC BY-NC 4.0` license discrepancy.

## Assumptions & Dependencies

- **Primary Dataset**: Depends on `Voxel51/FloorPlanCAD` availability via Hugging Face / FiftyOne (hosted FiftyOne version contains 5,308 samples; original collection is 15,663 drawings; hosted version is treated as a test/evaluation split rather than a full train/val/test split).
- **Dataset Content**: FloorPlanCAD drawings are cropped and anonymized architectural floor plans with sensitive text removed; they do not contain reliable title blocks, BOMs, or GD&T tolerances.
- **Synthetic Revisions**: Because FloorPlanCAD does not provide paired historical revisions, Revision A / Revision B pairs are created synthetically with explicit change manifests and expected results.
- **Local POC Environment**: The application runs locally with separate `frontend/` and `backend/` directories, local filesystem storage, and a Supabase (PostgreSQL) database connected via `DATABASE_URL` in `.env`; no external AI/LLM service or authentication provider is required.
