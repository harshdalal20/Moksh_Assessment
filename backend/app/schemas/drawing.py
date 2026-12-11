"""Pydantic v2 schemas for drawing metadata and upload responses."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ProcessingJobSchema


class DrawingSummary(BaseModel):
    """Summary representation of a drawing record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    filename: str
    source_type: Literal["floorplancad", "user_upload", "supplementary"]
    source_format: str = "png"
    mime_type: Literal["image/png", "image/jpeg"]
    width: int
    height: int
    channels: int
    parent_drawing_id: UUID | None = None
    sheet_number: int = 1
    total_sheets: int = 1
    has_ground_truth: bool
    processing_status: Literal["pending", "processing", "completed", "failed"]
    created_at: datetime


class DrawingDetail(DrawingSummary):
    """Detailed representation of a drawing record including storage path."""

    file_path: str
    original_file_path: str | None = None
    vector_metadata: dict[str, Any] | None = None


class DrawingListResponse(BaseModel):
    """Paginated list of drawings."""

    items: list[DrawingSummary]
    total: int


class DrawingUploadResponse(BaseModel):
    """Response payload for POST /api/v1/drawings/upload."""

    drawing: DrawingDetail
    job: ProcessingJobSchema
    sheets: list[DrawingDetail] = Field(default_factory=list)
