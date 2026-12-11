"""Class-aware greedy 1-to-1 object matcher for synthetic revision comparison."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.services.revision_diff.iou import (
    BBoxNorm,
    compute_centroid_displacement_px,
    compute_iou,
)

ChangeType = Literal["added", "removed", "moved", "unchanged"]


@dataclass(frozen=True, slots=True)
class RevisionObjectItem:
    """Lightweight representation of an object in Revision A or Revision B."""

    object_id: str | None
    class_name: str
    bbox: BBoxNorm


@dataclass(frozen=True, slots=True)
class MatchedDiffItem:
    """Classified object-level comparison result."""

    change_type: ChangeType
    class_name: str
    object_a_id: str | None
    object_b_id: str | None
    bbox_a: BBoxNorm | None
    bbox_b: BBoxNorm | None
    iou_score: float | None
    displacement_px: float | None


def match_revision_objects(
    objects_a: Sequence[RevisionObjectItem],
    objects_b: Sequence[RevisionObjectItem],
    image_width: int,
    image_height: int,
    iou_match_threshold: float = 0.30,
    iou_unchanged_threshold: float = 0.85,
    move_threshold_px: float = 10.0,
) -> list[MatchedDiffItem]:
    """Perform deterministic 1-to-1 class-aware matching between Revision A and B."""
    by_class_a: dict[str, list[RevisionObjectItem]] = defaultdict(list)
    by_class_b: dict[str, list[RevisionObjectItem]] = defaultdict(list)

    for obj in objects_a:
        by_class_a[obj.class_name].append(obj)
    for obj in objects_b:
        by_class_b[obj.class_name].append(obj)

    all_classes = sorted(set(by_class_a.keys()) | set(by_class_b.keys()))
    results: list[MatchedDiffItem] = []

    for cls_name in all_classes:
        list_a = by_class_a.get(cls_name, [])
        list_b = by_class_b.get(cls_name, [])

        candidates: list[tuple[float, float, int, int]] = []
        for idx_a, obj_a in enumerate(list_a):
            for idx_b, obj_b in enumerate(list_b):
                iou = compute_iou(obj_a.bbox, obj_b.bbox)
                if iou >= iou_match_threshold:
                    disp = compute_centroid_displacement_px(
                        obj_a.bbox, obj_b.bbox, image_width, image_height
                    )
                    # Sort by descending IoU, then ascending displacement
                    candidates.append((iou, -disp, idx_a, idx_b))

        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)

        matched_a: set[int] = set()
        matched_b: set[int] = set()

        for iou, neg_disp, idx_a, idx_b in candidates:
            if idx_a in matched_a or idx_b in matched_b:
                continue
            matched_a.add(idx_a)
            matched_b.add(idx_b)
            disp = -neg_disp
            obj_a = list_a[idx_a]
            obj_b = list_b[idx_b]

            change_type: ChangeType = (
                "unchanged"
                if iou >= iou_unchanged_threshold and disp <= move_threshold_px
                else "moved"
            )
            results.append(
                MatchedDiffItem(
                    change_type=change_type,
                    class_name=cls_name,
                    object_a_id=obj_a.object_id,
                    object_b_id=obj_b.object_id,
                    bbox_a=obj_a.bbox,
                    bbox_b=obj_b.bbox,
                    iou_score=round(iou, 6),
                    displacement_px=round(disp, 3),
                )
            )

        for idx_a, obj_a in enumerate(list_a):
            if idx_a not in matched_a:
                results.append(
                    MatchedDiffItem(
                        change_type="removed",
                        class_name=cls_name,
                        object_a_id=obj_a.object_id,
                        object_b_id=None,
                        bbox_a=obj_a.bbox,
                        bbox_b=None,
                        iou_score=None,
                        displacement_px=None,
                    )
                )

        for idx_b, obj_b in enumerate(list_b):
            if idx_b not in matched_b:
                results.append(
                    MatchedDiffItem(
                        change_type="added",
                        class_name=cls_name,
                        object_a_id=None,
                        object_b_id=obj_b.object_id,
                        bbox_a=None,
                        bbox_b=obj_b.bbox,
                        iou_score=None,
                        displacement_px=None,
                    )
                )

    return results
