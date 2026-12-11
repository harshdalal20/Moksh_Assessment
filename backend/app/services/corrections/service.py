"""Service layer for manual annotation corrections and immutable audit history."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.errors import NotFoundError, ValidationAppError
from app.models.drawing import AnnotationClass, Drawing, DrawingObject
from app.models.revision import Correction


@dataclass(frozen=True, slots=True)
class CorrectionResult:
    """Result returned after applying a manual annotation correction."""

    drawing_object: DrawingObject
    correction: Correction
    image_width: int
    image_height: int


class CorrectionService:
    """Applies annotation label corrections while preserving original_label and audit history.

    Cites data-model.md:
    - drawing_objects.original_label is preserved intact
    - drawing_objects.current_label and is_corrected are updated
    - corrections rows are immutable append-only audit records
    """

    def apply_correction(
        self,
        db: Session,
        object_id: UUID,
        corrected_label: str,
        user_identity: str | None = None,
        notes: str | None = None,
        default_user_identity: str = "local-engineer",
    ) -> CorrectionResult:
        """Validate class label, update current_label, and append immutable correction row."""
        obj = db.scalar(
            select(DrawingObject)
            .options(
                joinedload(DrawingObject.drawing),
                joinedload(DrawingObject.annotation_class),
            )
            .where(DrawingObject.id == object_id)
        )
        if obj is None:
            raise NotFoundError(
                f"Drawing object '{object_id}' was not found.",
                code="OBJECT_NOT_FOUND",
            )

        clean_label = corrected_label.strip()
        target_cls = db.scalar(
            select(AnnotationClass).where(AnnotationClass.name == clean_label)
        )
        if target_cls is None:
            raise ValidationAppError(
                f"Unknown FloorPlanCAD annotation class '{corrected_label}'.",
                code="UNKNOWN_ANNOTATION_CLASS",
            )

        previous_label = obj.current_label
        resolved_user = (
            user_identity.strip()
            if user_identity and user_identity.strip()
            else default_user_identity
        )

        # Preserve obj.original_label intact; update current_label, class_id, and is_corrected.
        obj.class_id = target_cls.id
        obj.current_label = target_cls.name
        obj.annotation_class = target_cls
        obj.is_corrected = True

        correction = Correction(
            object_id=obj.id,
            drawing_id=obj.drawing_id,
            original_value={"label": previous_label},
            corrected_value={"label": target_cls.name},
            user_identity=resolved_user,
            notes=notes,
        )
        db.add(correction)
        db.commit()
        db.refresh(obj)
        db.refresh(correction)

        return CorrectionResult(
            drawing_object=obj,
            correction=correction,
            image_width=obj.drawing.width,
            image_height=obj.drawing.height,
        )

    def list_drawing_corrections(
        self,
        db: Session,
        drawing_id: UUID,
    ) -> list[Correction]:
        """List chronological correction records for a specific drawing."""
        drawing = db.get(Drawing, drawing_id)
        if drawing is None:
            raise NotFoundError(
                f"Drawing '{drawing_id}' was not found.",
                code="DRAWING_NOT_FOUND",
            )

        return list(
            db.scalars(
                select(Correction)
                .where(Correction.drawing_id == drawing_id)
                .order_by(Correction.created_at.asc())
            ).all()
        )

    def list_all_corrections(
        self,
        db: Session,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[list[Correction], int]:
        """List global correction audit history with total count."""
        total = int(db.scalar(select(func.count(Correction.id))) or 0)
        items = list(
            db.scalars(
                select(Correction)
                .order_by(Correction.created_at.desc())
                .offset(skip)
                .limit(limit)
            ).all()
        )
        return items, total
