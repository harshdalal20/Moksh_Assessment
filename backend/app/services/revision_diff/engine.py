"""Orchestrator for synthetic Revision A vs. Revision B comparison."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import REPO_ROOT
from app.core.errors import NotFoundError, ValidationAppError
from app.core.storage import ensure_storage_directories, resolve_drawing_file_path
from app.models.drawing import DrawingObject
from app.models.revision import Revision, RevisionComparisonMetadata, RevisionDiff
from app.services.image_processing.alignment import align_revision_images
from app.services.image_processing.differencing import compute_pixel_diff_regions
from app.services.image_processing.io import load_image_bgr
from app.services.image_processing.overlay import (
    DiffOverlayBox,
    render_difference_overlay,
)
from app.services.revision_diff.iou import BBoxNorm, compute_iou
from app.services.revision_diff.matcher import (
    MatchedDiffItem,
    RevisionObjectItem,
    match_revision_objects,
)
from app.services.revision_diff.metadata_diff import compute_metadata_and_bom_diffs


@dataclass(frozen=True, slots=True)
class RevisionComparisonResult:
    """Structured output returned by RevisionDiffEngine.compare_revisions."""

    comparison_id: UUID
    revision_a_id: UUID
    revision_b_id: UUID
    pair_key: str
    is_synthetic: bool
    added_count: int
    removed_count: int
    moved_count: int
    modified_region_count: int
    overlay_path: str
    was_aligned: bool
    diffs: list[RevisionDiff]
    created_at: datetime
    metadata_diffs: dict[str, Any] = field(default_factory=dict)


def _load_revision_objects(db: Session, drawing_id: UUID) -> list[RevisionObjectItem]:
    rows = db.scalars(
        select(DrawingObject)
        .where(DrawingObject.drawing_id == drawing_id)
        .order_by(DrawingObject.created_at.asc())
    ).all()
    return [
        RevisionObjectItem(
            object_id=str(obj.id),
            class_name=obj.current_label,
            bbox=(obj.bbox_x, obj.bbox_y, obj.bbox_w, obj.bbox_h),
        )
        for obj in rows
    ]


def _region_overlaps_semantic_diffs(
    region_bbox: BBoxNorm,
    semantic_boxes: list[BBoxNorm],
    overlap_threshold: float = 0.15,
) -> bool:
    for sem_box in semantic_boxes:
        if compute_iou(region_bbox, sem_box) >= overlap_threshold:
            return True
    return False


class RevisionDiffEngine:
    """Coordinates image alignment, class-aware IoU matching, pixel diffing, and overlay persistence.

    Cites data-model.md constraints:
    - revisions.is_synthetic (synthetic Revision A / B comparison provenance)
    - revision_diffs.change_type IN ('added', 'removed', 'moved', 'modified_region')
    """

    def compare_revisions(
        self,
        db: Session,
        revision_a_id: UUID,
        revision_b_id: UUID,
        storage_root: Path,
        iou_match_threshold: float = 0.30,
        iou_unchanged_threshold: float = 0.85,
        move_threshold_px: float = 10.0,
    ) -> RevisionComparisonResult:
        """Compare synthetic Revision A and Revision B, persist revision_diffs, and save overlay."""
        rev_a = db.scalar(
            select(Revision)
            .options(joinedload(Revision.drawing))
            .where(Revision.id == revision_a_id)
        )
        if rev_a is None:
            raise NotFoundError(
                f"Revision '{revision_a_id}' was not found.",
                code="REVISION_NOT_FOUND",
            )

        rev_b = db.scalar(
            select(Revision)
            .options(joinedload(Revision.drawing))
            .where(Revision.id == revision_b_id)
        )
        if rev_b is None:
            raise NotFoundError(
                f"Revision '{revision_b_id}' was not found.",
                code="REVISION_NOT_FOUND",
            )

        storage_paths = ensure_storage_directories(storage_root)
        path_a = resolve_drawing_file_path(
            rev_a.drawing.file_path, storage_paths.root, REPO_ROOT
        ) or (storage_paths.root / rev_a.drawing.file_path).resolve()
        path_b = resolve_drawing_file_path(
            rev_b.drawing.file_path, storage_paths.root, REPO_ROOT
        ) or (storage_paths.root / rev_b.drawing.file_path).resolve()

        try:
            img_a = load_image_bgr(path_a)
            img_b = load_image_bgr(path_b)
            alignment = align_revision_images(img_a, img_b)
        except ValueError as exc:
            raise ValidationAppError(
                str(exc), code="INCOMPATIBLE_REVISION_IMAGES"
            ) from exc

        image_h, image_w = img_a.shape[:2]
        objects_a = _load_revision_objects(db, rev_a.drawing_id)
        objects_b = _load_revision_objects(db, rev_b.drawing_id)

        matched_items: list[MatchedDiffItem] = match_revision_objects(
            objects_a=objects_a,
            objects_b=objects_b,
            image_width=image_w,
            image_height=image_h,
            iou_match_threshold=iou_match_threshold,
            iou_unchanged_threshold=iou_unchanged_threshold,
            move_threshold_px=move_threshold_px,
        )

        semantic_diffs = [
            item
            for item in matched_items
            if item.change_type in {"added", "removed", "moved"}
        ]

        semantic_boxes: list[BBoxNorm] = []
        for item in semantic_diffs:
            if item.bbox_a is not None:
                semantic_boxes.append(item.bbox_a)
            if item.bbox_b is not None:
                semantic_boxes.append(item.bbox_b)

        pixel_regions = compute_pixel_diff_regions(img_a, alignment.aligned_b)
        supporting_regions = [
            reg
            for reg in pixel_regions
            if not _region_overlaps_semantic_diffs(reg.bbox_norm, semantic_boxes)
        ]

        comparison_id = uuid4()
        overlay_rel_path = f"overlays/{comparison_id}.png"
        overlay_abs_path = storage_paths.overlays / f"{comparison_id}.png"

        overlay_boxes: list[DiffOverlayBox] = []
        for item in semantic_diffs:
            primary_box = item.bbox_b if item.bbox_b is not None else item.bbox_a
            assert primary_box is not None
            overlay_boxes.append(
                DiffOverlayBox(
                    change_type=item.change_type,
                    label=item.class_name,
                    bbox_norm=primary_box,
                    previous_bbox_norm=(
                        item.bbox_a if item.change_type == "moved" else None
                    ),
                )
            )
        for reg in supporting_regions:
            overlay_boxes.append(
                DiffOverlayBox(
                    change_type="modified_region",
                    label="pixel_region",
                    bbox_norm=reg.bbox_norm,
                )
            )

        render_difference_overlay(alignment.aligned_b, overlay_boxes, overlay_abs_path)

        diff_rows: list[RevisionDiff] = []
        added_count = 0
        removed_count = 0
        moved_count = 0

        for item in semantic_diffs:
            primary_box = item.bbox_b if item.bbox_b is not None else item.bbox_a
            assert primary_box is not None
            if item.change_type == "added":
                added_count += 1
            elif item.change_type == "removed":
                removed_count += 1
            elif item.change_type == "moved":
                moved_count += 1

            diff_rows.append(
                RevisionDiff(
                    comparison_id=comparison_id,
                    revision_a_id=rev_a.id,
                    revision_b_id=rev_b.id,
                    change_type=item.change_type,
                    object_class=item.class_name,
                    source_object_a_id=(
                        UUID(item.object_a_id) if item.object_a_id else None
                    ),
                    source_object_b_id=(
                        UUID(item.object_b_id) if item.object_b_id else None
                    ),
                    bbox_x=primary_box[0],
                    bbox_y=primary_box[1],
                    bbox_w=primary_box[2],
                    bbox_h=primary_box[3],
                    iou_score=item.iou_score,
                    displacement_px=item.displacement_px,
                    overlay_path=overlay_rel_path,
                )
            )

        for reg in supporting_regions:
            diff_rows.append(
                RevisionDiff(
                    comparison_id=comparison_id,
                    revision_a_id=rev_a.id,
                    revision_b_id=rev_b.id,
                    change_type="modified_region",
                    object_class="pixel_region",
                    source_object_a_id=None,
                    source_object_b_id=None,
                    bbox_x=reg.bbox_norm[0],
                    bbox_y=reg.bbox_norm[1],
                    bbox_w=reg.bbox_norm[2],
                    bbox_h=reg.bbox_norm[3],
                    iou_score=None,
                    displacement_px=None,
                    overlay_path=overlay_rel_path,
                )
            )

        metadata_diffs = compute_metadata_and_bom_diffs(
            db, rev_a.drawing_id, rev_b.drawing_id
        )
        meta_row = RevisionComparisonMetadata(
            comparison_id=comparison_id,
            revision_a_id=rev_a.id,
            revision_b_id=rev_b.id,
            was_aligned=alignment.was_aligned,
            metadata_diffs=metadata_diffs,
        )
        db.add(meta_row)

        if diff_rows:
            db.add_all(diff_rows)
        db.commit()
        db.refresh(meta_row)
        for row in diff_rows:
            db.refresh(row)

        created_at = diff_rows[0].created_at if diff_rows else meta_row.created_at
        is_synthetic = bool(rev_a.is_synthetic and rev_b.is_synthetic)

        return RevisionComparisonResult(
            comparison_id=comparison_id,
            revision_a_id=rev_a.id,
            revision_b_id=rev_b.id,
            pair_key=rev_a.pair_key,
            is_synthetic=is_synthetic,
            added_count=added_count,
            removed_count=removed_count,
            moved_count=moved_count,
            modified_region_count=len(supporting_regions),
            overlay_path=overlay_rel_path,
            was_aligned=alignment.was_aligned,
            diffs=diff_rows,
            created_at=created_at,
            metadata_diffs=metadata_diffs,
        )
