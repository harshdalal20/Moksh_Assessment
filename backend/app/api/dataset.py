"""Dataset ingestion and FloorPlanCAD sample browsing endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import AppError, NotFoundError, ValidationAppError
from app.models.drawing import Drawing, DrawingObject, DrawingSample
from app.schemas.dataset import (
    DatasetIngestRequest,
    DatasetIngestResponse,
    SampleAnnotationsResponse,
    SampleDetail,
    SampleListResponse,
    SampleSummary,
)
from app.schemas.objects import DrawingObjectSchema
from app.services.ingestion.floorplancad_loader import ingest_floorplancad_subset
from app.workers.job_runner import (
    create_job,
    mark_completed,
    mark_failed,
    mark_processing,
)

router = APIRouter(prefix="/dataset", tags=["dataset"])


def _object_counts_by_drawing(
    db: Session, drawing_ids: list[UUID]
) -> dict[UUID, int]:
    """Return {drawing_id: object_count} for the given drawing IDs."""
    if not drawing_ids:
        return {}
    rows = db.execute(
        select(DrawingObject.drawing_id, func.count(DrawingObject.id))
        .where(DrawingObject.drawing_id.in_(drawing_ids))
        .group_by(DrawingObject.drawing_id)
    ).all()
    return {drawing_id: int(count) for drawing_id, count in rows}


@router.post(
    "/ingest",
    response_model=DatasetIngestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def ingest_dataset(
    payload: DatasetIngestRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DatasetIngestResponse:
    """Ingest a FloorPlanCAD subset from local_subset or Hugging Face."""
    job = create_job(
        db,
        job_type="dataset_ingestion",
        initial_message=f"Starting FloorPlanCAD ingestion (source={payload.source}, limit={payload.limit})",
    )
    mark_processing(db, job.id, "Loading FloorPlanCAD samples")

    try:
        result = ingest_floorplancad_subset(
            db,
            source=payload.source,
            limit=payload.limit,
            storage_root=settings.storage_root_path,
        )
    except ValueError as exc:
        mark_failed(db, job.id, str(exc))
        raise ValidationAppError(str(exc), code="INVALID_INGEST_REQUEST") from exc
    except Exception as exc:
        mark_failed(db, job.id, str(exc))
        raise AppError(
            f"Dataset ingestion failed: {exc}",
            code="INGESTION_FAILED",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        ) from exc

    mark_completed(
        db,
        job.id,
        f"Ingested {result.ingested_count} samples, skipped {result.skipped_count}",
    )
    return DatasetIngestResponse(
        job_id=job.id,
        status="completed",
        ingested_count=result.ingested_count,
        skipped_count=result.skipped_count,
        warnings=result.warnings,
    )


@router.get("/samples", response_model=SampleListResponse)
def list_dataset_samples(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    class_name: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> SampleListResponse:
    """List ingested FloorPlanCAD samples with dimensions and object counts."""
    base_stmt = select(DrawingSample).join(Drawing, DrawingSample.drawing_id == Drawing.id)

    if class_name:
        matching_drawings = (
            select(DrawingObject.drawing_id)
            .where(DrawingObject.current_label == class_name)
            .distinct()
        )
        base_stmt = base_stmt.where(DrawingSample.drawing_id.in_(matching_drawings))

    total = int(
        db.scalar(select(func.count()).select_from(base_stmt.subquery())) or 0
    )

    samples = db.scalars(
        base_stmt.options(joinedload(DrawingSample.drawing))
        .order_by(DrawingSample.ingested_at.desc(), DrawingSample.sample_id.asc())
        .offset(skip)
        .limit(limit)
    ).all()

    counts = _object_counts_by_drawing(db, [s.drawing_id for s in samples])
    items = [
        SampleSummary(
            id=s.id,
            drawing_id=s.drawing_id,
            sample_id=s.sample_id,
            dataset_name=s.dataset_name,
            split=s.split,
            filename=s.drawing.filename,
            width=s.drawing.width,
            height=s.drawing.height,
            channels=s.drawing.channels,
            object_count=counts.get(s.drawing_id, 0),
            has_ground_truth=s.drawing.has_ground_truth,
            ingested_at=s.ingested_at,
        )
        for s in samples
    ]
    return SampleListResponse(items=items, total=total)


@router.get("/samples/{sample_id}", response_model=SampleDetail)
def get_dataset_sample(
    sample_id: str,
    db: Session = Depends(get_db),
) -> SampleDetail:
    """Retrieve a single FloorPlanCAD sample with metadata."""
    sample = db.scalar(
        select(DrawingSample)
        .options(joinedload(DrawingSample.drawing))
        .where(DrawingSample.sample_id == sample_id)
    )
    if sample is None:
        raise NotFoundError(
            f"Dataset sample '{sample_id}' was not found.",
            code="SAMPLE_NOT_FOUND",
        )

    obj_count = int(
        db.scalar(
            select(func.count(DrawingObject.id)).where(
                DrawingObject.drawing_id == sample.drawing_id
            )
        )
        or 0
    )
    return SampleDetail(
        id=sample.id,
        drawing_id=sample.drawing_id,
        sample_id=sample.sample_id,
        dataset_name=sample.dataset_name,
        split=sample.split,
        filename=sample.drawing.filename,
        width=sample.drawing.width,
        height=sample.drawing.height,
        channels=sample.drawing.channels,
        object_count=obj_count,
        has_ground_truth=sample.drawing.has_ground_truth,
        ingested_at=sample.ingested_at,
        file_path=sample.drawing.file_path,
        mime_type=sample.drawing.mime_type,
        source_metadata=sample.source_metadata,
    )


@router.get("/samples/{sample_id}/annotations", response_model=SampleAnnotationsResponse)
def get_sample_annotations(
    sample_id: str,
    class_name: list[str] | None = Query(default=None),
    db: Session = Depends(get_db),
) -> SampleAnnotationsResponse:
    """Retrieve ground-truth annotations for a single FloorPlanCAD sample."""
    sample = db.scalar(
        select(DrawingSample)
        .options(joinedload(DrawingSample.drawing))
        .where(DrawingSample.sample_id == sample_id)
    )
    if sample is None:
        raise NotFoundError(
            f"Dataset sample '{sample_id}' was not found.",
            code="SAMPLE_NOT_FOUND",
        )

    stmt = (
        select(DrawingObject)
        .options(joinedload(DrawingObject.annotation_class))
        .where(DrawingObject.drawing_id == sample.drawing_id)
    )
    if class_name:
        stmt = stmt.where(DrawingObject.current_label.in_(class_name))

    objects = db.scalars(stmt.order_by(DrawingObject.created_at.asc())).all()
    items = [
        DrawingObjectSchema.from_orm_object(
            obj, sample.drawing.width, sample.drawing.height
        )
        for obj in objects
    ]
    return SampleAnnotationsResponse(
        sample_id=sample.sample_id,
        drawing_id=sample.drawing_id,
        annotation_source="ground_truth",
        items=items,
    )
