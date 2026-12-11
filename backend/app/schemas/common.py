"""Common Pydantic v2 schemas shared across API endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ErrorResponse(BaseModel):
    """Standard JSON error payload returned by API exception handlers."""

    detail: str
    code: str


class AnnotationClassSchema(BaseModel):
    """Canonical FloorPlanCAD annotation class schema."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category_group: str
    is_stuff: bool
    display_color: str


class AnnotationClassListResponse(BaseModel):
    """Response payload for GET /api/v1/classes."""

    items: list[AnnotationClassSchema]


class ProcessingJobSchema(BaseModel):
    """Processing job status and log payload."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    job_type: Literal[
        "dataset_ingestion", "drawing_upload", "revision_compare", "hybrid_extraction"
    ]
    target_id: UUID | None = None
    status: Literal["pending", "processing", "completed", "failed"]
    error_message: str | None = None
    logs: list[dict[str, Any]] = Field(default_factory=list)
    checkpoints: dict[str, Any] = Field(default_factory=dict)
    total_steps: int = 1
    completed_steps: int = 0
    retry_count: int = 0
    created_at: datetime
    updated_at: datetime


# Convenient aliases matching contract/task naming
AnnotationClass = AnnotationClassSchema
ProcessingJob = ProcessingJobSchema
