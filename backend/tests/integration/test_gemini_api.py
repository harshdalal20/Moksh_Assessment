"""Integration tests for Gemini AI status, object analysis, extraction, and diff summary APIs."""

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
from app.models.drawing import AnnotationClass, Drawing, DrawingObject
from app.models.revision import Revision, RevisionDiff
from app.services.ai.drawing_ai import RevisionAiSummary
from app.services.extraction.ocr_extractor import (
    ExtractedAnnotation,
    ExtractedBomItem,
    ExtractedTitleBlock,
    OcrExtractionResult,
)


def _setup_test_app(
    tmp_path: Path,
    *,
    gemini_api_key: str = "AQ.test-key-0001",
    deepseek_api_key: str = "",
) -> tuple[TestClient, Path, Path]:
    db_file = tmp_path / "ai_test.db"
    storage_root = tmp_path / "storage"
    (storage_root / "originals").mkdir(parents=True, exist_ok=True)

    test_settings = Settings(
        _env_file=None,
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        STORAGE_ROOT=storage_root.as_posix(),
        CORS_ORIGINS="http://localhost:5173",
        GEMINI_API_KEY=gemini_api_key,
        GEMINI_MODEL="gemini-2.5-flash",
        DEEPSEEK_API_KEY=deepseek_api_key,
    )
    engine = get_engine(test_settings.database_url)
    Base.metadata.create_all(bind=engine)

    with SessionLocal(bind=engine) as db:
        seed_annotation_classes(db)

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app, raise_server_exceptions=False), db_file, storage_root


def _save_png(storage_root: Path, filename: str, size: tuple[int, int] = (200, 150)) -> Path:
    path = storage_root / "originals" / filename
    img = Image.new("RGB", size, color=(245, 245, 245))
    buf = BytesIO()
    img.save(buf, format="PNG")
    path.write_bytes(buf.getvalue())
    return path


def test_ai_status_endpoint_reports_configuration_without_leaking_key(tmp_path: Path) -> None:
    client, _, _ = _setup_test_app(tmp_path, gemini_api_key="AQ.super-secret-value")
    with client:
        res = client.get("/api/v1/ai/status")
    assert res.status_code == 200
    body = res.json()
    assert body == {
        "provider": "llm",
        "configured": True,
        "model": "gemini-2.5-flash",
    }
    assert "super-secret" not in res.text

    unconfigured_client, _, _ = _setup_test_app(tmp_path, gemini_api_key="")
    with unconfigured_client:
        res_off = unconfigured_client.get("/api/v1/ai/status")
    assert res_off.status_code == 200
    assert res_off.json()["configured"] is False


def test_llm_status_and_async_job_keep_selected_provider_settings(tmp_path: Path, monkeypatch) -> None:
    client, db_file, storage_root = _setup_test_app(
        tmp_path, gemini_api_key="", deepseek_api_key="new-provider-secret",
    )
    _save_png(storage_root, "llm.png")
    engine = get_engine(f"sqlite:///{db_file.as_posix()}")
    with SessionLocal(bind=engine) as db:
        drawing = Drawing(
            filename="llm.png", source_type="user_upload", file_path="originals/llm.png",
            mime_type="image/png", width=200, height=150, channels=3,
            has_ground_truth=False, processing_status="completed",
        )
        db.add(drawing)
        db.commit()
        drawing_id = str(drawing.id)

    received_settings = []
    monkeypatch.setattr(
        "app.api.supplementary.run_hybrid_extraction_job",
        lambda **kwargs: received_settings.append(kwargs["settings"]),
    )
    # No lifespan worker: exercise the HTTP background-task handoff deterministically.
    status = client.get("/api/v1/ai/status")
    assert status.json() == {
        "provider": "llm", "configured": True, "model": "deepseek/deepseek-v4.1-flash:free",
    }
    assert "new-provider-secret" not in status.text
    response = client.post(f"/api/v1/supplementary/drawings/{drawing_id}/extract-async?mode=hybrid")
    assert response.status_code == 202
    assert len(received_settings) == 1
    from app.services.ai.llm_client import LlmClient
    selected = LlmClient.from_settings(received_settings[0])
    assert isinstance(selected, LlmClient)
    assert selected.api_key == "new-provider-secret"
    assert "new-provider-secret" not in response.text


