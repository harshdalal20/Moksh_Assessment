"""Processing job status and retry endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.schemas.common import ProcessingJobSchema
from app.services.extraction.hybrid_extractor import run_hybrid_extraction_job
from app.workers.job_runner import get_job, retry_job

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=ProcessingJobSchema)
def get_processing_job(
    job_id: UUID,
    db: Session = Depends(get_db),
) -> ProcessingJobSchema:
    """Retrieve the current status and logs for a processing job."""
    job = get_job(db, job_id)
    return ProcessingJobSchema.model_validate(job)


@router.post(
    "/{job_id}/retry",
    response_model=ProcessingJobSchema,
    status_code=status.HTTP_202_ACCEPTED,
)
def retry_processing_job(
    job_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProcessingJobSchema:
    """Retry a failed processing job, resuming checkpointed hybrid extraction when applicable."""
    existing = get_job(db, job_id)
    if existing.job_type == "hybrid_extraction" and existing.target_id is not None:
        job = retry_job(
            db,
            job_id,
            background_tasks,
            run_hybrid_extraction_job,
            existing.id,
            existing.target_id,
            settings.database_url,
            str(settings.storage_root_path),
            settings.gemini_api_key,
            settings.gemini_model,
            mode=(existing.checkpoints or {}).get("request", {}).get("mode", "auto"),
            settings=settings,
        )
    else:
        job = retry_job(db, job_id, background_tasks=background_tasks)
    return ProcessingJobSchema.model_validate(job)
