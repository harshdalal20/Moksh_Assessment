"""SQLAlchemy 2.0 ORM models for annotation_classes, drawings, drawing_samples, and drawing_objects."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

JSON_VARIANT = JSON().with_variant(JSONB(), "postgresql")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AnnotationClass(Base):
    """Reference catalog of the 30 canonical Voxel51/FloorPlanCAD classes."""

    __tablename__ = "annotation_classes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    category_group: Mapped[str] = mapped_column(String(64), nullable=False)
    is_stuff: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    display_color: Mapped[str] = mapped_column(String(16), nullable=False)

    objects: Mapped[list[DrawingObject]] = relationship(
        "DrawingObject", back_populates="annotation_class"
    )


class Drawing(Base):
    """Ingested FloorPlanCAD image, user-uploaded PNG/JPG, or supplementary sample drawing."""

    __tablename__ = "drawings"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('floorplancad', 'user_upload', 'supplementary')",
            name="ck_drawings_source_type",
        ),
        CheckConstraint(
            "mime_type IN ('image/png', 'image/jpeg')",
            name="ck_drawings_mime_type",
        ),
        CheckConstraint(
            "processing_status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_drawings_processing_status",
        ),
        CheckConstraint("width > 0", name="ck_drawings_width_positive"),
        CheckConstraint("height > 0", name="ck_drawings_height_positive"),
        CheckConstraint("channels > 0", name="ck_drawings_channels_positive"),
        Index("idx_drawings_source_type", "source_type"),
        Index("idx_drawings_status", "processing_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_format: Mapped[str] = mapped_column(
        String(16), nullable=False, default="png", server_default=text("'png'")
    )
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    original_file_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    mime_type: Mapped[str] = mapped_column(String(64), nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    channels: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_drawing_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawings.id", ondelete="CASCADE"),
        nullable=True,
    )
    sheet_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    total_sheets: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    vector_metadata: Mapped[dict[str, Any] | None] = mapped_column(
        JSON_VARIANT, nullable=True
    )
    has_ground_truth: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    processing_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    sample: Mapped[DrawingSample | None] = relationship(
        "DrawingSample",
        back_populates="drawing",
        uselist=False,
        cascade="all, delete-orphan",
    )
    objects: Mapped[list[DrawingObject]] = relationship(
        "DrawingObject",
        back_populates="drawing",
        cascade="all, delete-orphan",
    )


class DrawingSample(Base):
    """Links FloorPlanCAD-sourced drawings to their dataset metadata."""

    __tablename__ = "drawing_samples"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    drawing_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawings.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    sample_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    dataset_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        default="Voxel51/FloorPlanCAD",
        server_default=text("'Voxel51/FloorPlanCAD'"),
    )
    split: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="test",
        server_default=text("'test'"),
    )
    source_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    drawing: Mapped[Drawing] = relationship("Drawing", back_populates="sample")


class DrawingObject(Base):
    """Extracted architectural object or region with normalized [0, 1] bounding box."""

    __tablename__ = "drawing_objects"
    __table_args__ = (
        CheckConstraint(
            "annotation_source IN ('ground_truth', 'prediction')",
            name="ck_drawing_objects_annotation_source",
        ),
        CheckConstraint(
            "bbox_x >= 0.0 AND bbox_x <= 1.0",
            name="ck_drawing_objects_bbox_x",
        ),
        CheckConstraint(
            "bbox_y >= 0.0 AND bbox_y <= 1.0",
            name="ck_drawing_objects_bbox_y",
        ),
        CheckConstraint(
            "bbox_w > 0.0 AND bbox_w <= 1.0",
            name="ck_drawing_objects_bbox_w",
        ),
        CheckConstraint(
            "bbox_h > 0.0 AND bbox_h <= 1.0",
            name="ck_drawing_objects_bbox_h",
        ),
        Index("idx_drawing_objects_drawing_id", "drawing_id"),
        Index("idx_drawing_objects_class", "drawing_id", "current_label"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    drawing_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawings.id", ondelete="CASCADE"),
        nullable=False,
    )
    class_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("annotation_classes.id"),
        nullable=False,
    )
    original_label: Mapped[str] = mapped_column(String(64), nullable=False)
    current_label: Mapped[str] = mapped_column(String(64), nullable=False)
    annotation_source: Mapped[str] = mapped_column(String(32), nullable=False)
    source_sample_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    bbox_x: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    bbox_y: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    bbox_w: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    bbox_h: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    mask_data: Mapped[dict[str, Any] | list[Any] | None] = mapped_column(
        JSON_VARIANT, nullable=True
    )
    confidence: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    is_corrected: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    drawing: Mapped[Drawing] = relationship("Drawing", back_populates="objects")
    annotation_class: Mapped[AnnotationClass] = relationship(
        "AnnotationClass", back_populates="objects"
    )
