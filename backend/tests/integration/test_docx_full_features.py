"""Integration tests for multi-format uploads, hybrid checkpointed extraction, metadata/BOM diffing, and audit overrides."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from uuid import UUID

import pymupdf as fitz
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import Settings, get_settings
from app.core.database import Base, SessionLocal, get_engine
from app.core.seed import seed_annotation_classes
from app.main import create_app
from app.models.drawing import Drawing
from app.models.job import ProcessingJob
from app.models.supplementary import BomItem, SupplementaryAnnotation, TitleBlock
from app.services.extraction.hybrid_extractor import (
    HybridAnnotationRecord,
    HybridBomRecord,
    HybridTitleBlockRecord,
)


def _setup_app(tmp_path: Path) -> tuple[TestClient, Path, Path]:
    db_file = tmp_path / "full_docx_test.db"
    storage_root = tmp_path / "storage"
    (storage_root / "originals").mkdir(parents=True, exist_ok=True)

    test_settings = Settings(
        _env_file=None,
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        STORAGE_ROOT=storage_root.as_posix(),
        CORS_ORIGINS="http://localhost:5173",
        DEFAULT_USER_IDENTITY="chief-reviewer",
        GEMINI_API_KEY="AQ.test-key-999",
        GEMINI_MODEL="gemini-2.5-flash",
    )
    engine = get_engine(test_settings.database_url)
    Base.metadata.create_all(bind=engine)
    with SessionLocal(bind=engine) as db:
        seed_annotation_classes(db)

    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app, raise_server_exceptions=False), db_file, storage_root


def test_multipage_pdf_and_step_upload_and_sheets_endpoint(tmp_path: Path) -> None:
    client, _, _ = _setup_app(tmp_path)

    doc = fitz.open()
    p1 = doc.new_page(width=500, height=350)
    p1.insert_text((40, 60), "DWG NO: PDF-ASM-01", fontsize=11)
    p2 = doc.new_page(width=500, height=350)
    p2.insert_text((40, 60), "120.0 mm +/- 0.1 mm", fontsize=11, rotate=90)
    pdf_bytes = doc.tobytes()

    step_bytes = (
        "ISO-10303-21;\nDATA;\n"
        "#1=PRODUCT('ASM-1','Top Assembly','',(#9));\n"
        "#2=PRODUCT('PART-A','Sub Bracket','',(#9));\n"
        "#4=PRODUCT_DEFINITION_FORMATION('','',#1);\n"
        "#5=PRODUCT_DEFINITION_FORMATION('','',#2);\n"
        "#6=PRODUCT_DEFINITION('','',#4,#9);\n"
        "#7=PRODUCT_DEFINITION('','',#5,#9);\n"
        "#8=NEXT_ASSEMBLY_USAGE_OCCURRENCE('child','','',#6,#7,$);\n"
        "#3=CARTESIAN_POINT('p',(10.0,20.0,5.0));\n"
        "ENDSEC;\nEND-ISO-10303-21;\n"
    ).encode("utf-8")

    with client:
        res_pdf = client.post(
            "/api/v1/drawings/upload",
            files={"file": ("assembly_pkg.pdf", pdf_bytes, "application/pdf")},
        )
        assert res_pdf.status_code == 201
        pdf_payload = res_pdf.json()
        assert pdf_payload["drawing"]["source_format"] == "pdf"
        assert pdf_payload["drawing"]["total_sheets"] == 2
        assert len(pdf_payload["sheets"]) == 2

        sheets_res = client.get(
            f"/api/v1/drawings/{pdf_payload['drawing']['id']}/sheets"
        )
        assert sheets_res.status_code == 200
        assert len(sheets_res.json()) == 2

        res_step = client.post(
            "/api/v1/drawings/upload",
            files={"file": ("bracket.step", step_bytes, "application/step")},
        )
        assert res_step.status_code == 201
        step_id = res_step.json()["drawing"]["id"]

        supp_step = client.get(f"/api/v1/supplementary/drawings/{step_id}")
        assert supp_step.status_code == 200
        assert len(supp_step.json()["bom_items"]) == 2
        assert supp_step.json()["bom_items"][1]["assembly_level"] == 1
        original = client.get(f"/api/v1/drawings/{step_id}/original")
        assert original.status_code == 200
        assert original.content == step_bytes
        assert client.get(f"/api/v1/drawings/{pdf_payload['drawing']['id']}/original").status_code == 404


def test_hybrid_extraction_async_checkpoints_and_retry_resume(
    tmp_path: Path, monkeypatch
) -> None:
    client, db_file, storage_root = _setup_app(tmp_path)
    img_path = storage_root / "originals" / "blueprint_big.png"
    buf = BytesIO()
    Image.new("RGB", (800, 600), color=(250, 250, 250)).save(buf, format="PNG")
    img_path.write_bytes(buf.getvalue())

    engine = get_engine(f"sqlite:///{db_file.as_posix()}")
    with SessionLocal(bind=engine) as db:
        drawing = Drawing(
            filename="blueprint_big.png",
            source_type="user_upload",
            source_format="png",
            file_path="originals/blueprint_big.png",
            mime_type="image/png",
            width=800,
            height=600,
            channels=3,
            has_ground_truth=False,
            processing_status="completed",
        )
        db.add(drawing)
        db.commit()
        drawing_id = str(drawing.id)

    monkeypatch.setattr(
        "app.services.extraction.hybrid_extractor._extract_title_block_from_crop_gemini",
        lambda *_a, **_kw: HybridTitleBlockRecord(
            drawing_number="DWG-HYB-01",
            title="Gearbox Housing",
            revision="C",
            material="316L Stainless Steel",
            scale="1:1",
            units="mm",
            bbox=(0.55, 0.72, 0.42, 0.25),
        ),
    )
    monkeypatch.setattr(
        "app.services.extraction.hybrid_extractor._extract_bom_from_crop_gemini",
        lambda *_a, **_kw: [
            HybridBomRecord(
                item_number=1,
                part_number="GBX-100",
                description="Housing Assembly",
                quantity=1,
                material="316L",
                assembly_level=0,
                bbox=(0.50, 0.05, 0.45, 0.20),
            ),
            HybridBomRecord(
                item_number=2,
                part_number="GBX-101",
                description="M6 Socket Bolt",
                quantity=6,
                material="A4-80",
                assembly_level=1,
                parent_item_number=1,
                bbox=(0.50, 0.25, 0.45, 0.15),
            ),
        ],
    )
    monkeypatch.setattr(
        "app.services.extraction.hybrid_extractor._extract_callouts_from_region_gemini",
        lambda *_a, **_kw: [
            HybridAnnotationRecord(
                annotation_type="gdt",
                text="Flatness 0.02 mm Datum A",
                bbox=(0.18, 0.35, 0.22, 0.06),
                rotation_deg=90.0,
            )
        ],
    )

    with client:
        res_hyb = client.post(
            f"/api/v1/supplementary/drawings/{drawing_id}/extract?mode=hybrid"
        )
        assert res_hyb.status_code == 200
        body = res_hyb.json()
        assert body["title_block"]["material"] == "316L Stainless Steel"
        assert body["title_block"]["bbox_x"] is not None
        assert len(body["bom_items"]) == 2
        assert body["bom_items"][1]["parent_item_id"] == body["bom_items"][0]["id"]
        assert body["bom_items"][1]["assembly_level"] == 1
        assert body["bom_items"][1]["bbox_x"] is not None
        assert body["annotations"][0]["rotation_deg"] == 90.0

        # Test async job endpoint & checkpointed retry endpoint
        res_async = client.post(
            f"/api/v1/supplementary/drawings/{drawing_id}/extract-async?mode=hybrid"
        )
        assert res_async.status_code == 202
        job_id = res_async.json()["id"]

        res_job = client.get(f"/api/v1/jobs/{job_id}")
        assert res_job.status_code == 200
        assert res_job.json()["status"] == "completed"
        assert "programmatic_vector" in res_job.json()["checkpoints"]["completed_steps"]

    # Force a failed job state and verify POST /jobs/{id}/retry resumes it cleanly
    with SessionLocal(bind=engine) as db:
        job_row = db.get(ProcessingJob, UUID(job_id))
        assert job_row is not None
        job_row.status = "failed"
        job_row.error_message = "Simulated transient 429"
        db.commit()

    with client:
        res_retry = client.post(f"/api/v1/jobs/{job_id}/retry")
        assert res_retry.status_code == 202
        res_after = client.get(f"/api/v1/jobs/{job_id}")
        assert res_after.status_code == 200
        assert res_after.json()["status"] == "completed"
        assert res_after.json()["retry_count"] == 1


def test_metadata_bom_revision_diffing_and_engineer_overrides_audit(
    tmp_path: Path,
) -> None:
    client, db_file, storage_root = _setup_app(tmp_path)
    for fname in ("rev_a_eng.png", "rev_b_eng.png"):
        p = storage_root / "originals" / fname
        buf = BytesIO()
        Image.new("RGB", (400, 300), color=(240, 240, 240)).save(buf, format="PNG")
        p.write_bytes(buf.getvalue())

    engine = get_engine(f"sqlite:///{db_file.as_posix()}")
    with SessionLocal(bind=engine) as db:
        da = Drawing(
            filename="rev_a_eng.png",
            source_type="supplementary",
            file_path="originals/rev_a_eng.png",
            mime_type="image/png",
            width=400,
            height=300,
            channels=3,
            has_ground_truth=False,
            processing_status="completed",
        )
        db_b = Drawing(
            filename="rev_b_eng.png",
            source_type="supplementary",
            file_path="originals/rev_b_eng.png",
            mime_type="image/png",
            width=400,
            height=300,
            channels=3,
            has_ground_truth=False,
            processing_status="completed",
        )
        db.add_all([da, db_b])
        db.flush()

        db.add(
            TitleBlock(
                drawing_id=da.id,
                drawing_number="DWG-100",
                title="Bracket",
                revision="A",
                material="6061 Aluminum",
            )
        )
        db.add(
            TitleBlock(
                drawing_id=db_b.id,
                drawing_number="DWG-100",
                title="Bracket",
                revision="B",
                material="7075 Aluminum",
            )
        )
        db.add(
            BomItem(
                drawing_id=da.id,
                item_number=1,
                part_number="FST-M8",
                description="M8 Bolt",
                quantity=4,
                material="Alloy Steel",
            )
        )
        bom_b = BomItem(
            drawing_id=db_b.id,
            item_number=1,
            part_number="FST-M8",
            description="M8 Bolt",
            quantity=6,
            material="Stainless Steel 316",
        )
        db.add(bom_b)
        ann_b = SupplementaryAnnotation(
            drawing_id=db_b.id,
            annotation_type="gdt",
            text="Perpendicularity 0.05 A",
            bbox_x=0.2,
            bbox_y=0.3,
            bbox_w=0.2,
            bbox_h=0.05,
        )
        db.add(ann_b)
        db.commit()
        da_id, db_b_id, bom_b_id, ann_b_id = str(da.id), str(db_b.id), str(bom_b.id), str(ann_b.id)

    with client:
        res_pair = client.post(
            "/api/v1/revisions/pairs",
            json={
                "pair_key": "eng_meta_pair",
                "revision_a_drawing_id": da_id,
                "revision_b_drawing_id": db_b_id,
            },
        )
        assert res_pair.status_code == 201
        pair = res_pair.json()

        res_cmp = client.post(
            "/api/v1/revisions/compare",
            json={
                "revision_a_id": pair["revision_a"]["id"],
                "revision_b_id": pair["revision_b"]["id"],
            },
        )
        assert res_cmp.status_code == 200
        cmp_body = res_cmp.json()
        meta = cmp_body["metadata_diffs"]
        assert meta["total_metadata_changes"] >= 3
        tb_fields = {d["field"]: d for d in meta["title_block_diffs"]}
        assert tb_fields["revision"]["old_value"] == "A"
        assert tb_fields["revision"]["new_value"] == "B"
        assert tb_fields["material"]["new_value"] == "7075 Aluminum"
        assert any("quantity: 4 -> 6" in c for c in meta["bom_diffs"][0]["changes"])

        # Stored comparison lookup works even with 0 visual diffs
        res_get = client.get(
            f"/api/v1/revisions/comparisons/{cmp_body['comparison_id']}"
        )
        assert res_get.status_code == 200
        assert res_get.json()["metadata_diffs"]["total_metadata_changes"] >= 3

        # Engineer overrides + unified audit trail
        assert (
            client.patch(
                f"/api/v1/supplementary/drawings/{db_b_id}/title-block",
                json={"material": "Ti-6Al-4V", "notes": "Updated per ECO-42"},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/supplementary/bom-items/{bom_b_id}",
                json={"quantity": 8},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/v1/supplementary/annotations/{ann_b_id}",
                json={"text": "Perpendicularity 0.02 A"},
            ).status_code
            == 200
        )

        audit_res = client.get(f"/api/v1/drawings/{db_b_id}/corrections")
        assert audit_res.status_code == 200
        items = audit_res.json()["items"]
        assert len(items) == 3
        assert {i["entity_type"] for i in items} == {
            "title_block",
            "bom_item",
            "annotation",
        }
        assert all(i["user_identity"] == "chief-reviewer" for i in items)
