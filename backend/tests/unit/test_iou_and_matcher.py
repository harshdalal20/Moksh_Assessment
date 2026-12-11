"""Unit tests for IoU math, centroid displacement, and 1-to-1 class-aware matching (T048)."""

from __future__ import annotations

import pytest

from app.services.revision_diff.iou import (
    compute_centroid_displacement_px,
    compute_iou,
)
from app.services.revision_diff.matcher import (
    RevisionObjectItem,
    match_revision_objects,
)


def test_compute_iou_identical_disjoint_partial_and_zero_area() -> None:
    box = (0.1, 0.2, 0.2, 0.2)
    assert compute_iou(box, box) == pytest.approx(1.0)
    assert compute_iou(box, (0.5, 0.5, 0.2, 0.2)) == pytest.approx(0.0)
    assert compute_iou((0.0, 0.0, 0.0, 0.2), box) == pytest.approx(0.0)

    # 50% overlap on x-axis: [0.0, 0.0, 0.2, 0.2] vs [0.1, 0.0, 0.2, 0.2]
    # Intersection = 0.1 * 0.2 = 0.02; Union = 0.04 + 0.04 - 0.02 = 0.06 => 1/3
    assert compute_iou((0.0, 0.0, 0.2, 0.2), (0.1, 0.0, 0.2, 0.2)) == pytest.approx(
        1.0 / 3.0, abs=1e-6
    )


def test_compute_centroid_displacement_px() -> None:
    # Shift by +0.03 in x and +0.04 in y on 1000x1000 => sqrt(30^2 + 40^2) = 50.0 px
    dist = compute_centroid_displacement_px(
        (0.10, 0.20, 0.10, 0.10),
        (0.13, 0.24, 0.10, 0.10),
        image_width=1000,
        image_height=1000,
    )
    assert dist == pytest.approx(50.0, abs=1e-6)


def test_matcher_classifies_added_removed_moved_and_unchanged() -> None:
    objs_a = [
        RevisionObjectItem("a_wall", "wall", (0.05, 0.05, 0.90, 0.03)),
        RevisionObjectItem("a_sofa", "sofa", (0.15, 0.25, 0.20, 0.12)),
        RevisionObjectItem("a_tv", "tv_cabinet", (0.15, 0.12, 0.18, 0.05)),
    ]
    objs_b = [
        RevisionObjectItem("b_wall", "wall", (0.05, 0.05, 0.90, 0.03)),
        RevisionObjectItem("b_sofa", "sofa", (0.19, 0.25, 0.20, 0.12)),  # moved 40px
        RevisionObjectItem("b_sink", "sink", (0.72, 0.20, 0.08, 0.08)),  # added
    ]

    results = match_revision_objects(
        objs_a,
        objs_b,
        image_width=1000,
        image_height=800,
    )

    by_type = {item.change_type: [] for item in results}
    for item in results:
        by_type.setdefault(item.change_type, []).append(item)

    assert len(by_type["unchanged"]) == 1
    assert by_type["unchanged"][0].class_name == "wall"

    assert len(by_type["moved"]) == 1
    moved = by_type["moved"][0]
    assert moved.class_name == "sofa"
    assert moved.object_a_id == "a_sofa"
    assert moved.object_b_id == "b_sofa"
    assert moved.displacement_px == pytest.approx(40.0, abs=1e-3)
    assert moved.iou_score is not None and moved.iou_score >= 0.3

    assert len(by_type["removed"]) == 1
    assert by_type["removed"][0].class_name == "tv_cabinet"

    assert len(by_type["added"]) == 1
    assert by_type["added"][0].class_name == "sink"


def test_matcher_enforces_class_awareness_and_one_to_one_assignment() -> None:
    # Different classes at identical coordinates must NOT match
    diff_class = match_revision_objects(
        [RevisionObjectItem("a1", "chair", (0.2, 0.2, 0.1, 0.1))],
        [RevisionObjectItem("b1", "sofa", (0.2, 0.2, 0.1, 0.1))],
        image_width=1000,
        image_height=1000,
    )
    types = sorted(item.change_type for item in diff_class)
    assert types == ["added", "removed"]

    # Dense same-class: 2 chairs in A, 1 chair in B overlapping both -> 1-to-1 highest IoU
    dense = match_revision_objects(
        [
            RevisionObjectItem("a_close", "chair", (0.20, 0.20, 0.10, 0.10)),
            RevisionObjectItem("a_far", "chair", (0.24, 0.20, 0.10, 0.10)),
        ],
        [
            RevisionObjectItem("b_target", "chair", (0.205, 0.20, 0.10, 0.10)),
        ],
        image_width=1000,
        image_height=1000,
    )
    matched = [d for d in dense if d.change_type in {"unchanged", "moved"}]
    removed = [d for d in dense if d.change_type == "removed"]
    assert len(matched) == 1
    assert matched[0].object_a_id == "a_close"
    assert len(removed) == 1
    assert removed[0].object_a_id == "a_far"
