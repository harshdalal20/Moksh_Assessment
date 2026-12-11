"""Unit tests validating T012 (database session), T013 (30-class taxonomy), and T014 (drawing ORM models)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.classes import (
    CATEGORY_GROUPS,
    FLOORPLANCAD_CLASSES,
    FLOORPLANCAD_CLASS_NAMES,
    STUFF_CLASS_NAMES,
    get_class_def,
    is_valid_class_name,
)
from app.core.config import Settings
from app.core.database import Base, SessionLocal, get_db, get_engine
from app.core.seed import seed_annotation_classes
from app.models.drawing import AnnotationClass, Drawing, DrawingObject, DrawingSample
from app.models.job import ProcessingJob
from app.models.revision import Correction, Revision, RevisionDiff
from app.schemas.common import AnnotationClassSchema, ErrorResponse, ProcessingJobSchema
from app.schemas.drawing import DrawingDetail, DrawingSummary


def _sqlite_session(tmp_path: Path) -> Session:
    db_file = tmp_path / "test_phase2.db"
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


def test_get_db_yields_and_closes_session(tmp_path: Path) -> None:
    db_file = tmp_path / "get_db.db"
    test_settings = Settings(
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        STORAGE_ROOT=(tmp_path / "storage").as_posix(),
    )
    gen = get_db(settings=test_settings)
    session = next(gen)
    assert isinstance(session, Session)
    assert session.bind == get_engine(test_settings.database_url)
    with pytest.raises(StopIteration):
        next(gen)


def test_floorplancad_30_class_taxonomy() -> None:
    assert len(FLOORPLANCAD_CLASSES) == 30
    assert len(FLOORPLANCAD_CLASS_NAMES) == 30

    stuff_classes = [c for c in FLOORPLANCAD_CLASSES if c.is_stuff]
    thing_classes = [c for c in FLOORPLANCAD_CLASSES if not c.is_stuff]
    assert len(stuff_classes) == 2
    assert len(thing_classes) == 28
    assert STUFF_CLASS_NAMES == frozenset({"wall", "parking"})

    hex_pattern = re.compile(r"^#[0-9A-Fa-f]{6}$")
    for cls in FLOORPLANCAD_CLASSES:
        assert cls.category_group in CATEGORY_GROUPS
        assert hex_pattern.match(cls.display_color)
        assert is_valid_class_name(cls.name)
        assert get_class_def(cls.name) == cls

    assert not is_valid_class_name("nonexistent_class")
    assert get_class_def("nonexistent_class") is None


def test_drawing_orm_models_crud_and_constraints(tmp_path: Path) -> None:
    db = _sqlite_session(tmp_path)
    try:
        cls_row = AnnotationClass(
            name="single_door",
            category_group="doors",
            is_stuff=False,
            display_color="#E11D48",
        )
        db.add(cls_row)
        db.flush()

        drawing = Drawing(
            filename="sample_001.png",
            source_type="floorplancad",
            file_path="originals/sample_001.png",
            mime_type="image/png",
            width=1024,
            height=768,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        db.add(drawing)
        db.flush()

        sample = DrawingSample(
            drawing_id=drawing.id,
            sample_id="fp_sample_001",
            source_metadata={"tags": ["test"]},
        )
        obj = DrawingObject(
            drawing_id=drawing.id,
            class_id=cls_row.id,
            original_label="single_door",
            current_label="single_door",
            annotation_source="ground_truth",
            source_sample_id="fp_sample_001",
            bbox_x=0.1,
            bbox_y=0.2,
            bbox_w=0.05,
            bbox_h=0.08,
        )
        db.add_all([sample, obj])
        db.commit()

        loaded = db.get(Drawing, drawing.id)
        assert loaded is not None
        assert loaded.sample is not None
        assert loaded.sample.sample_id == "fp_sample_001"
        assert len(loaded.objects) == 1
        assert loaded.objects[0].annotation_source == "ground_truth"

        # Verify CHECK constraint rejects invalid source_type
        bad_drawing = Drawing(
            filename="bad.png",
            source_type="invalid_source",
            file_path="originals/bad.png",
            mime_type="image/png",
            width=100,
            height=100,
            channels=3,
        )
        db.add(bad_drawing)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Verify CHECK constraint rejects out-of-range bbox_w == 0
        bad_obj = DrawingObject(
            drawing_id=drawing.id,
            class_id=cls_row.id,
            original_label="single_door",
            current_label="single_door",
            annotation_source="ground_truth",
            bbox_x=0.1,
            bbox_y=0.2,
            bbox_w=0.0,
            bbox_h=0.1,
        )
        db.add(bad_obj)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_seed_annotation_classes_idempotent(tmp_path: Path) -> None:
    db = _sqlite_session(tmp_path)
    try:
        first_inserted = seed_annotation_classes(db)
        assert first_inserted == 30
        second_inserted = seed_annotation_classes(db)
        assert second_inserted == 0
        assert db.query(AnnotationClass).count() == 30
    finally:
        db.close()


def test_revision_correction_job_models_and_constraints(tmp_path: Path) -> None:
    db = _sqlite_session(tmp_path)
    try:
        seed_annotation_classes(db)
        door_cls = db.query(AnnotationClass).filter_by(name="single_door").one()

        drawing_a = Drawing(
            filename="rev_a.png",
            source_type="floorplancad",
            file_path="originals/rev_a.png",
            mime_type="image/png",
            width=800,
            height=600,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        drawing_b = Drawing(
            filename="rev_b.png",
            source_type="floorplancad",
            file_path="originals/rev_b.png",
            mime_type="image/png",
            width=800,
            height=600,
            channels=3,
            has_ground_truth=True,
            processing_status="completed",
        )
        db.add_all([drawing_a, drawing_b])
        db.flush()

        obj_a = DrawingObject(
            drawing_id=drawing_a.id,
            class_id=door_cls.id,
            original_label="single_door",
            current_label="single_door",
            annotation_source="ground_truth",
            bbox_x=0.1,
            bbox_y=0.1,
            bbox_w=0.1,
            bbox_h=0.1,
        )
        rev_a = Revision(pair_key="pair_001", revision_label="A", drawing_id=drawing_a.id)
        db.add_all([obj_a, rev_a])
        db.flush()

        rev_b = Revision(
            pair_key="pair_001",
            revision_label="B",
            drawing_id=drawing_b.id,
            parent_revision_id=rev_a.id,
        )
        db.add(rev_b)
        db.flush()

        diff = RevisionDiff(
            comparison_id=rev_b.id,
            revision_a_id=rev_a.id,
            revision_b_id=rev_b.id,
            change_type="removed",
            object_class="single_door",
            source_object_a_id=obj_a.id,
            bbox_x=0.1,
            bbox_y=0.1,
            bbox_w=0.1,
            bbox_h=0.1,
        )
        correction = Correction(
            object_id=obj_a.id,
            drawing_id=drawing_a.id,
            original_value={"label": "single_door"},
            corrected_value={"label": "double_door"},
            notes="Reviewer update",
        )
        job = ProcessingJob(
            job_type="drawing_upload",
            target_id=drawing_a.id,
            status="completed",
            logs=[{"message": "done"}],
        )
        db.add_all([diff, correction, job])
        db.commit()

        # Validate Pydantic v2 schemas from ORM instances (T017)
        err = ErrorResponse(detail="Not found", code="NOT_FOUND")
        assert err.code == "NOT_FOUND"

        cls_schema = AnnotationClassSchema.model_validate(door_cls)
        assert cls_schema.name == "single_door"

        summary_schema = DrawingSummary.model_validate(drawing_a)
        detail_schema = DrawingDetail.model_validate(drawing_a)
        assert summary_schema.filename == "rev_a.png"
        assert detail_schema.file_path == "originals/rev_a.png"

        job_schema = ProcessingJobSchema.model_validate(job)
        assert job_schema.status == "completed"
        assert job_schema.retry_count == 0

        # Invalid revision_label constraint
        bad_rev = Revision(pair_key="pair_bad", revision_label="C", drawing_id=drawing_a.id)
        db.add(bad_rev)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()

        # Invalid processing_jobs.status constraint
        bad_job = ProcessingJob(job_type="drawing_upload", status="unknown")
        db.add(bad_job)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()
