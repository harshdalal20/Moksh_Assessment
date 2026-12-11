
"""Drawing listing, detail, upload, image serving, and processing status endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import NotFoundError
from app.models.drawing import Drawing
from app.models.job import ProcessingJob
from app.schemas.common import ProcessingJobSchema
from app.schemas.drawing import (
    DrawingDetail,
    DrawingListResponse,
    DrawingSummary,
    DrawingUploadResponse,
)
from app.services.ingestion.upload_handler import handle_drawing_upload

router = APIRouter(prefix="/drawings", tags=["drawings"])


def _resolve_storage_file(
    file_path: str | None,
    storage_root: Path,
) -> Path:
    """Resolve a stored file safely within the configured storage directory."""

    if not file_path:
        raise NotFoundError(
            "Drawing file path is missing.",
            code="DRAWING_FILE_NOT_FOUND",
        )

    root = storage_root.resolve()
    stored_path = Path(file_path)

    path = (
        stored_path if stored_path.is_absolute()
        else root / stored_path
    ).resolve()

    if not path.is_relative_to(root) or not path.is_file():
        raise NotFoundError(
            "Drawing file was not found in storage.",
            code="DRAWING_FILE_NOT_FOUND",
        )

    return path


@router.get("/{drawing_id}/image")
def get_drawing_image(
    drawing_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Serve the raster image associated with a drawing."""

    drawing = db.get(Drawing, drawing_id)

    if drawing is None:
        raise NotFoundError(
            f"Drawing '{drawing_id}' was not found.",
            code="DRAWING_NOT_FOUND",
        )

    image_path = _resolve_storage_file(
        drawing.file_path,
        settings.storage_root_path,
    )

    return FileResponse(
        path=image_path,
        media_type=drawing.mime_type,
        filename=Path(drawing.filename).name,
    )


@router.get("/{drawing_id}/original")
def get_original_step(
    drawing_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Serve an uploaded STEP original for browser-side CAD tessellation."""

    drawing = db.get(Drawing, drawing_id)

    if (
        drawing is None
        or drawing.source_format != "step"
        or not drawing.original_file_path
    ):
        raise NotFoundError(
            "STEP original was not found.",
            code="ORIGINAL_NOT_FOUND",
        )

    path = _resolve_storage_file(
        drawing.original_file_path,
        settings.storage_root_path,
    )

    return FileResponse(
        path,
        media_type="application/step",
        filename=Path(drawing.filename).name,
    )


@router.post(
    "/upload",
    response_model=DrawingUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_drawing(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DrawingUploadResponse:
    """Upload a PNG or JPG drawing, extract dimensions, and persist in originals/."""

    result = await handle_drawing_upload(
        db=db,
        upload_file=file,
        storage_root=settings.storage_root_path,
    )

    return DrawingUploadResponse(
        drawing=DrawingDetail.model_validate(result.drawing),
        job=ProcessingJobSchema.model_validate(result.job),
        sheets=[
            DrawingDetail.model_validate(sheet)
            for sheet in result.sheets
        ],
    )


@router.get("", response_model=DrawingListResponse)
def list_drawings(
    source_type: Literal[
        "floorplancad", "user_upload", "supplementary"
    ] | None = Query(default=None),
    processing_status: Literal[
        "pending", "processing", "completed", "failed"
    ] | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> DrawingListResponse:
    """List drawings filtered by source type and/or processing status."""

    stmt = select(Drawing)

    if source_type is not None:
        stmt = stmt.where(Drawing.source_type == source_type)

    if processing_status is not None:
        stmt = stmt.where(
            Drawing.processing_status == processing_status
        )

    total = int(
        db.scalar(
            select(func.count()).select_from(stmt.subquery())
        ) or 0
    )

    rows = db.scalars(
        stmt.order_by(Drawing.created_at.desc())
        .offset(skip)
        .limit(limit)
    ).all()

    return DrawingListResponse(
        items=[
            DrawingSummary.model_validate(row)
            for row in rows
        ],
        total=total,
    )


@router.get("/{drawing_id}", response_model=DrawingDetail)
def get_drawing(
    drawing_id: UUID,
    db: Session = Depends(get_db),
) -> DrawingDetail:
    """Retrieve metadata and processing status for a single drawing."""

    drawing = db.get(Drawing, drawing_id)

    if drawing is None:
        raise NotFoundError(
            f"Drawing '{drawing_id}' was not found.",
            code="DRAWING_NOT_FOUND",
        )

    return DrawingDetail.model_validate(drawing)


@router.get("/{drawing_id}/sheets", response_model=list[DrawingDetail])
def get_drawing_sheets(
    drawing_id: UUID,
    db: Session = Depends(get_db),
) -> list[DrawingDetail]:
    """Return all sheets belonging to a drawing package."""

    drawing = db.get(Drawing, drawing_id)

    if drawing is None:
        raise NotFoundError(
            f"Drawing '{drawing_id}' was not found.",
            code="DRAWING_NOT_FOUND",
        )

    root_id = drawing.parent_drawing_id or drawing.id

    rows = db.scalars(
        select(Drawing)
        .where(
            (Drawing.id == root_id)
            | (Drawing.parent_drawing_id == root_id)
        )
        .order_by(Drawing.sheet_number.asc())
    ).all()

    return [
        DrawingDetail.model_validate(row)
        for row in rows
    ]


@router.get(
    "/{drawing_id}/status",
    response_model=ProcessingJobSchema,
)
def get_drawing_status(
    drawing_id: UUID,
    db: Session = Depends(get_db),
) -> ProcessingJobSchema:
    """Retrieve the latest processing job status and logs."""

    drawing = db.get(Drawing, drawing_id)

    if drawing is None:
        raise NotFoundError(
            f"Drawing '{drawing_id}' was not found.",
            code="DRAWING_NOT_FOUND",
        )

    job = db.scalar(
        select(ProcessingJob)
        .where(ProcessingJob.target_id == drawing_id)
        .order_by(ProcessingJob.created_at.desc())
        .limit(1)
    )

    if job is None:
        raise NotFoundError(
            f"No processing job found for drawing '{drawing_id}'.",
            code="JOB_NOT_FOUND",
        )

    return ProcessingJobSchema.model_validate(job)


@router.delete(
    "/{drawing_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_drawing(
    drawing_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    """Delete a drawing, associated records, and managed storage file."""

    drawing = db.get(Drawing, drawing_id)

    if drawing is None:
        raise NotFoundError(
            f"Drawing '{drawing_id}' was not found.",
            code="DRAWING_NOT_FOUND",
        )

    file_path = Path(drawing.file_path) if drawing.file_path else None

    db.execute(
        delete(ProcessingJob).where(
            ProcessingJob.target_id == drawing_id
        )
    )

    db.delete(drawing)
    db.commit()

    if file_path is not None:
        try:
            _resolve_path = (
                file_path if file_path.is_absolute()
                else settings.storage_root_path / file_path
            ).resolve()

            storage_root = settings.storage_root_path.resolve()

            if (
                _resolve_path.is_relative_to(storage_root)
                and _resolve_path.is_file()
            ):
                _resolve_path.unlink(missing_ok=True)

        except OSError:
            pass

    return Response(status_code=status.HTTP_204_NO_CONTENT)
