"""Integration tests for isolated supplementary engineering drawing endpoints (T068)."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.core.database import Base, SessionLocal, get_engine
from app.core.seed import seed_annotation_classes
from app.main import create_app
from app.models.drawing import Drawing


def _setup_test_app(tmp_path: Path) -> tuple[TestClient, Path]:
    db_file = tmp_path / "supplementary_test.db"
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


def _seed_floorplancad_drawing(db_file: Path) -> str:
    engine = get_engine(f"sqlite:///{db_file.as_posix()}")
    with SessionLocal(bind=engine) as db:
        drawing = Drawing(
            filename="floorplancad_only.png",
            source_type="floorplancad",
            file_path="originals/floorplancad_only.png",
            mime_type="image/png",
            width=1000,
            height=800,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        db.add(drawing)
        db.commit()
        return str(drawing.id)


def test_supplementary_endpoints_return_expected_fields_and_isolate_floorplancad(
    tmp_path: Path,
) -> None:
    client, db_file = _setup_test_app(tmp_path)
    floorplancad_id = _seed_floorplancad_drawing(db_file)

    with client:
        res_list = client.get("/api/v1/supplementary/drawings")
        assert res_list.status_code == 200
        items = res_list.json()["items"]
        assert len(items) >= 1

        first = items[0]
        assert first["attribution"] == "Supplementary Sample — Not from FloorPlanCAD"
        assert first["drawing_number"] == "DWG-MT-2026-001"
        assert first["bom_count"] == 3
        assert first["annotation_count"] == 3

        supp_id = first["id"]
        res_detail = client.get(f"/api/v1/supplementary/drawings/{supp_id}")
        assert res_detail.status_code == 200
        detail = res_detail.json()

        assert detail["drawing"]["source_type"] == "supplementary"
        assert detail["drawing"]["has_ground_truth"] is False
        assert detail["attribution"] == "Supplementary Sample — Not from FloorPlanCAD"
        assert detail["title_block"]["drawing_number"] == "DWG-MT-2026-001"
        assert detail["title_block"]["title"] == "Mounting Bracket Assembly"
        assert len(detail["bom_items"]) == 3
        assert len(detail["annotations"]) == 3
        assert {a["annotation_type"] for a in detail["annotations"]} == {
            "dimension",
            "gdt",
        }

        # FloorPlanCAD drawing ID must be rejected by supplementary endpoint
        res_reject = client.get(
            f"/api/v1/supplementary/drawings/{floorplancad_id}"
        )
        assert res_reject.status_code == 404

        # Unknown UUID must also return 404
        assert (
            client.get(f"/api/v1/supplementary/drawings/{uuid4()}").status_code
            == 404
        )
