"""Pydantic v2 schemas for manual annotation corrections and audit history."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.objects import DrawingObjectSchema


class CorrectionCreateRequest(BaseModel):
    """Request payload for POST /api/v1/objects/{object_id}/corrections."""

    corrected_label: str = Field(min_length=1, max_length=64)
    user_identity: str | None = Field(default=None, max_length=128)
    notes: str | None = None


class CorrectionRecordSchema(BaseModel):
    """Audit trail record for a manual annotation or engineering field correction."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    object_id: UUID | None = None
    entity_type: str = "drawing_object"
    entity_id: UUID | None = None
    drawing_id: UUID
    original_value: dict[str, Any]
    corrected_value: dict[str, Any]
    user_identity: str
    notes: str | None = None
    created_at: datetime


class CorrectionCreateResponse(BaseModel):
    """Response payload for POST /api/v1/objects/{object_id}/corrections."""

    object: DrawingObjectSchema
    correction: CorrectionRecordSchema


class DrawingCorrectionListResponse(BaseModel):
    """Response payload for GET /api/v1/drawings/{drawing_id}/corrections."""

    items: list[CorrectionRecordSchema]


class GlobalCorrectionListResponse(BaseModel):
    """Response payload for GET /api/v1/corrections."""

    items: list[CorrectionRecordSchema]
    total: int
