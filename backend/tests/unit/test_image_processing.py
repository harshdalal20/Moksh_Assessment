"""Unit tests for OpenCV alignment, absdiff supporting signal, and overlay PNG generation (T049)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from app.services.image_processing.alignment import align_revision_images
from app.services.image_processing.differencing import compute_pixel_diff_regions
from app.services.image_processing.overlay import (
    DiffOverlayBox,
    render_difference_overlay,
)


def _blank_canvas(width: int = 400, height: int = 300) -> np.ndarray:
    return np.full((height, width, 3), 255, dtype=np.uint8)


def test_align_revision_images_handles_matching_shifted_and_incompatible() -> None:
    img_a = _blank_canvas(400, 300)
    cv2.rectangle(img_a, (60, 60), (160, 140), (30, 30, 30), -1)

    # Identical dimensions
    res_same = align_revision_images(img_a, img_a.copy())
    assert res_same.aligned_b.shape == img_a.shape

    # Slightly shifted copy (5px right, 3px down)
    m = np.float32([[1, 0, 5], [0, 1, 3]])
    shifted_b = cv2.warpAffine(
        img_a, m, (400, 300), borderValue=(255, 255, 255)
    )
    res_shifted = align_revision_images(img_a, shifted_b)
    assert res_shifted.aligned_b.shape == img_a.shape
    assert res_shifted.was_aligned is True

    # Fundamentally incompatible dimensions / aspect ratio
    incompatible = _blank_canvas(900, 200)
    with pytest.raises(ValueError):
        align_revision_images(img_a, incompatible)


def test_compute_pixel_diff_regions_detects_changed_rectangle() -> None:
    img_a = _blank_canvas(400, 300)
    img_b = _blank_canvas(400, 300)
    # Draw a new 80x60 object in B
    cv2.rectangle(img_b, (200, 100), (280, 160), (20, 40, 80), -1)

    regions = compute_pixel_diff_regions(img_a, img_b, threshold=25, min_area_px=100)
    assert len(regions) >= 1
    bx, by, bw, bh = regions[0].bbox_norm
    assert 0.45 <= bx <= 0.55
    assert 0.30 <= by <= 0.40
    assert bw > 0.15
    assert bh > 0.15


def test_render_difference_overlay_writes_valid_png(tmp_path: Path) -> None:
    img_b = _blank_canvas(400, 300)
    boxes = [
        DiffOverlayBox(
            change_type="added",
            label="sink",
            bbox_norm=(0.50, 0.30, 0.15, 0.15),
        ),
        DiffOverlayBox(
            change_type="removed",
            label="tv_cabinet",
            bbox_norm=(0.10, 0.10, 0.20, 0.10),
        ),
        DiffOverlayBox(
            change_type="moved",
            label="sofa",
            bbox_norm=(0.25, 0.55, 0.20, 0.15),
            previous_bbox_norm=(0.20, 0.55, 0.20, 0.15),
        ),
    ]
    out_file = tmp_path / "overlays" / "comp_001.png"
    saved = render_difference_overlay(img_b, boxes, out_file)

    assert saved.is_file()
    loaded = cv2.imread(str(saved), cv2.IMREAD_COLOR)
    assert loaded is not None
    assert loaded.shape == (300, 400, 3)
    # Overlay should visually differ from blank white canvas
    assert not np.array_equal(loaded, img_b)
