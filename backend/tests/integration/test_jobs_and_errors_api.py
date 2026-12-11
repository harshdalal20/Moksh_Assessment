"""Integration & unit tests for global error handlers (T018), job runner (T019), and jobs API (T020)."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.database import Base, SessionLocal, get_engine
from app.core.errors import AppError
from app.main import create_app
from app.workers.job_runner import (
    append_log,
    create_job,
    mark_completed,
    mark_failed,
    mark_processing,
)


def _setup_test_app(tmp_path: Path) -> tuple[TestClient, Path]:
    db_file = tmp_path / "jobs_test.db"
    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        STORAGE_ROOT=(tmp_path / "storage").as_posix(),
        CORS_ORIGINS="http://localhost:5173",
    )
    engine = get_engine(test_settings.database_url)
    Base.metadata.create_all(bind=engine)

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings

    @app.get("/_test/app-error")
    def _raise_app_error() -> None:
        raise AppError("Custom domain error", code="DOMAIN_ERROR", status_code=400)

    @app.get("/_test/crash")
    def _raise_crash() -> None:
        raise RuntimeError("boom")

    return TestClient(app, raise_server_exceptions=False), db_file


def test_global_exception_handlers_return_detail_and_code(tmp_path: Path) -> None:
    client, _ = _setup_test_app(tmp_path)
    with client:
        res_app = client.get("/_test/app-error")
        assert res_app.status_code == 400
        assert res_app.json() == {"detail": "Custom domain error", "code": "DOMAIN_ERROR"}

        res_422 = client.get("/api/v1/jobs/not-a-uuid")
        assert res_422.status_code == 422
        assert res_422.json()["code"] == "VALIDATION_ERROR"
        assert "detail" in res_422.json()

        res_500 = client.get("/_test/crash")
        assert res_500.status_code == 500
        assert res_500.json() == {
            "detail": "An unexpected internal server error occurred.",
            "code": "INTERNAL_SERVER_ERROR",
        }


def test_job_runner_lifecycle_and_jobs_endpoints(tmp_path: Path) -> None:
    client, db_file = _setup_test_app(tmp_path)
    engine = get_engine(f"sqlite:///{db_file.as_posix()}")

    with SessionLocal(bind=engine) as db:
        job = create_job(db, job_type="drawing_upload", initial_message="Queued")
        assert job.status == "pending"
        assert len(job.logs) == 1

        job = mark_processing(db, job.id, "Validating file")
        assert job.status == "processing"

        job = append_log(db, job.id, "Extracting dimensions")
        assert len(job.logs) == 3

        job = mark_failed(db, job.id, "Corrupt PNG header")
        assert job.status == "failed"
        assert job.error_message == "Corrupt PNG header"
        job_id = job.id

    with client:
        # GET existing failed job
        res_get = client.get(f"/api/v1/jobs/{job_id}")
        assert res_get.status_code == 200
        body = res_get.json()
        assert body["status"] == "failed"
        assert body["error_message"] == "Corrupt PNG header"
        assert len(body["logs"]) == 4

        # POST retry transitions failed -> pending & increments retry_count
        res_retry = client.post(f"/api/v1/jobs/{job_id}/retry")
        assert res_retry.status_code == 202
        retry_body = res_retry.json()
        assert retry_body["status"] == "pending"
        assert retry_body["retry_count"] == 1
        assert retry_body["error_message"] is None

        # POST retry on non-failed job returns 400
        res_retry_again = client.post(f"/api/v1/jobs/{job_id}/retry")
        assert res_retry_again.status_code == 400
        assert res_retry_again.json()["code"] == "JOB_NOT_RETRYABLE"

        # GET missing job returns 404
        res_missing = client.get(f"/api/v1/jobs/{uuid4()}")
        assert res_missing.status_code == 404
        assert res_missing.json()["code"] == "JOB_NOT_FOUND"

    with SessionLocal(bind=engine) as db:
        completed = mark_completed(db, job_id, "Done")
        assert completed.status == "completed"
