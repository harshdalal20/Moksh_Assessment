"""Integration tests for FloorPlanCAD dataset & object endpoints (T024)."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError, TimeoutError as DatabaseTimeoutError

from app.core.config import Settings, get_settings
from app.core.database import Base, SessionLocal, get_db, get_engine
from app.core.seed import seed_annotation_classes
from app.main import create_app
from app.models.drawing import AnnotationClass, Drawing, DrawingObject, DrawingSample


@pytest.mark.parametrize("method,path,payload", [
    ("GET", "/api/v1/dataset/samples", None),
    ("POST", "/api/v1/dataset/ingest", {"source": "local_subset", "limit": 1}),
])
@pytest.mark.parametrize("error", [
    OperationalError("SELECT 1", {}, RuntimeError("private connection details")),
    DatabaseTimeoutError("private connection details"),
])
def test_database_outage_returns_actionable_503(
    tmp_path: Path, method: str, path: str, payload: dict | None, error: Exception
) -> None:
    app = create_app(Settings(STORAGE_ROOT=str(tmp_path / "storage")))

    def unavailable_database():
        raise error

    app.dependency_overrides[get_db] = unavailable_database
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.request(method, path, json=payload)

    assert response.status_code == 503
    assert response.json()["code"] == "DATABASE_UNAVAILABLE"
    assert "DATABASE_URL" in response.json()["detail"]
    assert "private connection details" not in response.text


def _setup_test_app(tmp_path: Path) -> tuple[TestClient, Path]:
    db_file = tmp_path / "dataset_test.db"
    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        STORAGE_ROOT=(tmp_path / "storage").as_posix(),
        CORS_ORIGINS="http://localhost:5173",
    )
    engine = get_engine(test_settings.database_url)
    Base.metadata.create_all(bind=engine)

    with SessionLocal(bind=engine) as db:
        seed_annotation_classes(db)

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app, raise_server_exceptions=False), db_file


def _seed_sample_drawing(db_file: Path) -> tuple[str, str]:
    engine = get_engine(f"sqlite:///{db_file.as_posix()}")
    with SessionLocal(bind=engine) as db:
        door_cls = db.query(AnnotationClass).filter_by(name="single_door").one()
        wall_cls = db.query(AnnotationClass).filter_by(name="wall").one()

        drawing = Drawing(
            filename="sample_001.png",
            source_type="floorplancad",
            file_path="originals/sample_001.png",
            mime_type="image/png",
            width=1000,
            height=800,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        db.add(drawing)
        db.flush()

        sample = DrawingSample(
            drawing_id=drawing.id,
            sample_id="floorplancad_001",
            dataset_name="Voxel51/FloorPlanCAD",
            split="test",
            source_metadata={"tags": ["test"]},
        )
        db.add(sample)

        db.add_all(
            [
                DrawingObject(
                    drawing_id=drawing.id,
                    class_id=door_cls.id,
                    original_label="single_door",
                    current_label="single_door",
                    annotation_source="ground_truth",
                    source_sample_id="floorplancad_001",
                    bbox_x=0.1,
                    bbox_y=0.2,
                    bbox_w=0.1,
                    bbox_h=0.1,
                ),
                DrawingObject(
                    drawing_id=drawing.id,
                    class_id=door_cls.id,
                    original_label="single_door",
                    current_label="single_door",
                    annotation_source="ground_truth",
                    source_sample_id="floorplancad_001",
                    bbox_x=0.5,
                    bbox_y=0.5,
                    bbox_w=0.1,
                    bbox_h=0.1,
                ),
                DrawingObject(
                    drawing_id=drawing.id,
                    class_id=wall_cls.id,
                    original_label="wall",
                    current_label="wall",
                    annotation_source="ground_truth",
                    source_sample_id="floorplancad_001",
                    bbox_x=0.0,
                    bbox_y=0.0,
                    bbox_w=1.0,
                    bbox_h=0.05,
                ),
            ]
        )
        db.commit()
        return str(drawing.id), sample.sample_id


def test_post_dataset_ingest_accepts_valid_request_and_rejects_invalid(tmp_path: Path) -> None:
    client, _ = _setup_test_app(tmp_path)
    with client:
        res_ok = client.post(
            "/api/v1/dataset/ingest",
            json={"source": "local_subset", "limit": 10},
        )
        assert res_ok.status_code == 202
        body = res_ok.json()
        assert "job_id" in body
        assert body["status"] in {"pending", "completed"}
        assert isinstance(body["ingested_count"], int)
        assert isinstance(body["skipped_count"], int)

        res_bad_source = client.post(
            "/api/v1/dataset/ingest",
            json={"source": "invalid_source", "limit": 10},
        )
        assert res_bad_source.status_code in {400, 422}

        res_bad_limit = client.post(
            "/api/v1/dataset/ingest",
            json={"source": "local_subset", "limit": 0},
        )
        assert res_bad_limit.status_code in {400, 422}


def test_get_dataset_samples_lists_and_filters_samples(tmp_path: Path) -> None:
    client, db_file = _setup_test_app(tmp_path)
    drawing_id, sample_id = _seed_sample_drawing(db_file)

    with client:
        res = client.get("/api/v1/dataset/samples")
        assert res.status_code == 200
        body = res.json()
        assert body["total"] >= 1
        matching = [item for item in body["items"] if item["sample_id"] == sample_id]
        assert len(matching) == 1
        assert matching[0]["drawing_id"] == drawing_id
        assert matching[0]["width"] == 1000
        assert matching[0]["height"] == 800

        res_filtered = client.get("/api/v1/dataset/samples", params={"class_name": "wall"})
        assert res_filtered.status_code == 200
        assert res_filtered.json()["total"] >= 1

        res_none = client.get("/api/v1/dataset/samples", params={"class_name": "escalator"})
        assert res_none.status_code == 200
        assert res_none.json()["total"] == 0


def test_get_drawing_objects_and_counts(tmp_path: Path) -> None:
    client, db_file = _setup_test_app(tmp_path)
    drawing_id, _ = _seed_sample_drawing(db_file)

    with client:
        res_objs = client.get(f"/api/v1/drawings/{drawing_id}/objects")
        assert res_objs.status_code == 200
        objs_body = res_objs.json()
        assert objs_body["drawing_id"] == drawing_id
        assert objs_body["has_ground_truth"] is True
        assert len(objs_body["items"]) == 3
        assert all(item["annotation_source"] == "ground_truth" for item in objs_body["items"])

        res_filtered = client.get(
            f"/api/v1/drawings/{drawing_id}/objects",
            params={"class_name": "single_door"},
        )
        assert res_filtered.status_code == 200
        assert len(res_filtered.json()["items"]) == 2

        res_counts = client.get(f"/api/v1/drawings/{drawing_id}/objects/counts")
        assert res_counts.status_code == 200
        counts_body = res_counts.json()
        assert counts_body["drawing_id"] == drawing_id
        assert counts_body["total"] == 3
        by_class = {row["class_name"]: row for row in counts_body["by_class"]}
        assert by_class["single_door"]["count"] == 2
        assert by_class["single_door"]["is_stuff"] is False
        assert by_class["wall"]["count"] == 1
        assert by_class["wall"]["is_stuff"] is True

        missing_id = str(uuid4())
        assert client.get(f"/api/v1/drawings/{missing_id}/objects").status_code == 404
        assert client.get(f"/api/v1/drawings/{missing_id}/objects/counts").status_code == 404
