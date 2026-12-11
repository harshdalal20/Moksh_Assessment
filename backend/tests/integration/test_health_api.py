"""Integration smoke tests for the health endpoint and CORS configuration."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app


def test_health_endpoint_returns_ok_when_db_reachable(tmp_path: Path) -> None:
    db_file = tmp_path / "health_test.db"
    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        STORAGE_ROOT=(tmp_path / "storage").as_posix(),
        CORS_ORIGINS="http://localhost:5173",
    )
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/health",
            headers={"Origin": "http://localhost:5173"},
        )

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_health_endpoint_returns_503_when_db_unavailable(tmp_path: Path) -> None:
    bad_settings = Settings(
        DATABASE_URL="",
        STORAGE_ROOT=(tmp_path / "storage").as_posix(),
    )
    app = create_app(bad_settings)
    app.dependency_overrides[get_settings] = lambda: bad_settings

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 503
    assert "Database connectivity check failed" in response.json()["detail"]
