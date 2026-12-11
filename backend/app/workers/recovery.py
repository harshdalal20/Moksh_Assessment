"""Database-backed recovery for checkpointed extraction jobs.

The existing response background task remains the fast path. A polling worker
also discovers committed jobs after a process crash or a database outage.
"""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import logging
from threading import Event, Thread
from uuid import UUID

from sqlalchemy import or_, select, update

from app.core.config import Settings
from app.core.database import SessionLocal, get_engine
from app.models.job import ProcessingJob

logger = logging.getLogger(__name__)
LEASE_SECONDS = 30
HEARTBEAT_SECONDS = 5
POLL_SECONDS = 2


def claim_job(database_url: str, job_id: UUID) -> bool:
    """Atomically claim a pending job or an abandoned, expired processing lease."""
    now = datetime.now(timezone.utc)
    with SessionLocal(bind=get_engine(database_url)) as db:
        claimed = db.execute(
            update(ProcessingJob)
            .where(
                ProcessingJob.id == job_id,
                ProcessingJob.job_type == "hybrid_extraction",
                or_(
                    ProcessingJob.status == "pending",
                    (ProcessingJob.status == "processing")
                    & (ProcessingJob.updated_at < now - timedelta(seconds=LEASE_SECONDS)),
                ),
            )
            .values(status="processing", updated_at=now)
        ).rowcount
        db.commit()
        return claimed == 1


@contextmanager
def heartbeat(database_url: str, job_id: UUID):
    """Keep long API calls alive without modifying checkpoint data."""
    stopped = Event()

    def renew():
        while not stopped.wait(HEARTBEAT_SECONDS):
            try:
                with SessionLocal(bind=get_engine(database_url)) as db:
                    db.execute(
                        update(ProcessingJob)
                        .where(ProcessingJob.id == job_id, ProcessingJob.status == "processing")
                        .values(updated_at=datetime.now(timezone.utc))
                    )
                    db.commit()
            except Exception:
                logger.warning("Could not renew extraction job lease", exc_info=True)

    thread = Thread(target=renew, name=f"job-heartbeat-{job_id}", daemon=True)
    thread.start()
    try:
        yield
    finally:
        stopped.set()
        thread.join(timeout=1)


class RecoveryWorker:
    """Resume committed extraction jobs from their saved steps after restart."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.stopped = Event()
        self.thread = Thread(target=self._run, name="extraction-recovery", daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.stopped.set()
        self.thread.join(timeout=1)

    def run_once(self):
        from app.services.extraction.hybrid_extractor import run_hybrid_extraction_job

        cutoff = datetime.now(timezone.utc) - timedelta(seconds=LEASE_SECONDS)
        with SessionLocal(bind=get_engine(self.settings.database_url)) as db:
            rows = db.scalars(
                select(ProcessingJob).where(
                    ProcessingJob.job_type == "hybrid_extraction",
                    or_(
                        ProcessingJob.status == "pending",
                        (ProcessingJob.status == "processing") & (ProcessingJob.updated_at < cutoff),
                    ),
                ).order_by(ProcessingJob.created_at)
            ).all()
            jobs = [(row.id, row.target_id, (row.checkpoints or {}).get("request", {})) for row in rows]

        for job_id, target_id, request in jobs:
            if self.stopped.is_set():
                return
            if target_id is not None:
                run_hybrid_extraction_job(
                    job_id, target_id, self.settings.database_url,
                    str(self.settings.storage_root_path), self.settings.gemini_api_key,
                    self.settings.gemini_model, mode=request.get("mode", "auto"),
                    settings=self.settings,
                )

    def _run(self):
        unavailable = False
        while not self.stopped.is_set():
            try:
                self.run_once()
                unavailable = False
            except Exception:
                if not unavailable:
                    logger.warning("Job recovery temporarily unavailable; will retry", exc_info=True)
                unavailable = True
            self.stopped.wait(POLL_SECONDS)
