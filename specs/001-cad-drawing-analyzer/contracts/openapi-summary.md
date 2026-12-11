# API Contracts: CAD & Engineering Drawing Analyzer

**Base URL**: `/api/v1` | **Content-Type**: `application/json` (except `multipart/form-data` for uploads and `image/*` for image streaming)

## Standard Error Response Schema

```json
{
  "detail": "Human-readable error message",
  "code": "VALIDATION_ERROR"
}
```

## 1. Dashboard & Health

- **`GET /api/v1/health`** -> `200 OK` `{ "status": "ok", "database": "connected" }`
- **`GET /api/v1/dashboard/summary`** -> `200 OK`
  - Response: `{ "total_drawings": int, "dataset_samples": int, "uploaded_drawings": int, "processed_drawings": int, "total_objects": int, "recent_comparisons": [...] }`

## 2. Dataset Endpoints (`/api/v1/dataset`)

| Method | Path | Request | Response | Errors | Functionality |
|---|---|---|---|---|---|
| `POST` | `/dataset/ingest` | `{ "source": "local_subset" \| "huggingface", "limit": 50 }` | `202 Accepted` `{ "job_id": UUID, "status": "pending" \| "completed", "ingested_count": int, "skipped_count": int }` | `400` invalid limit/source, `500` ingestion failure | Loads FloorPlanCAD subset, extracts dimensions & `ground_truth` detections, logs unavailable samples |
| `GET` | `/dataset/samples` | Query: `skip`, `limit`, `class_name` (optional) | `200 OK` `{ "items": [SampleSummary], "total": int }` | `400` invalid query params | Lists ingested FloorPlanCAD samples with `sample_id`, dimensions, object count |
| `GET` | `/dataset/samples/{sample_id}` | Path: `sample_id` | `200 OK` `SampleDetail` (drawing metadata + source metadata) | `404` sample not found | Retrieves single FloorPlanCAD sample details |
| `GET` | `/dataset/samples/{sample_id}/annotations` | Path: `sample_id`, Query: `class_name` | `200 OK` `{ "sample_id": str, "annotation_source": "ground_truth", "items": [DrawingObject] }` | `404` sample not found | Retrieves ground-truth annotations with normalized & pixel boxes |

## 3. Drawing & Upload Endpoints (`/api/v1/drawings`)

| Method | Path | Request | Response | Errors | Functionality |
|---|---|---|---|---|---|
| `POST` | `/drawings/upload` | `multipart/form-data`: `file` (PNG/JPG) | `201 Created` `{ "drawing": DrawingDetail, "job": ProcessingJob }` | `400` empty/corrupt image, `415` unsupported media type, `413` file too large | Validates PNG/JPG, extracts width/height/channels, saves to `originals/`, creates `user_upload` record (`has_ground_truth: false`) |
| `GET` | `/drawings` | Query: `source_type`, `status`, `skip`, `limit` | `200 OK` `{ "items": [DrawingSummary], "total": int }` | `400` invalid filter | Lists all drawings (dataset, uploaded, supplementary) |
| `GET` | `/drawings/{drawing_id}` | Path: `drawing_id` (UUID) | `200 OK` `DrawingDetail` | `404` drawing not found | Retrieves drawing metadata and processing status |
| `GET` | `/drawings/{drawing_id}/image` | Path: `drawing_id` (UUID) | `200 OK` binary image (`image/png` or `image/jpeg`) | `404` drawing or file missing | Streams original drawing image |
| `GET` | `/drawings/{drawing_id}/status` | Path: `drawing_id` (UUID) | `200 OK` `ProcessingJob` | `404` drawing/job not found | Retrieves latest processing status and logs |

## 4. Object Extraction & Analysis Endpoints (`/api/v1/objects`)

