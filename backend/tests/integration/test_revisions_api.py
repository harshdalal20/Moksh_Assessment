"""Integration tests comparing synthetic Rev A/B pairs against change_manifests (T054)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import REPO_ROOT, Settings, get_settings
from app.core.database import Base, SessionLocal, get_engine
from app.core.seed import seed_annotation_classes
from app.main import create_app
from app.models.drawing import AnnotationClass, Drawing, DrawingObject

SAMPLE_DATA_DIR = REPO_ROOT / "sample_data"


def _setup_test_app(tmp_path: Path) -> tuple[TestClient, Path, Path]:
    db_file = tmp_path / "revisions_test.db"
    storage_root = tmp_path / "storage"
    (storage_root / "originals").mkdir(parents=True, exist_ok=True)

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
    return TestClient(app, raise_server_exceptions=False), db_file, storage_root


def _ingest_synthetic_json(
    db_file: Path,
    storage_root: Path,
    json_path: Path,
    png_path: Path,
) -> str:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    dest_png = storage_root / "originals" / png_path.name
    shutil.copy2(png_path, dest_png)

    engine = get_engine(f"sqlite:///{db_file.as_posix()}")
    with SessionLocal(bind=engine) as db:
        class_by_name = {
            row.name: row.id for row in db.query(AnnotationClass).all()
        }
        drawing = Drawing(
            filename=png_path.name,
            source_type="floorplancad",
            file_path=f"originals/{png_path.name}",
            mime_type="image/png",
            width=data["width"],
            height=data["height"],
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        db.add(drawing)
        db.flush()

        for det in data["ground_truth"]["detections"]:
            bx, by, bw, bh = det["bounding_box"]
            label = det["label"]
            db.add(
                DrawingObject(
                    drawing_id=drawing.id,
                    class_id=class_by_name[label],
                    original_label=label,
                    current_label=label,
                    annotation_source="ground_truth",
                    source_sample_id=data["sample_id"],
                    bbox_x=bx,
                    bbox_y=by,
                    bbox_w=bw,
                    bbox_h=bh,
                    mask_data=det.get("mask"),
                )
            )
        db.commit()
        return str(drawing.id)


def test_synthetic_revision_pairs_match_change_manifests(tmp_path: Path) -> None:
    client, db_file, storage_root = _setup_test_app(tmp_path)

    for idx in ("001", "002"):
        manifest = json.loads(
            (SAMPLE_DATA_DIR / "change_manifests" / f"pair_{idx}.json").read_text(
                encoding="utf-8"
            )
        )
        drawing_a_id = _ingest_synthetic_json(
            db_file,
            storage_root,
            SAMPLE_DATA_DIR / "synthetic_revision_a" / f"rev_a_{idx}.json",
            SAMPLE_DATA_DIR / "synthetic_revision_a" / f"rev_a_{idx}.png",
        )
        drawing_b_id = _ingest_synthetic_json(
            db_file,
            storage_root,
            SAMPLE_DATA_DIR / "synthetic_revision_b" / f"rev_b_{idx}.json",
            SAMPLE_DATA_DIR / "synthetic_revision_b" / f"rev_b_{idx}.png",
        )

        with client:
            res_pair = client.post(
                "/api/v1/revisions/pairs",
                json={
                    "pair_key": manifest["pair_key"],
                    "revision_a_drawing_id": drawing_a_id,
                    "revision_b_drawing_id": drawing_b_id,
                    "manifest_path": f"sample_data/change_manifests/pair_{idx}.json",
                    "notes": "Synthetic test pair",
                },
            )
            assert res_pair.status_code == 201
            pair = res_pair.json()
            assert pair["is_synthetic"] is True

            # Duplicate pair_key must return 409 Conflict
            res_dup = client.post(
                "/api/v1/revisions/pairs",
                json={
                    "pair_key": manifest["pair_key"],
                    "revision_a_drawing_id": drawing_a_id,
                    "revision_b_drawing_id": drawing_b_id,
                },
            )
            assert res_dup.status_code == 409

            res_cmp = client.post(
                "/api/v1/revisions/compare",
                json={
                    "revision_a_id": pair["revision_a"]["id"],
                    "revision_b_id": pair["revision_b"]["id"],
                },
            )
            assert res_cmp.status_code == 200
            report = res_cmp.json()
            assert report["is_synthetic"] is True
            assert report["summary"]["added"] == manifest["expected_summary"]["added"]
            assert report["summary"]["removed"] == manifest["expected_summary"]["removed"]
            assert report["summary"]["moved"] == manifest["expected_summary"]["moved"]

            detected_pairs = {
                (d["change_type"], d["object_class"])
                for d in report["diffs"]
                if d["change_type"] in {"added", "removed", "moved"}
            }
            expected_pairs = {
                (c["change_type"], c["class_name"])
                for c in manifest["expected_changes"]
            }
            assert expected_pairs == detected_pairs

            # GET /revisions/comparisons/{id}
            comp_id = report["comparison_id"]
            res_get = client.get(f"/api/v1/revisions/comparisons/{comp_id}")
            assert res_get.status_code == 200
            assert res_get.json()["comparison_id"] == comp_id

            # GET /revisions/comparisons/{id}/overlay
            res_overlay = client.get(
                f"/api/v1/revisions/comparisons/{comp_id}/overlay"
            )
            assert res_overlay.status_code == 200
            assert res_overlay.headers["content-type"] == "image/png"
            assert len(res_overlay.content) > 100

    with client:
        res_list = client.get("/api/v1/revisions")
        assert res_list.status_code == 200
        assert len(res_list.json()["pairs"]) == 2


def test_revision_endpoints_404_for_missing_ids(tmp_path: Path) -> None:
    client, _, _ = _setup_test_app(tmp_path)
    missing = str(uuid4())

    with client:
        assert (
            client.post(
                "/api/v1/revisions/compare",
                json={"revision_a_id": missing, "revision_b_id": missing},
            ).status_code
            == 404
        )
        assert client.get(f"/api/v1/revisions/comparisons/{missing}").status_code == 404
        assert (
            client.get(f"/api/v1/revisions/comparisons/{missing}/overlay").status_code
            == 404
        )