def test_analyze_drawing_persists_predictions_and_preserves_ground_truth(
    tmp_path: Path, monkeypatch
) -> None:
    client, db_file, storage_root = _setup_test_app(tmp_path)
    _save_png(storage_root, "floor_gt.png", (400, 300))

    engine = get_engine(f"sqlite:///{db_file.as_posix()}")
    with SessionLocal(bind=engine) as db:
        wall_cls = db.query(AnnotationClass).filter_by(name="wall").one()
        drawing = Drawing(
            filename="floor_gt.png",
            source_type="floorplancad",
            file_path="originals/floor_gt.png",
            mime_type="image/png",
            width=400,
            height=300,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        db.add(drawing)
        db.flush()
        db.add(
            DrawingObject(
                drawing_id=drawing.id,
                class_id=wall_cls.id,
                original_label="wall",
                current_label="wall",
                annotation_source="ground_truth",
                source_sample_id="sample_1",
                bbox_x=0.05,
                bbox_y=0.05,
                bbox_w=0.9,
                bbox_h=0.05,
            )
        )
        db.commit()
        drawing_id = str(drawing.id)

    from app.services.ai.drawing_ai import GeminiDetectedObject

    monkeypatch.setattr(
        "app.api.ai.detect_floorplan_objects_with_gemini",
        lambda **_kwargs: [
            GeminiDetectedObject(
                label="single_door",
                bbox_x=0.2,
                bbox_y=0.4,
                bbox_w=0.1,
                bbox_h=0.1,
                confidence=0.92,
            ),
            GeminiDetectedObject(
                label="sofa",
                bbox_x=0.5,
                bbox_y=0.5,
                bbox_w=0.2,
                bbox_h=0.15,
                confidence=0.88,
            ),
        ],
    )

    with client:
        res = client.post(f"/api/v1/drawings/{drawing_id}/analyze")
        assert res.status_code == 200
        payload = res.json()
        assert payload["model"] == "gemini-2.5-flash"
        assert payload["predicted_count"] == 2
        assert {item["current_label"] for item in payload["items"]} == {
            "single_door",
            "sofa",
        }
        assert all(
            item["annotation_source"] == "prediction" for item in payload["items"]
        )

        # Ground-truth wall must still be present alongside the 2 predictions
        res_all = client.get(f"/api/v1/drawings/{drawing_id}/objects")
        assert res_all.status_code == 200
        all_items = res_all.json()["items"]
        assert len(all_items) == 3
        assert sum(1 for i in all_items if i["annotation_source"] == "ground_truth") == 1
        assert sum(1 for i in all_items if i["annotation_source"] == "prediction") == 2


def test_supplementary_extract_uses_gemini_when_configured(
    tmp_path: Path, monkeypatch
) -> None:
    client, db_file, storage_root = _setup_test_app(tmp_path)
    _save_png(storage_root, "bracket_scan.png", (600, 400))

    engine = get_engine(f"sqlite:///{db_file.as_posix()}")
    with SessionLocal(bind=engine) as db:
        drawing = Drawing(
            filename="bracket_scan.png",
            source_type="user_upload",
            file_path="originals/bracket_scan.png",
            mime_type="image/png",
            width=600,
            height=400,
            channels=3,
            has_ground_truth=False,
            processing_status="completed",
        )
        db.add(drawing)
        db.commit()
        drawing_id = str(drawing.id)

    monkeypatch.setattr(
        "app.api.supplementary.extract_engineering_fields_with_gemini",
        lambda **_kwargs: OcrExtractionResult(
            raw_text="DWG-99 MOUNTING BRACKET",
            title_block=ExtractedTitleBlock(
                drawing_number="DWG-99",
                title="Mounting Bracket",
                revision="B",
                author="A. Engineer",
                date="2026-12-10",
                scale="1:1",
                units="mm",
            ),
            bom_items=[
                ExtractedBomItem(
                    item_number=1,
                    part_number="BRK-01",
                    description="Main Plate",
                    quantity=2,
                    material="6061-T6",
                )
            ],
            annotations=[
                ExtractedAnnotation(
                    annotation_type="gdt",
                    text="Perpendicularity 0.02 A",
                    bbox_x=0.3,
                    bbox_y=0.4,
                    bbox_w=0.2,
                    bbox_h=0.05,
                )
            ],
        ),
    )

    with client:
        res = client.post(
            f"/api/v1/supplementary/drawings/{drawing_id}/extract?mode=gemini"
        )
        assert res.status_code == 200
        body = res.json()
        assert body["extraction_method"] == "gemini"
        assert "LLM Extracted" in body["attribution"]
        assert body["title_block"]["drawing_number"] == "DWG-99"
        assert body["bom_items"][0]["part_number"] == "BRK-01"
        assert body["annotations"][0]["annotation_type"] == "gdt"


def test_revision_summarize_endpoint_returns_ai_summary(
    tmp_path: Path, monkeypatch
) -> None:
    client, db_file, storage_root = _setup_test_app(tmp_path)
    _save_png(storage_root, "rev_a.png", (300, 300))
    _save_png(storage_root, "rev_b.png", (300, 300))

    comparison_id = uuid4()
    engine = get_engine(f"sqlite:///{db_file.as_posix()}")
    with SessionLocal(bind=engine) as db:
        draw_a = Drawing(
            filename="rev_a.png",
            source_type="floorplancad",
            file_path="originals/rev_a.png",
            mime_type="image/png",
            width=300,
            height=300,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        draw_b = Drawing(
            filename="rev_b.png",
            source_type="floorplancad",
            file_path="originals/rev_b.png",
            mime_type="image/png",
            width=300,
            height=300,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        db.add_all([draw_a, draw_b])
        db.flush()

        rev_a = Revision(
            pair_key="pair_ai_01",
            revision_label="A",
            drawing_id=draw_a.id,
            is_synthetic=True,
        )
        rev_b = Revision(
            pair_key="pair_ai_01",
            revision_label="B",
            drawing_id=draw_b.id,
            is_synthetic=True,
        )
        db.add_all([rev_a, rev_b])
        db.flush()

        db.add(
            RevisionDiff(
                comparison_id=comparison_id,
                revision_a_id=rev_a.id,
                revision_b_id=rev_b.id,
                change_type="added",
                object_class="sink",
                bbox_x=0.7,
                bbox_y=0.2,
                bbox_w=0.1,
                bbox_h=0.1,
            )
        )
        db.commit()

    monkeypatch.setattr(
        "app.api.revisions.summarize_revision_diff_with_gemini",
        lambda **_kwargs: RevisionAiSummary(
            summary="A new sink was added in the upper-right quadrant.",
            highlights=["Added sink at [0.70, 0.20]"],
            engineering_impact="Plumbing rough-in required in upper-right room.",
            model="gemini-2.5-flash",
        ),
    )

    with client:
        res = client.post(
            f"/api/v1/revisions/comparisons/{comparison_id}/summarize"
        )
        assert res.status_code == 200
        body = res.json()
        assert body["pair_key"] == "pair_ai_01"
        assert body["model"] == "gemini-2.5-flash"
        assert "sink" in body["summary"]
        assert len(body["highlights"]) == 1
