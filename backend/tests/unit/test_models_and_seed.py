"""Unit tests for database model persistence and 30-class seed verification (T021)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.classes import FLOORPLANCAD_CLASSES, STUFF_CLASS_NAMES
from app.core.database import Base, SessionLocal
from app.core.seed import seed_annotation_classes
from app.models.drawing import AnnotationClass, Drawing, DrawingObject, DrawingSample
from app.models.revision import Correction, Revision, RevisionDiff
from app.workers.job_runner import (
    append_log,
    create_job,
    mark_completed,
    mark_failed,
    mark_processing,
    retry_job,
)


def _sqlite_session(tmp_path: Path) -> Session:
    db_file = tmp_path / "models_and_seed.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _enable_fk(dbapi_conn, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    return SessionLocal(bind=engine)


def test_seed_annotation_classes_populates_30_classes_idempotently(tmp_path: Path) -> None:
    db = _sqlite_session(tmp_path)
    try:
        first_insert = seed_annotation_classes(db)
        assert first_insert == 30

        second_insert = seed_annotation_classes(db)
        assert second_insert == 0

        rows = db.scalars(select(AnnotationClass).order_by(AnnotationClass.id)).all()
        assert len(rows) == 30
        assert {r.name for r in rows if r.is_stuff} == STUFF_CLASS_NAMES
        assert len([r for r in rows if not r.is_stuff]) == 28

        expected_by_name = {c.name: c for c in FLOORPLANCAD_CLASSES}
        for row in rows:
            expected = expected_by_name[row.name]
            assert row.id == expected.id
            assert row.category_group == expected.category_group
            assert row.is_stuff == expected.is_stuff
            assert row.display_color == expected.display_color
    finally:
        db.close()


def test_drawing_sample_object_revision_correction_persistence_and_cascade(tmp_path: Path) -> None:
    db = _sqlite_session(tmp_path)
    try:
        seed_annotation_classes(db)
        door_cls = db.scalar(select(AnnotationClass).where(AnnotationClass.name == "single_door"))
        sofa_cls = db.scalar(select(AnnotationClass).where(AnnotationClass.name == "sofa"))
        assert door_cls is not None and sofa_cls is not None

        drawing_a = Drawing(
            filename="rev_a.png",
            source_type="floorplancad",
            file_path="originals/rev_a.png",
            mime_type="image/png",
            width=1000,
            height=800,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        drawing_b = Drawing(
            filename="rev_b.png",
            source_type="floorplancad",
            file_path="originals/rev_b.png",
            mime_type="image/png",
            width=1000,
            height=800,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        db.add_all([drawing_a, drawing_b])
        db.flush()

        sample_a = DrawingSample(
            drawing_id=drawing_a.id,
            sample_id="fp_seed_001",
            source_metadata={"split": "test"},
        )
        obj_a = DrawingObject(
            drawing_id=drawing_a.id,
            class_id=door_cls.id,
            original_label="single_door",
            current_label="single_door",
            annotation_source="ground_truth",
            source_sample_id="fp_seed_001",
            bbox_x=0.1,
            bbox_y=0.2,
            bbox_w=0.15,
            bbox_h=0.12,
        )
        obj_b = DrawingObject(
            drawing_id=drawing_b.id,
            class_id=sofa_cls.id,
            original_label="sofa",
            current_label="sofa",
            annotation_source="ground_truth",
            source_sample_id="fp_seed_001_b",
            bbox_x=0.4,
            bbox_y=0.4,
            bbox_w=0.2,
            bbox_h=0.15,
        )
        db.add_all([sample_a, obj_a, obj_b])
        db.flush()

        rev_a = Revision(
            pair_key="pair_test_01",
            revision_label="A",
            drawing_id=drawing_a.id,
            is_synthetic=True,
        )
        db.add(rev_a)
        db.flush()

        rev_b = Revision(
            pair_key="pair_test_01",
            revision_label="B",
            drawing_id=drawing_b.id,
            parent_revision_id=rev_a.id,
            is_synthetic=True,
            manifest_path="sample_data/change_manifests/pair_test_01.json",
        )
        db.add(rev_b)
        db.flush()

        diff = RevisionDiff(
            comparison_id=rev_b.id,
            revision_a_id=rev_a.id,
            revision_b_id=rev_b.id,
            change_type="added",
            object_class="sofa",
            source_object_b_id=obj_b.id,
            bbox_x=0.4,
            bbox_y=0.4,
            bbox_w=0.2,
            bbox_h=0.15,
            overlay_path="overlays/pair_test_01.png",
        )
        correction = Correction(
            object_id=obj_a.id,
            drawing_id=drawing_a.id,
            original_value={"label": "single_door"},
            corrected_value={"label": "double_door"},
            user_identity="local-engineer",
            notes="Verified symbol swing",
        )
        db.add_all([diff, correction])
        db.commit()

        assert db.get(DrawingSample, sample_a.id) is not None
        assert db.get(Correction, correction.id) is not None
        assert db.get(RevisionDiff, diff.id) is not None

        # Deleting a standalone drawing cascades to its sample, objects, and corrections
        standalone = Drawing(
            filename="standalone.png",
            source_type="floorplancad",
            file_path="originals/standalone.png",
            mime_type="image/png",
            width=800,
            height=600,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        db.add(standalone)
        db.flush()
        standalone_sample = DrawingSample(drawing_id=standalone.id, sample_id="fp_standalone")
        standalone_obj = DrawingObject(
            drawing_id=standalone.id,
            class_id=door_cls.id,
            original_label="single_door",
            current_label="single_door",
            annotation_source="ground_truth",
            source_sample_id="fp_standalone",
            bbox_x=0.1,
            bbox_y=0.1,
            bbox_w=0.1,
            bbox_h=0.1,
        )
        db.add_all([standalone_sample, standalone_obj])
        db.commit()

        db.delete(standalone)
        db.commit()
        assert db.get(DrawingSample, standalone_sample.id) is None
        assert db.get(DrawingObject, standalone_obj.id) is None
    finally:
        db.close()


def test_model_constraints_and_processing_job_runner(tmp_path: Path) -> None:
    db = _sqlite_session(tmp_path)
    try:
        bad_drawing = Drawing(
            filename="bad.bmp",
            source_type="user_upload",
            file_path="originals/bad.bmp",
            mime_type="image/bmp",
            width=100,
            height=100,
            channels=3,
        )
        db.add(bad_drawing)
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()

        job = create_job(db, job_type="dataset_ingestion", initial_message="Queued")
        assert job.status == "pending"
        job = mark_processing(db, job.id, "Reading subset")
        assert job.status == "processing"
        job = append_log(db, job.id, "Parsed 5 samples")
        assert len(job.logs) == 3
        job = mark_failed(db, job.id, "Simulated transient error")
        assert job.status == "failed"
        job = retry_job(db, job.id)
        assert job.status == "pending"
        assert job.retry_count == 1
        assert job.error_message is None
        job = mark_completed(db, job.id, "Finished")
        assert job.status == "completed"
    finally:
        db.close()
