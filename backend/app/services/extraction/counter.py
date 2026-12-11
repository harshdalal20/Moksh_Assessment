"""Per-class and category-group object counting for FloorPlanCAD drawings."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.classes import get_class_def
from app.models.drawing import DrawingObject


@dataclass(frozen=True, slots=True)
class ClassCountItem:
    """Object count for a single FloorPlanCAD annotation class."""

    class_name: str
    category_group: str
    is_stuff: bool
    display_color: str
    count: int


@dataclass(frozen=True, slots=True)
class CategoryGroupCountItem:
    """Aggregated object count for a FloorPlanCAD category group."""

    category_group: str
    count: int


@dataclass(frozen=True, slots=True)
class ObjectCountSummary:
    """Total, per-class, and per-category-group object counts."""

    total: int
    by_class: list[ClassCountItem]
    by_category_group: list[CategoryGroupCountItem]


def count_objects(objects: Iterable[DrawingObject | str]) -> ObjectCountSummary:
    """Compute per-class and category-group counts using each object's current_label."""
    class_counter: Counter[str] = Counter()
    for item in objects:
        label = item if isinstance(item, str) else item.current_label
        if label:
            class_counter[label] += 1

    group_counter: Counter[str] = Counter()
    by_class: list[ClassCountItem] = []

    for class_name, count in sorted(
        class_counter.items(), key=lambda pair: (-pair[1], pair[0])
    ):
        cls_def = get_class_def(class_name)
        category_group = cls_def.category_group if cls_def else "unknown"
        is_stuff = cls_def.is_stuff if cls_def else False
        display_color = cls_def.display_color if cls_def else "#64748B"

        group_counter[category_group] += count
        by_class.append(
            ClassCountItem(
                class_name=class_name,
                category_group=category_group,
                is_stuff=is_stuff,
                display_color=display_color,
                count=count,
            )
        )

    by_category_group = [
        CategoryGroupCountItem(category_group=group, count=count)
        for group, count in sorted(
            group_counter.items(), key=lambda pair: (-pair[1], pair[0])
        )
    ]

    return ObjectCountSummary(
        total=sum(class_counter.values()),
        by_class=by_class,
        by_category_group=by_category_group,
    )


def count_drawing_objects(db: Session, drawing_id: UUID) -> ObjectCountSummary:
    """Query DrawingObject.current_label for a drawing and return aggregated counts."""
    labels = db.scalars(
        select(DrawingObject.current_label).where(DrawingObject.drawing_id == drawing_id)
    ).all()
    return count_objects(labels)
