"""Pydantic v2 schemas for FloorPlanCAD dataset ingestion and sample browsing."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.objects import DrawingObjectSchema


class DatasetIngestRequest(BaseModel):
    """Request payload for POST /api/v1/dataset/ingest."""

    source: Literal["local_subset", "huggingface"] = "local_subset"
    limit: int = Field(default=50, ge=1, le=200)


class DatasetIngestResponse(BaseModel):
    """Response payload for POST /api/v1/dataset/ingest."""

    job_id: UUID
    status: Literal["pending", "completed"]
    ingested_count: int
    skipped_count: int
    warnings: list[str] = Field(default_factory=list)


class SampleSummary(BaseModel):
    """Summary representation of an ingested FloorPlanCAD sample."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    drawing_id: UUID
    sample_id: str
    dataset_name: str
    split: str
    filename: str
    width: int
    height: int
    channels: int
    object_count: int
    has_ground_truth: bool
    ingested_at: datetime


class SampleDetail(SampleSummary):
    """Detailed representation of an ingested FloorPlanCAD sample."""

    file_path: str
    mime_type: str
    source_metadata: dict[str, Any] = Field(default_factory=dict)


class SampleListResponse(BaseModel):
    """Paginated list of FloorPlanCAD samples."""

    items: list[SampleSummary]
    total: int


class SampleAnnotationsResponse(BaseModel):
    """Ground-truth annotations for a single FloorPlanCAD sample."""

    sample_id: str
    drawing_id: UUID
    annotation_source: Literal["ground_truth"] = "ground_truth"
    items: list[DrawingObjectSchema]
