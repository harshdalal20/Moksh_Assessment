"""Integration tests for annotation corrections and audit history endpoints (T058)."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.database import Base, SessionLocal, get_engine
from app.core.seed import seed_annotation_classes
from app.main import create_app
from app.models.drawing import AnnotationClass, Drawing, DrawingObject


def _setup_test_app(tmp_path: Path) -> tuple[TestClient, Path]:
    db_file = tmp_path / "corrections_test.db"
    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        STORAGE_ROOT=(tmp_path / "storage").as_posix(),
        CORS_ORIGINS="http://localhost:5173",
        DEFAULT_USER_IDENTITY="local-engineer",
    )
    engine = get_engine(test_settings.database_url)
    Base.metadata.create_all(bind=engine)

    with SessionLocal(bind=engine) as db:
        seed_annotation_classes(db)

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app, raise_server_exceptions=False), db_file


def _seed_drawing_and_object(db_file: Path) -> tuple[str, str]:
    engine = get_engine(f"sqlite:///{db_file.as_posix()}")
    with SessionLocal(bind=engine) as db:
        chair_cls = db.query(AnnotationClass).filter_by(name="chair").one()
        drawing = Drawing(
            filename="sample_corr_001.png",
            source_type="floorplancad",
            file_path="originals/sample_corr_001.png",
            mime_type="image/png",
            width=1000,
            height=800,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        db.add(drawing)
        db.flush()

        obj = DrawingObject(
            drawing_id=drawing.id,
            class_id=chair_cls.id,
            original_label="chair",
            current_label="chair",
            annotation_source="ground_truth",
            source_sample_id="floorplancad_sub_001",
            bbox_x=0.2,
            bbox_y=0.3,
            bbox_w=0.05,
            bbox_h=0.05,
        )
        db.add(obj)
        db.commit()
        return str(drawing.id), str(obj.id)


def test_post_correction_preserves_original_label_and_records_audit_history(
    tmp_path: Path,
) -> None:
    client, db_file = _setup_test_app(tmp_path)
    drawing_id, object_id = _seed_drawing_and_object(db_file)

    with client:
        # First correction: chair -> sofa
        res1 = client.post(
            f"/api/v1/objects/{object_id}/corrections",
            json={
                "corrected_label": "sofa",
                "notes": "Relabeled armchair as sofa",
            },
        )
        assert res1.status_code == 201
        body1 = res1.json()
        assert body1["object"]["original_label"] == "chair"
        assert body1["object"]["current_label"] == "sofa"
        assert body1["object"]["is_corrected"] is True

        corr1 = body1["correction"]
        assert corr1["original_value"] == {"label": "chair"}
        assert corr1["corrected_value"] == {"label": "sofa"}
        assert corr1["user_identity"] == "local-engineer"
        assert corr1["notes"] == "Relabeled armchair as sofa"

        # Class counts reflect updated current_label
        counts_res = client.get(f"/api/v1/drawings/{drawing_id}/objects/counts")
        assert counts_res.status_code == 200
        by_class = {
            item["class_name"]: item["count"]
            for item in counts_res.json()["by_class"]
        }
        assert by_class.get("sofa") == 1
        assert by_class.get("chair", 0) == 0

        # Second correction: sofa -> bed (original_label must remain 'chair')
        res2 = client.post(
            f"/api/v1/objects/{object_id}/corrections",
            json={"corrected_label": "bed", "user_identity": "reviewer-1"},
        )
        assert res2.status_code == 201
        body2 = res2.json()
        assert body2["object"]["original_label"] == "chair"
        assert body2["object"]["current_label"] == "bed"
        assert body2["correction"]["original_value"] == {"label": "sofa"}
        assert body2["correction"]["corrected_value"] == {"label": "bed"}
        assert body2["correction"]["user_identity"] == "reviewer-1"

        # Drawing-level audit history
        res_drawing_corr = client.get(
            f"/api/v1/drawings/{drawing_id}/corrections"
        )
        assert res_drawing_corr.status_code == 200
        items = res_drawing_corr.json()["items"]
        assert len(items) == 2
        assert items[0]["corrected_value"] == {"label": "sofa"}
        assert items[1]["corrected_value"] == {"label": "bed"}

        # Global audit history
        res_all = client.get("/api/v1/corrections?skip=0&limit=10")
        assert res_all.status_code == 200
        assert res_all.json()["total"] == 2
        assert len(res_all.json()["items"]) == 2


def test_post_correction_rejects_unknown_class_and_missing_ids(
    tmp_path: Path,
) -> None:
    client, db_file = _setup_test_app(tmp_path)
    _, object_id = _seed_drawing_and_object(db_file)
    missing = str(uuid4())

    with client:
        res_bad = client.post(
            f"/api/v1/objects/{object_id}/corrections",
            json={"corrected_label": "spaceship"},
        )
        assert res_bad.status_code == 400
        assert "detail" in res_bad.json()
        assert "code" in res_bad.json()

        assert (
            client.post(
                f"/api/v1/objects/{missing}/corrections",
                json={"corrected_label": "sofa"},
            ).status_code
            == 404
        )
        assert (
            client.get(f"/api/v1/drawings/{missing}/corrections").status_code
            == 404
        )
