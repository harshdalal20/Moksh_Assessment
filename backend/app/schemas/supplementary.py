"""Pydantic v2 schemas for isolated supplementary engineering drawings."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.drawing import DrawingDetail


class TitleBlockSchema(BaseModel):
    """Title-block metadata for a supplementary engineering drawing."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    drawing_number: str
    title: str
    revision: str
    author: str | None = None
    date: str | None = None
    scale: str | None = None
    units: str | None = None
    material: str | None = None
    bbox_x: float | None = None
    bbox_y: float | None = None
    bbox_w: float | None = None
    bbox_h: float | None = None
    sheet_number: int = 1


class BomItemSchema(BaseModel):
    """Bill of Materials (BOM) row for a supplementary engineering drawing."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    parent_item_id: UUID | None = None
    assembly_level: int = 0
    item_number: int
    part_number: str
    description: str
    quantity: int
    material: str | None = None
    bbox_x: float | None = None
    bbox_y: float | None = None
    bbox_w: float | None = None
    bbox_h: float | None = None
    sheet_number: int = 1


class SupplementaryAnnotationSchema(BaseModel):
    """Dimension or GD&T annotation for a supplementary engineering drawing."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    annotation_type: Literal["dimension", "gdt", "note"]
    text: str
    bbox_x: float
    bbox_y: float
    bbox_w: float
    bbox_h: float
    sheet_number: int = 1
    rotation_deg: float | None = None


class SupplementaryDrawingSummary(BaseModel):
    """Summary item returned by GET /api/v1/supplementary/drawings."""

    id: UUID
    filename: str
    width: int
    height: int
    attribution: str
    title_block_title: str | None = None
    drawing_number: str | None = None
    bom_count: int
    annotation_count: int
    created_at: datetime


class SupplementaryDrawingListResponse(BaseModel):
    """Response payload for GET /api/v1/supplementary/drawings."""

    items: list[SupplementaryDrawingSummary]


class SupplementaryDrawingDetailResponse(BaseModel):
    """Response payload for GET /api/v1/supplementary/drawings/{drawing_id}."""

    drawing: DrawingDetail
    attribution: str
    extraction_method: str | None = None
    title_block: TitleBlockSchema | None = None
    bom_items: list[BomItemSchema]
    annotations: list[SupplementaryAnnotationSchema]


class TitleBlockUpdateRequest(BaseModel):
    """Engineer override payload for PATCH /supplementary/drawings/{id}/title-block."""

    drawing_number: str | None = Field(default=None, min_length=1, max_length=128)
    title: str | None = Field(default=None, min_length=1, max_length=255)
    revision: str | None = Field(default=None, min_length=1, max_length=32)
    author: str | None = Field(default=None, max_length=128)
    date: str | None = Field(default=None, max_length=64)
    scale: str | None = Field(default=None, max_length=64)
    units: str | None = Field(default=None, max_length=32)
    material: str | None = Field(default=None, max_length=128)
    user_identity: str | None = Field(default=None, max_length=128)
    notes: str | None = None


class BomItemUpdateRequest(BaseModel):
    """Engineer override payload for PATCH /supplementary/bom-items/{id}."""

    part_number: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, min_length=1)
    quantity: int | None = Field(default=None, ge=1)
    material: str | None = Field(default=None, max_length=128)
    assembly_level: int | None = Field(default=None, ge=0)
    user_identity: str | None = Field(default=None, max_length=128)
    notes: str | None = None


class SupplementaryAnnotationUpdateRequest(BaseModel):
    """Engineer override payload for PATCH /supplementary/annotations/{id}."""

    annotation_type: Literal["dimension", "gdt", "note"] | None = None
    text: str | None = Field(default=None, min_length=1)
    user_identity: str | None = Field(default=None, max_length=128)
    notes: str | None = None
