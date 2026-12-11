"""AI status and Gemini multimodal drawing object prediction endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings, get_settings
from app.core.database import get_db
from app.core.errors import NotFoundError
from app.core.seed import seed_annotation_classes
from app.core.storage import resolve_drawing_file_path
from app.models.drawing import AnnotationClass, Drawing, DrawingObject
from app.schemas.objects import DrawingObjectSchema
from app.services.ai.drawing_ai import detect_floorplan_objects_with_gemini
from app.workers.job_runner import (
    create_job,
    mark_completed,
    mark_failed,
    mark_processing,
)

router = APIRouter(tags=["ai"])


class AiStatusResponse(BaseModel):
    """Public AI configuration status (never exposes API keys)."""

    provider: str
    configured: bool
    model: str


class DrawingAnalyzeResponse(BaseModel):
    """Response payload for POST /api/v1/drawings/{drawing_id}/analyze."""

    drawing_id: UUID
    model: str
    predicted_count: int
    job_id: UUID
    items: list[DrawingObjectSchema]


def _get_class_id_map(db: Session) -> dict[str, int]:
    rows = db.scalars(select(AnnotationClass)).all()
    if len(rows) < 30:
        seed_annotation_classes(db)
        rows = db.scalars(select(AnnotationClass)).all()
    return {row.name: row.id for row in rows}


@router.get("/ai/status", response_model=AiStatusResponse)
def get_ai_status(settings: Settings = Depends(get_settings)) -> AiStatusResponse:
    """Return whether Gemini AI is configured and which model is active."""
    return AiStatusResponse(
        provider="gemini",
        configured=settings.gemini_configured,
        model=settings.gemini_model,
    )


@router.post(
    "/drawings/{drawing_id}/analyze",
    response_model=DrawingAnalyzeResponse,
)
def analyze_drawing_with_gemini(
    drawing_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DrawingAnalyzeResponse:
    """Run Gemini Vision object detection on a drawing and store results as predictions.

    Ground-truth objects (annotation_source='ground_truth') are preserved untouched.
    """
    drawing = db.get(Drawing, drawing_id)
    if drawing is None:
        raise NotFoundError(
            f"Drawing '{drawing_id}' was not found.",
            code="DRAWING_NOT_FOUND",
        )

    image_path = resolve_drawing_file_path(
        drawing.file_path, settings.storage_root_path, REPO_ROOT
    )
    if image_path is None:
        raise NotFoundError(
            f"Image file for drawing '{drawing_id}' was not found on disk.",
            code="DRAWING_FILE_NOT_FOUND",
        )

    job = create_job(
        db,
        job_type="drawing_upload",
        target_id=drawing.id,
        initial_message=f"Starting Gemini ({settings.gemini_model}) symbol analysis for '{drawing.filename}'.",
    )
    mark_processing(db, job.id, "Sending drawing to Gemini Vision API.")

    try:
        detections = detect_floorplan_objects_with_gemini(
            image_path=image_path,
            image_width=drawing.width,
            image_height=drawing.height,
            settings=settings,
        )
    except Exception as exc:
        mark_failed(db, job.id, str(exc))
        raise

    class_id_by_name = _get_class_id_map(db)

    # Replace only prior AI predictions; ground_truth annotations stay intact.
    db.execute(
        delete(DrawingObject).where(
            DrawingObject.drawing_id == drawing.id,
            DrawingObject.annotation_source == "prediction",
        )
    )

    created_objects: list[DrawingObject] = []
    for det in detections:
        class_id = class_id_by_name.get(det.label)
        if class_id is None:
            continue
        obj = DrawingObject(
            drawing_id=drawing.id,
            class_id=class_id,
            original_label=det.label,
            current_label=det.label,
            annotation_source="prediction",
            source_sample_id=None,
            bbox_x=det.bbox_x,
            bbox_y=det.bbox_y,
            bbox_w=det.bbox_w,
            bbox_h=det.bbox_h,
            mask_data=None,
            confidence=det.confidence,
            is_corrected=False,
        )
        db.add(obj)
        created_objects.append(obj)

    db.commit()
    for obj in created_objects:
        db.refresh(obj)

    mark_completed(
        db,
        job.id,
        f"Gemini detected {len(created_objects)} predicted object(s).",
    )

    return DrawingAnalyzeResponse(
        drawing_id=drawing.id,
        model=settings.gemini_model,
        predicted_count=len(created_objects),
        job_id=job.id,
        items=[
            DrawingObjectSchema.from_orm_object(obj, drawing.width, drawing.height)
            for obj in created_objects
        ],
    )