| Method | Path | Request | Response | Errors | Functionality |
|---|---|---|---|---|---|
| `GET` | `/drawings/{drawing_id}/objects` | Query: `class_name` (repeatable), `source` (`ground_truth` \| `prediction`) | `200 OK` `{ "drawing_id": UUID, "has_ground_truth": bool, "items": [DrawingObject] }` | `404` drawing not found | Returns extracted objects with normalized & pixel coordinates |
| `GET` | `/drawings/{drawing_id}/objects/counts` | Path: `drawing_id` | `200 OK` `{ "drawing_id": UUID, "total": int, "by_class": [{ "class_name": str, "category_group": str, "is_stuff": bool, "count": int }] }` | `404` drawing not found | Returns per-class object counts |
| `GET` | `/objects/{object_id}` | Path: `object_id` (UUID) | `200 OK` `DrawingObjectDetail` | `404` object not found | Returns individual object details, coordinates, mask, and correction flag |
| `GET` | `/classes` | None | `200 OK` `{ "items": [AnnotationClass] }` | — | Lists all 30 FloorPlanCAD classes and category groups |

## 5. Revision Comparison Endpoints (`/api/v1/revisions`)

| Method | Path | Request | Response | Errors | Functionality |
|---|---|---|---|---|---|
| `GET` | `/revisions` | Query: `pair_key` | `200 OK` `{ "pairs": [RevisionPairSummary] }` | — | Lists registered synthetic Revision A / B pairs |
| `POST` | `/revisions/pairs` | `{ "pair_key": str, "revision_a_drawing_id": UUID, "revision_b_drawing_id": UUID, "manifest_path": str \| null, "notes": str \| null }` | `201 Created` `RevisionPairSummary` | `400` invalid pair, `404` drawing not found, `409` duplicate pair_key | Registers a synthetic Revision A / B pair |
| `POST` | `/revisions/compare` | `{ "revision_a_id": UUID, "revision_b_id": UUID, "iou_match_threshold": 0.3, "iou_unchanged_threshold": 0.85, "move_threshold_px": 10.0 }` | `200 OK` `RevisionComparisonReport` | `400` incompatible images, `404` revision not found | Runs alignment, IoU matching, pixel diffing, generates overlay, persists `revision_diffs` |
| `GET` | `/revisions/comparisons/{comparison_id}` | Path: `comparison_id` (UUID) | `200 OK` `RevisionComparisonReport` | `404` comparison not found | Retrieves added, removed, moved counts and diff items |
| `GET` | `/revisions/comparisons/{comparison_id}/overlay` | Path: `comparison_id` (UUID) | `200 OK` `image/png` | `404` overlay not found | Streams generated difference overlay image |

## 6. Correction & Audit Endpoints (`/api/v1/corrections`)

| Method | Path | Request | Response | Errors | Functionality |
|---|---|---|---|---|---|
| `POST` | `/objects/{object_id}/corrections` | `{ "corrected_label": str, "user_identity": "local-engineer", "notes": str \| null }` | `201 Created` `{ "object": DrawingObject, "correction": CorrectionRecord }` | `400` unknown class label, `404` object not found | Preserves `original_label`, updates `current_label`, appends `corrections` audit record |
| `GET` | `/drawings/{drawing_id}/corrections` | Path: `drawing_id` | `200 OK` `{ "items": [CorrectionRecord] }` | `404` drawing not found | Lists chronological correction history for a drawing |
| `GET` | `/corrections` | Query: `skip`, `limit` | `200 OK` `{ "items": [CorrectionRecord], "total": int }` | — | Lists global correction audit history |

## 7. Processing Jobs & Supplementary Endpoints

- **`GET /api/v1/jobs/{job_id}`** -> `200 OK` `ProcessingJob` (`404` if missing)
- **`POST /api/v1/jobs/{job_id}/retry`** -> `202 Accepted` `ProcessingJob` (`400` if job is not in `failed` state, `404` if missing)
- **`GET /api/v1/supplementary/drawings`** -> `200 OK` `{ "items": [SupplementaryDrawingSummary] }`
- **`GET /api/v1/supplementary/drawings/{drawing_id}`** -> `200 OK` `{ "drawing": DrawingDetail, "title_block": TitleBlock \| null, "bom_items": [...], "annotations": [...] }` (`404` if not found or not `supplementary`)
