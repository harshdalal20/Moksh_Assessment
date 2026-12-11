"""Pure Intersection-over-Union (IoU) and centroid displacement math."""

from __future__ import annotations

import math

BBoxNorm = tuple[float, float, float, float]


def compute_iou(box_a: BBoxNorm, box_b: BBoxNorm) -> float:
    """Compute IoU between two normalized [x, y, w, h] bounding boxes."""
    ax, ay, aw, ah = box_a
    bx, by, bw, bh = box_b
    if aw <= 0.0 or ah <= 0.0 or bw <= 0.0 or bh <= 0.0:
        return 0.0

    ax2, ay2 = ax + aw, ay + ah
    bx2, by2 = bx + bw, by + bh

    inter_x1 = max(ax, bx)
    inter_y1 = max(ay, by)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)

    inter_w = max(0.0, inter_x2 - inter_x1)
    inter_h = max(0.0, inter_y2 - inter_y1)
    inter_area = inter_w * inter_h
    if inter_area <= 0.0:
        return 0.0

    union_area = (aw * ah) + (bw * bh) - inter_area
    if union_area <= 0.0:
        return 0.0
    return float(inter_area / union_area)


def compute_centroid_displacement_px(
    box_a: BBoxNorm,
    box_b: BBoxNorm,
    image_width: int,
    image_height: int,
) -> float:
    """Compute Euclidean pixel distance between centroids of two normalized boxes."""
    if image_width <= 0 or image_height <= 0:
        raise ValueError("image_width and image_height must be positive integers.")

    ax, ay, aw, ah = box_a
    bx, by, bw, bh = box_b

    acx = (ax + aw / 2.0) * image_width
    acy = (ay + ah / 2.0) * image_height
    bcx = (bx + bw / 2.0) * image_width
    bcy = (by + bh / 2.0) * image_height

    return float(math.hypot(bcx - acx, bcy - acy))
