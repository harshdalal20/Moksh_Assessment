"""Integration tests for PNG/JPG drawing upload and processing status endpoints (T041)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings, get_settings
from app.core.database import Base, SessionLocal, get_engine
from app.core.seed import seed_annotation_classes
from app.main import create_app


def _setup_test_app(tmp_path: Path) -> tuple[TestClient, Path]:
    db_file = tmp_path / "uploads_test.db"
    storage_root = tmp_path / "storage"
    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        STORAGE_ROOT=storage_root.as_posix(),
        CORS_ORIGINS="http://localhost:5173",
    )
    engine = get_engine(test_settings.database_url)
    Base.metadata.create_all(bind=engine)

    with SessionLocal(bind=engine) as db:
        seed_annotation_classes(db)

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app, raise_server_exceptions=False), storage_root


def _make_image_bytes(fmt: str, size: tuple[int, int] = (120, 80)) -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", size, color=(240, 240, 240))
    img.save(buf, format=fmt)
    return buf.getvalue()


def test_upload_valid_png_and_jpg_persists_originals_and_status(tmp_path: Path) -> None:
    client, storage_root = _setup_test_app(tmp_path)
    png_bytes = _make_image_bytes("PNG", (120, 80))
    jpg_bytes = _make_image_bytes("JPEG", (200, 150))

    with client:
        res_png = client.post(
            "/api/v1/drawings/upload",
            files={"file": ("floor_plan_a.png", png_bytes, "image/png")},
        )
        assert res_png.status_code == 201
        payload = res_png.json()
        drawing = payload["drawing"]
        job = payload["job"]

        assert drawing["filename"] == "floor_plan_a.png"
        assert drawing["source_type"] == "user_upload"
        assert drawing["mime_type"] == "image/png"
        assert drawing["width"] == 120
        assert drawing["height"] == 80
        assert drawing["channels"] == 3
        assert drawing["has_ground_truth"] is False
        assert drawing["processing_status"] == "completed"
        assert drawing["file_path"].startswith("originals/")
        assert (storage_root / drawing["file_path"]).is_file()

        assert job["job_type"] == "drawing_upload"
        assert job["status"] == "completed"
        assert job["target_id"] == drawing["id"]

        res_jpg = client.post(
            "/api/v1/drawings/upload",
            files={"file": ("floor_plan_b.jpg", jpg_bytes, "image/jpeg")},
        )
        assert res_jpg.status_code == 201
        jpg_drawing = res_jpg.json()["drawing"]
        assert jpg_drawing["mime_type"] == "image/jpeg"
        assert jpg_drawing["has_ground_truth"] is False
        assert jpg_drawing["width"] == 200
        assert jpg_drawing["height"] == 150

        # Verify GET /drawings, GET /drawings/{id}, GET /drawings/{id}/status, GET /drawings/{id}/image
        res_list = client.get("/api/v1/drawings?source_type=user_upload")
        assert res_list.status_code == 200
        assert res_list.json()["total"] == 2

        res_detail = client.get(f"/api/v1/drawings/{drawing['id']}")
        assert res_detail.status_code == 200
        assert res_detail.json()["has_ground_truth"] is False

        res_status = client.get(f"/api/v1/drawings/{drawing['id']}/status")
        assert res_status.status_code == 200
        assert res_status.json()["status"] == "completed"
        assert len(res_status.json()["logs"]) >= 1

        res_img = client.get(f"/api/v1/drawings/{drawing['id']}/image")
        assert res_img.status_code == 200
        assert res_img.headers["content-type"] == "image/png"


def test_upload_rejects_unsupported_mime_empty_and_corrupt_files(tmp_path: Path) -> None:
    client, _ = _setup_test_app(tmp_path)

    with client:
        res_txt = client.post(
            "/api/v1/drawings/upload",
            files={"file": ("notes.txt", b"hello world", "text/plain")},
        )
        assert res_txt.status_code == 415
        assert "detail" in res_txt.json()
        assert "code" in res_txt.json()

        res_empty = client.post(
            "/api/v1/drawings/upload",
            files={"file": ("empty.png", b"", "image/png")},
        )
        assert res_empty.status_code == 400
        assert "detail" in res_empty.json()

        res_corrupt = client.post(
            "/api/v1/drawings/upload",
            files={"file": ("corrupt.png", b"not-a-valid-png-header", "image/png")},
        )
        assert res_corrupt.status_code == 400
        assert "detail" in res_corrupt.json()


def test_get_drawing_and_status_404_for_missing_id(tmp_path: Path) -> None:
    client, _ = _setup_test_app(tmp_path)
    missing_id = str(uuid4())

    with client:
        assert client.get(f"/api/v1/drawings/{missing_id}").status_code == 404
        assert client.get(f"/api/v1/drawings/{missing_id}/status").status_code == 404
