"""SQLAlchemy 2.0 ORM models for revisions, revision_diffs, and corrections."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.drawing import JSON_VARIANT, Drawing, DrawingObject


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Revision(Base):
    """Tracks synthetic Revision A / Revision B drawings and their relationships."""

    __tablename__ = "revisions"
    __table_args__ = (
        CheckConstraint(
            "revision_label IN ('A', 'B')",
            name="ck_revisions_revision_label",
        ),
        Index("idx_revisions_pair_key", "pair_key", "revision_label"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    pair_key: Mapped[str] = mapped_column(String(128), nullable=False)
    revision_label: Mapped[str] = mapped_column(String(32), nullable=False)
    drawing_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawings.id", ondelete="CASCADE"),
        nullable=False,
    )
    parent_revision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("revisions.id"),
        nullable=True,
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    manifest_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    drawing: Mapped[Drawing] = relationship("Drawing")
    parent_revision: Mapped[Revision | None] = relationship(
        "Revision", remote_side="Revision.id"
    )


class RevisionDiff(Base):
    """Stores object-level and supporting image-level comparison results between Rev A and Rev B."""

    __tablename__ = "revision_diffs"
    __table_args__ = (
        CheckConstraint(
            "change_type IN ('added', 'removed', 'moved', 'modified_region')",
            name="ck_revision_diffs_change_type",
        ),
        Index("idx_revision_diffs_comparison", "comparison_id"),
        Index("idx_revision_diffs_pair", "revision_a_id", "revision_b_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    comparison_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), nullable=False
    )
    revision_a_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("revisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    revision_b_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("revisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    change_type: Mapped[str] = mapped_column(String(32), nullable=False)
    object_class: Mapped[str] = mapped_column(String(64), nullable=False)
    source_object_a_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawing_objects.id"),
        nullable=True,
    )
    source_object_b_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawing_objects.id"),
        nullable=True,
    )
    bbox_x: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    bbox_y: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    bbox_w: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    bbox_h: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    iou_score: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    displacement_px: Mapped[float | None] = mapped_column(
        Float(precision=53), nullable=True
    )
    overlay_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    revision_a: Mapped[Revision] = relationship(
        "Revision", foreign_keys=[revision_a_id]
    )
    revision_b: Mapped[Revision] = relationship(
        "Revision", foreign_keys=[revision_b_id]
    )
    source_object_a: Mapped[DrawingObject | None] = relationship(
        "DrawingObject", foreign_keys=[source_object_a_id]
    )
    source_object_b: Mapped[DrawingObject | None] = relationship(
        "DrawingObject", foreign_keys=[source_object_b_id]
    )


class RevisionComparisonMetadata(Base):
    """Persisted metadata/BOM/annotation diffs and alignment state for a comparison_id."""

    __tablename__ = "revision_comparison_metadata"

    comparison_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True
    )
    revision_a_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("revisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    revision_b_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("revisions.id", ondelete="CASCADE"),
        nullable=False,
    )
    was_aligned: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    metadata_diffs: Mapped[dict[str, Any]] = mapped_column(
        JSON_VARIANT,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )


class Correction(Base):
    """Immutable audit trail for manual annotation and engineering field edits."""

    __tablename__ = "corrections"
    __table_args__ = (
        Index("idx_corrections_drawing_id", "drawing_id", "created_at"),
        Index("idx_corrections_object_id", "object_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    object_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawing_objects.id", ondelete="CASCADE"),
        nullable=True,
    )
    entity_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="drawing_object",
        server_default=text("'drawing_object'"),
    )
    entity_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    drawing_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawings.id", ondelete="CASCADE"),
        nullable=False,
    )
    original_value: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False)
    corrected_value: Mapped[dict[str, Any]] = mapped_column(JSON_VARIANT, nullable=False)
    user_identity: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        default="local-engineer",
        server_default=text("'local-engineer'"),
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    drawing_object: Mapped[DrawingObject | None] = relationship("DrawingObject")
    drawing: Mapped[Drawing] = relationship("Drawing")
