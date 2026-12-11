"""Isolated SQLAlchemy 2.0 ORM models for supplementary engineering drawing samples."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.drawing import Drawing


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TitleBlock(Base):
    """Title-block metadata for isolated supplementary engineering drawings (not FloorPlanCAD)."""

    __tablename__ = "title_blocks"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    drawing_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawings.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    drawing_number: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    revision: Mapped[str] = mapped_column(String(32), nullable=False, default="A")
    author: Mapped[str | None] = mapped_column(String(128), nullable=True)
    date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    scale: Mapped[str | None] = mapped_column(String(64), nullable=True)
    units: Mapped[str | None] = mapped_column(String(32), nullable=True)
    material: Mapped[str | None] = mapped_column(String(128), nullable=True)
    bbox_x: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    bbox_y: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    bbox_w: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    bbox_h: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    sheet_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    drawing: Mapped[Drawing] = relationship("Drawing")


class BomItem(Base):
    """Bill of Materials (BOM) row for supplementary engineering drawings."""

    __tablename__ = "bom_items"
    __table_args__ = (Index("idx_bom_items_drawing_id", "drawing_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    drawing_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawings.id", ondelete="CASCADE"),
        nullable=False,
    )
    parent_item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("bom_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    assembly_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    item_number: Mapped[int] = mapped_column(Integer, nullable=False)
    part_number: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    material: Mapped[str | None] = mapped_column(String(128), nullable=True)
    bbox_x: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    bbox_y: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    bbox_w: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    bbox_h: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    sheet_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    drawing: Mapped[Drawing] = relationship("Drawing")


class SupplementaryAnnotation(Base):
    """Dimension and GD&T annotations for supplementary engineering drawings."""

    __tablename__ = "annotations"
    __table_args__ = (
        CheckConstraint(
            "annotation_type IN ('dimension', 'gdt', 'note')",
            name="ck_annotations_type",
        ),
        Index("idx_annotations_drawing_id", "drawing_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    drawing_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("drawings.id", ondelete="CASCADE"),
        nullable=False,
    )
    annotation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    bbox_x: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    bbox_y: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    bbox_w: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    bbox_h: Mapped[float] = mapped_column(Float(precision=53), nullable=False)
    sheet_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    rotation_deg: Mapped[float | None] = mapped_column(Float(precision=53), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )

    drawing: Mapped[Drawing] = relationship("Drawing")
