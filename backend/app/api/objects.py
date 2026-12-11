"""Object extraction, class taxonomy, and drawing image streaming endpoints."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import NotFoundError
from app.core.seed import seed_annotation_classes
from app.models.drawing import AnnotationClass, Drawing, DrawingObject
from app.schemas.common import AnnotationClassListResponse, AnnotationClassSchema
from app.schemas.objects import (
    CategoryGroupCountSchema,
    ClassCountSchema,
    DrawingObjectCountsResponse,
    DrawingObjectListResponse,
    DrawingObjectSchema,
)
from app.services.extraction.counter import count_drawing_objects

router = APIRouter(tags=["objects"])


def _get_drawing_or_404(db: Session, drawing_id: UUID) -> Drawing:
    drawing = db.get(Drawing, drawing_id)
    if drawing is None:
        raise NotFoundError(
            f"Drawing '{drawing_id}' was not found.",
            code="DRAWING_NOT_FOUND",
        )
    return drawing


@router.get("/drawings/{drawing_id}/objects", response_model=DrawingObjectListResponse)
def list_drawing_objects(
    drawing_id: UUID,
    class_name: list[str] | None = Query(default=None),
    source: Literal["ground_truth", "prediction"] | None = Query(default=None),
    db: Session = Depends(get_db),
) -> DrawingObjectListResponse:
    """Return extracted objects for a drawing with normalized and pixel coordinates."""
    drawing = _get_drawing_or_404(db, drawing_id)

    stmt = (
        select(DrawingObject)
        .options(joinedload(DrawingObject.annotation_class))
        .where(DrawingObject.drawing_id == drawing_id)
    )
    if class_name:
        stmt = stmt.where(DrawingObject.current_label.in_(class_name))
    if source is not None:
        stmt = stmt.where(DrawingObject.annotation_source == source)

    objects = db.scalars(stmt.order_by(DrawingObject.created_at.asc())).all()
    items = [
        DrawingObjectSchema.from_orm_object(obj, drawing.width, drawing.height)
        for obj in objects
    ]
    return DrawingObjectListResponse(
        drawing_id=drawing.id,
        has_ground_truth=drawing.has_ground_truth,
        items=items,
    )


@router.get(
    "/drawings/{drawing_id}/objects/counts",
    response_model=DrawingObjectCountsResponse,
)
def get_drawing_object_counts(
    drawing_id: UUID,
    db: Session = Depends(get_db),
) -> DrawingObjectCountsResponse:
    """Return per-class and category-group object counts for a drawing."""
    drawing = _get_drawing_or_404(db, drawing_id)
    summary = count_drawing_objects(db, drawing.id)
    return DrawingObjectCountsResponse(
        drawing_id=drawing.id,
        total=summary.total,
        by_class=[
            ClassCountSchema(
                class_name=item.class_name,
                category_group=item.category_group,
                is_stuff=item.is_stuff,
                display_color=item.display_color,
                count=item.count,
            )
            for item in summary.by_class
        ],
        by_category_group=[
            CategoryGroupCountSchema(
                category_group=group.category_group,
                count=group.count,
            )
            for group in summary.by_category_group
        ],
    )


@router.get("/objects/{object_id}", response_model=DrawingObjectSchema)
def get_object_detail(
    object_id: UUID,
    db: Session = Depends(get_db),
) -> DrawingObjectSchema:
    """Return a single extracted object with pixel coordinates and mask metadata."""
    obj = db.scalar(
        select(DrawingObject)
        .options(
            joinedload(DrawingObject.annotation_class),
            joinedload(DrawingObject.drawing),
        )
        .where(DrawingObject.id == object_id)
    )
    if obj is None:
        raise NotFoundError(
            f"Object '{object_id}' was not found.",
            code="OBJECT_NOT_FOUND",
        )
    return DrawingObjectSchema.from_orm_object(
        obj, obj.drawing.width, obj.drawing.height
    )


@router.get("/classes", response_model=AnnotationClassListResponse)
def list_annotation_classes(
    db: Session = Depends(get_db),
) -> AnnotationClassListResponse:
    """Return the 30 canonical FloorPlanCAD annotation classes."""
    rows = db.scalars(select(AnnotationClass).order_by(AnnotationClass.id.asc())).all()
    if len(rows) < 30:
        seed_annotation_classes(db)
        rows = db.scalars(
            select(AnnotationClass).order_by(AnnotationClass.id.asc())
        ).all()
    return AnnotationClassListResponse(
        items=[AnnotationClassSchema.model_validate(row) for row in rows]
    )


@router.get("/drawings/{drawing_id}/image")
def get_drawing_image(
    drawing_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Stream the original image file for a drawing."""
    drawing = _get_drawing_or_404(db, drawing_id)
    storage_root = settings.storage_root_path.resolve()
    image_path = (storage_root / drawing.file_path).resolve()

    if not image_path.is_relative_to(storage_root) or not image_path.is_file():
        raise NotFoundError(
            f"Image file for drawing '{drawing_id}' was not found on disk.",
            code="IMAGE_FILE_NOT_FOUND",
        )

    return FileResponse(
        path=str(image_path),
        media_type=drawing.mime_type,
        filename=drawing.filename,
    )
