"""Lightweight FastAPI BackgroundTasks job runner backed by processing_jobs."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationAppError
from app.models.job import ProcessingJob


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _make_log_entry(message: str, level: str = "INFO") -> dict[str, Any]:
    return {
        "timestamp": _utcnow().isoformat(),
        "level": level,
        "message": message,
    }


def get_job(db: Session, job_id: UUID) -> ProcessingJob:
    """Fetch a ProcessingJob by ID or raise NotFoundError."""
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise NotFoundError(
            f"Processing job '{job_id}' not found.",
            code="JOB_NOT_FOUND",
        )
    return job


def create_job(
    db: Session,
    job_type: str,
    target_id: UUID | None = None,
    initial_message: str | None = None,
    total_steps: int = 1,
    initial_checkpoints: dict[str, Any] | None = None,
) -> ProcessingJob:
    """Create a new pending processing job with optional checkpoints and step count."""
    logs = [_make_log_entry(initial_message or f"Created {job_type} job.")]
    job = ProcessingJob(
        job_type=job_type,
        target_id=target_id,
        status="pending",
        logs=logs,
        checkpoints=initial_checkpoints or {"completed_steps": [], "data": {}},
        total_steps=max(1, total_steps),
        completed_steps=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def record_checkpoint(
    db: Session,
    job_id: UUID,
    step_key: str,
    step_data: dict[str, Any] | None = None,
    message: str | None = None,
) -> ProcessingJob:
    """Persist a completed step checkpoint so retries resume without repeating work."""
    job = get_job(db, job_id)
    cp = dict(job.checkpoints or {})
    completed = list(cp.get("completed_steps", []))
    data = dict(cp.get("data", {}))
    if step_key not in completed:
        completed.append(step_key)
    if step_data is not None:
        data[step_key] = step_data
    cp["completed_steps"] = completed
    cp["data"] = data
    job.checkpoints = cp
    job.completed_steps = len(completed)
    if message:
        job.logs = [*job.logs, _make_log_entry(message)]
    job.updated_at = _utcnow()
    db.commit()
    db.refresh(job)
    return job


def append_log(
    db: Session,
    job_id: UUID,
    message: str,
    level: str = "INFO",
) -> ProcessingJob:
    """Append a timestamped log entry to an existing processing job."""
    job = get_job(db, job_id)
    job.logs = [*job.logs, _make_log_entry(message, level=level)]
    job.updated_at = _utcnow()
    db.commit()
    db.refresh(job)
    return job


def mark_processing(
    db: Session,
    job_id: UUID,
    message: str = "Processing started.",
) -> ProcessingJob:
    """Transition a job to 'processing' and record a log entry."""
    job = get_job(db, job_id)
    job.status = "processing"
    job.error_message = None
    job.logs = [*job.logs, _make_log_entry(message)]
    job.updated_at = _utcnow()
    db.commit()
    db.refresh(job)
    return job


def mark_completed(
    db: Session,
    job_id: UUID,
    message: str = "Processing completed.",
) -> ProcessingJob:
    """Transition a job to 'completed' and record a log entry."""
    job = get_job(db, job_id)
    job.status = "completed"
    job.error_message = None
    job.logs = [*job.logs, _make_log_entry(message)]
    job.updated_at = _utcnow()
    db.commit()
    db.refresh(job)
    return job


def mark_failed(
    db: Session,
    job_id: UUID,
    error_message: str,
    message: str | None = None,
) -> ProcessingJob:
    """Transition a job to 'failed', store error_message, and append an ERROR log."""
    job = get_job(db, job_id)
    job.status = "failed"
    job.error_message = error_message
    job.logs = [
        *job.logs,
        _make_log_entry(message or error_message, level="ERROR"),
    ]
    job.updated_at = _utcnow()
    db.commit()
    db.refresh(job)
    return job


def retry_job(
    db: Session,
    job_id: UUID,
    background_tasks: BackgroundTasks | None = None,
    task_fn: Callable[..., Any] | None = None,
    *args: Any,
    **kwargs: Any,
) -> ProcessingJob:
    """Reset a failed job to 'pending', increment retry_count, and optionally enqueue a task."""
    job = get_job(db, job_id)
    if job.status != "failed":
        raise ValidationAppError(
            f"Only failed jobs can be retried (current status: '{job.status}').",
            code="JOB_NOT_RETRYABLE",
        )

    job.retry_count += 1
    job.status = "pending"
    job.error_message = None
    job.logs = [
        *job.logs,
        _make_log_entry(f"Retry #{job.retry_count} scheduled."),
    ]
    job.updated_at = _utcnow()
    db.commit()
    db.refresh(job)

    if background_tasks is not None and task_fn is not None:
        background_tasks.add_task(task_fn, *args, **kwargs)

    return job
