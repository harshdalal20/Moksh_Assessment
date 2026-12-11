"""Annotation correction and audit history endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.schemas.corrections import (
    CorrectionCreateRequest,
    CorrectionCreateResponse,
    CorrectionRecordSchema,
    DrawingCorrectionListResponse,
    GlobalCorrectionListResponse,
)
from app.schemas.objects import DrawingObjectSchema
from app.services.corrections.service import CorrectionService

router = APIRouter(tags=["corrections"])
_correction_service = CorrectionService()


@router.post(
    "/objects/{object_id}/corrections",
    response_model=CorrectionCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_object_correction(
    object_id: UUID,
    payload: CorrectionCreateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CorrectionCreateResponse:
    """Apply a class label correction while preserving original_label and audit history."""
    result = _correction_service.apply_correction(
        db=db,
        object_id=object_id,
        corrected_label=payload.corrected_label,
        user_identity=payload.user_identity,
        notes=payload.notes,
        default_user_identity=settings.default_user_identity,
    )
    return CorrectionCreateResponse(
        object=DrawingObjectSchema.from_orm_object(
            result.drawing_object, result.image_width, result.image_height
        ),
        correction=CorrectionRecordSchema.model_validate(result.correction),
    )


@router.get(
    "/drawings/{drawing_id}/corrections",
    response_model=DrawingCorrectionListResponse,
)
def list_drawing_corrections(
    drawing_id: UUID,
    db: Session = Depends(get_db),
) -> DrawingCorrectionListResponse:
    """List chronological annotation corrections for a specific drawing."""
    rows = _correction_service.list_drawing_corrections(db=db, drawing_id=drawing_id)
    return DrawingCorrectionListResponse(
        items=[CorrectionRecordSchema.model_validate(row) for row in rows]
    )


@router.get("/corrections", response_model=GlobalCorrectionListResponse)
def list_global_corrections(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> GlobalCorrectionListResponse:
    """List global annotation correction audit history."""
    rows, total = _correction_service.list_all_corrections(
        db=db, skip=skip, limit=limit
    )
    return GlobalCorrectionListResponse(
        items=[CorrectionRecordSchema.model_validate(row) for row in rows],
        total=total,
    )
