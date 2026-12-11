"""Database seed script for the 30 canonical Voxel51/FloorPlanCAD annotation classes."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.classes import FLOORPLANCAD_CLASSES
from app.core.database import SessionLocal, get_engine
from app.models.drawing import AnnotationClass


def seed_annotation_classes(db: Session) -> int:
    """Idempotently seed all 30 FloorPlanCAD classes into annotation_classes.

    Returns the number of newly inserted rows.
    """
    existing_names = set(db.scalars(select(AnnotationClass.name)).all())
    inserted = 0
    for cls_def in FLOORPLANCAD_CLASSES:
        if cls_def.name in existing_names:
            continue
        db.add(
            AnnotationClass(
                id=cls_def.id,
                name=cls_def.name,
                category_group=cls_def.category_group,
                is_stuff=cls_def.is_stuff,
                display_color=cls_def.display_color,
            )
        )
        inserted += 1

    if inserted:
        db.commit()
    return inserted


def main() -> None:
    """Run the 30-class seed against the configured DATABASE_URL."""
    engine = get_engine()
    with SessionLocal(bind=engine) as db:
        inserted = seed_annotation_classes(db)
        print(f"Seeded {inserted} annotation_classes (30 canonical classes total).")


if __name__ == "__main__":
    main()
