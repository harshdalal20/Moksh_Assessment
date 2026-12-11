"""Metadata, Title Block, hierarchical BOM, and GD&T/Annotation diffing across revisions."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.supplementary import BomItem, SupplementaryAnnotation, TitleBlock
from app.services.revision_diff.iou import compute_iou

_TITLE_BLOCK_FIELDS: tuple[str, ...] = (
    "drawing_number",
    "title",
    "revision",
    "author",
    "date",
    "scale",
    "units",
    "material",
)


def _norm_str(val: str | None) -> str:
    return " ".join((val or "").strip().split())


def compute_title_block_diffs(
    tb_a: TitleBlock | None,
    tb_b: TitleBlock | None,
) -> list[dict[str, Any]]:
    """Compare TitleBlock fields between Revision A and Revision B."""
    if tb_a is None and tb_b is None:
        return []

    diffs: list[dict[str, Any]] = []
    for field in _TITLE_BLOCK_FIELDS:
        val_a = getattr(tb_a, field, None) if tb_a is not None else None
        val_b = getattr(tb_b, field, None) if tb_b is not None else None
        norm_a = _norm_str(val_a)
        norm_b = _norm_str(val_b)
        if norm_a == norm_b:
            continue
        if not norm_a and norm_b:
            change_type = "added"
        elif norm_a and not norm_b:
            change_type = "removed"
        else:
            change_type = "modified"
        diffs.append(
            {
                "field": field,
                "change_type": change_type,
                "old_value": val_a,
                "new_value": val_b,
            }
        )
    return diffs


def compute_bom_diffs(
    bom_a: list[BomItem],
    bom_b: list[BomItem],
) -> list[dict[str, Any]]:
    """Compare BOM items by part_number (with item_number fallback) across revisions."""
    if not bom_a and not bom_b:
        return []

    def make_key(item: BomItem) -> str:
        part = _norm_str(item.part_number).upper()
        return part if part else f"ITEM_{item.item_number}"

    map_a: dict[str, BomItem] = {}
    for row in bom_a:
        map_a.setdefault(make_key(row), row)

    map_b: dict[str, BomItem] = {}
    for row in bom_b:
        map_b.setdefault(make_key(row), row)

    diffs: list[dict[str, Any]] = []
    for key in sorted(set(map_a.keys()) | set(map_b.keys())):
        a = map_a.get(key)
        b = map_b.get(key)
        if a is not None and b is None:
            diffs.append(
                {
                    "change_type": "removed",
                    "part_number": a.part_number,
                    "item_number": a.item_number,
                    "description": a.description,
                    "old_quantity": a.quantity,
                    "new_quantity": None,
                    "old_material": a.material,
                    "new_material": None,
                    "changes": [f"Removed part {a.part_number} (qty {a.quantity})"],
                }
            )
        elif a is None and b is not None:
            diffs.append(
                {
                    "change_type": "added",
                    "part_number": b.part_number,
                    "item_number": b.item_number,
                    "description": b.description,
                    "old_quantity": None,
                    "new_quantity": b.quantity,
                    "old_material": None,
                    "new_material": b.material,
                    "changes": [f"Added part {b.part_number} (qty {b.quantity})"],
                }
            )
        elif a is not None and b is not None:
            field_changes: list[str] = []
            if a.quantity != b.quantity:
                field_changes.append(f"quantity: {a.quantity} -> {b.quantity}")
            if _norm_str(a.material) != _norm_str(b.material):
                field_changes.append(
                    f"material: {a.material or '—'} -> {b.material or '—'}"
                )
            if _norm_str(a.description) != _norm_str(b.description):
                field_changes.append(
                    f"description: {a.description} -> {b.description}"
                )
            if a.assembly_level != b.assembly_level:
                field_changes.append(
                    f"assembly_level: {a.assembly_level} -> {b.assembly_level}"
                )
            if field_changes:
                diffs.append(
                    {
                        "change_type": "modified",
                        "part_number": b.part_number,
                        "item_number": b.item_number,
                        "description": b.description,
                        "old_quantity": a.quantity,
                        "new_quantity": b.quantity,
                        "old_material": a.material,
                        "new_material": b.material,
                        "changes": field_changes,
                    }
                )
    return diffs


def compute_annotation_diffs(
    anns_a: list[SupplementaryAnnotation],
    anns_b: list[SupplementaryAnnotation],
) -> list[dict[str, Any]]:
    """Compare dimensions, GD&T tolerances, and notes by exact text or spatial IoU."""
    if not anns_a and not anns_b:
        return []

    matched_b: set[int] = set()
    matched_a: set[int] = set()
    diffs: list[dict[str, Any]] = []

    # Pass 1: Exact normalized text + type match
    for idx_a, a in enumerate(anns_a):
        na = _norm_str(a.text).lower()
        for idx_b, b in enumerate(anns_b):
            if idx_b in matched_b:
                continue
            if a.annotation_type == b.annotation_type and na == _norm_str(b.text).lower():
                matched_a.add(idx_a)
                matched_b.add(idx_b)
                break

    # Pass 2: Spatial IoU match for modified dimension/tolerance text at same location
    for idx_a, a in enumerate(anns_a):
        if idx_a in matched_a:
            continue
        best_idx: int | None = None
        best_iou = 0.0
        box_a = (a.bbox_x, a.bbox_y, a.bbox_w, a.bbox_h)
        for idx_b, b in enumerate(anns_b):
            if idx_b in matched_b or a.annotation_type != b.annotation_type:
                continue
            iou = compute_iou(box_a, (b.bbox_x, b.bbox_y, b.bbox_w, b.bbox_h))
            if iou >= 0.30 and iou > best_iou:
                best_iou = iou
                best_idx = idx_b
        if best_idx is not None:
            b = anns_b[best_idx]
            matched_a.add(idx_a)
            matched_b.add(best_idx)
            diffs.append(
                {
                    "change_type": "modified",
                    "annotation_type": b.annotation_type,
                    "old_text": a.text,
                    "new_text": b.text,
                    "bbox": [b.bbox_x, b.bbox_y, b.bbox_w, b.bbox_h],
                }
            )

    for idx_a, a in enumerate(anns_a):
        if idx_a not in matched_a:
            diffs.append(
                {
                    "change_type": "removed",
                    "annotation_type": a.annotation_type,
                    "old_text": a.text,
                    "new_text": None,
                    "bbox": [a.bbox_x, a.bbox_y, a.bbox_w, a.bbox_h],
                }
            )

    for idx_b, b in enumerate(anns_b):
        if idx_b not in matched_b:
            diffs.append(
                {
                    "change_type": "added",
                    "annotation_type": b.annotation_type,
                    "old_text": None,
                    "new_text": b.text,
                    "bbox": [b.bbox_x, b.bbox_y, b.bbox_w, b.bbox_h],
                }
            )

    return diffs


def compute_metadata_and_bom_diffs(
    db: Session,
    drawing_a_id: UUID,
    drawing_b_id: UUID,
) -> dict[str, Any]:
    """Compute Title Block, BOM, and Dimension/GD&T diffs between two drawings."""
    tb_a = db.scalar(select(TitleBlock).where(TitleBlock.drawing_id == drawing_a_id))
    tb_b = db.scalar(select(TitleBlock).where(TitleBlock.drawing_id == drawing_b_id))

    bom_a = list(
        db.scalars(
            select(BomItem)
            .where(BomItem.drawing_id == drawing_a_id)
            .order_by(BomItem.item_number.asc())
        ).all()
    )
    bom_b = list(
        db.scalars(
            select(BomItem)
            .where(BomItem.drawing_id == drawing_b_id)
            .order_by(BomItem.item_number.asc())
        ).all()
    )

    anns_a = list(
        db.scalars(
            select(SupplementaryAnnotation).where(
                SupplementaryAnnotation.drawing_id == drawing_a_id
            )
        ).all()
    )
    anns_b = list(
        db.scalars(
            select(SupplementaryAnnotation).where(
                SupplementaryAnnotation.drawing_id == drawing_b_id
            )
        ).all()
    )

    tb_diffs = compute_title_block_diffs(tb_a, tb_b)
    bom_diffs = compute_bom_diffs(bom_a, bom_b)
    ann_diffs = compute_annotation_diffs(anns_a, anns_b)

    return {
        "title_block_diffs": tb_diffs,
        "bom_diffs": bom_diffs,
        "annotation_diffs": ann_diffs,
        "total_metadata_changes": len(tb_diffs) + len(bom_diffs) + len(ann_diffs),
    }
