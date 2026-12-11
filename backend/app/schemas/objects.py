"""Pydantic v2 schemas for extracted drawing objects, counts, and dashboard summary."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.classes import get_class_def
from app.services.extraction.coordinates import normalized_to_pixel_bbox

if TYPE_CHECKING:
    from app.models.drawing import DrawingObject


class PixelBBoxSchema(BaseModel):
    """Pixel-space axis-aligned bounding box."""

    x: int
    y: int
    width: int
    height: int


class DrawingObjectSchema(BaseModel):
    """Extracted architectural object with normalized and pixel coordinates."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    drawing_id: UUID
    class_id: int
    original_label: str
    current_label: str
    category_group: str
    is_stuff: bool
    display_color: str
    annotation_source: Literal["ground_truth", "prediction"]
    source_sample_id: str | None = None
    bbox_x: float
    bbox_y: float
    bbox_w: float
    bbox_h: float
    pixel_bbox: PixelBBoxSchema
    mask_data: dict[str, Any] | list[Any] | None = None
    confidence: float | None = None
    is_corrected: bool
    created_at: datetime

    @classmethod
    def from_orm_object(
        cls,
        obj: DrawingObject,
        image_width: int,
        image_height: int,
    ) -> DrawingObjectSchema:
        """Build a DrawingObjectSchema with computed pixel_bbox and class metadata."""
        ann_cls = getattr(obj, "annotation_class", None)
        cls_def = get_class_def(obj.current_label)
        category_group = (
            ann_cls.category_group
            if ann_cls is not None
            else (cls_def.category_group if cls_def else "unknown")
        )
        is_stuff = (
            ann_cls.is_stuff
            if ann_cls is not None
            else (cls_def.is_stuff if cls_def else False)
        )
        display_color = (
            ann_cls.display_color
            if ann_cls is not None
            else (cls_def.display_color if cls_def else "#64748B")
        )
        px = normalized_to_pixel_bbox(
            obj.bbox_x,
            obj.bbox_y,
            obj.bbox_w,
            obj.bbox_h,
            image_width,
            image_height,
        )
        return cls(
            id=obj.id,
            drawing_id=obj.drawing_id,
            class_id=obj.class_id,
            original_label=obj.original_label,
            current_label=obj.current_label,
            category_group=category_group,
            is_stuff=is_stuff,
            display_color=display_color,
            annotation_source=obj.annotation_source,  # type: ignore[arg-type]
            source_sample_id=obj.source_sample_id,
            bbox_x=obj.bbox_x,
            bbox_y=obj.bbox_y,
            bbox_w=obj.bbox_w,
            bbox_h=obj.bbox_h,
            pixel_bbox=PixelBBoxSchema(
                x=px.x, y=px.y, width=px.width, height=px.height
            ),
            mask_data=obj.mask_data,
            confidence=obj.confidence,
            is_corrected=obj.is_corrected,
            created_at=obj.created_at,
        )


class DrawingObjectListResponse(BaseModel):
    """Response payload for GET /api/v1/drawings/{drawing_id}/objects."""

    drawing_id: UUID
    has_ground_truth: bool
    items: list[DrawingObjectSchema]


class ClassCountSchema(BaseModel):
    """Per-class object count item."""

    class_name: str
    category_group: str
    is_stuff: bool
    display_color: str
    count: int


class CategoryGroupCountSchema(BaseModel):
    """Per-category-group object count item."""

    category_group: str
    count: int


class DrawingObjectCountsResponse(BaseModel):
    """Response payload for GET /api/v1/drawings/{drawing_id}/objects/counts."""

    drawing_id: UUID
    total: int
    by_class: list[ClassCountSchema]
    by_category_group: list[CategoryGroupCountSchema] = Field(default_factory=list)


class DashboardComparisonSummary(BaseModel):
    """Recent revision comparison summary for the dashboard."""

    comparison_id: UUID
    revision_a_id: UUID
    revision_b_id: UUID
    diff_count: int
    created_at: datetime


class DashboardSummaryResponse(BaseModel):
    """Response payload for GET /api/v1/dashboard/summary."""

    total_drawings: int
    dataset_samples: int
    uploaded_drawings: int
    processed_drawings: int
    total_objects: int
    recent_comparisons: list[DashboardComparisonSummary] = Field(default_factory=list)
