"""Unit tests for normalized-to-pixel coordinate conversion and [0, 1] clamping (T022)."""

from __future__ import annotations

import pytest

from app.services.extraction.coordinates import (
    PixelBBox,
    clamp_normalized_bbox,
    normalized_to_pixel_bbox,
)


def test_clamp_normalized_bbox_preserves_valid_box() -> None:
    cx, cy, cw, ch = clamp_normalized_bbox(0.1, 0.2, 0.3, 0.4)
    assert (cx, cy, cw, ch) == pytest.approx((0.1, 0.2, 0.3, 0.4))


def test_clamp_normalized_bbox_clamps_negative_origin_and_adjusts_extent() -> None:
    cx, cy, cw, ch = clamp_normalized_bbox(-0.1, -0.05, 0.3, 0.25)
    assert cx == pytest.approx(0.0)
    assert cy == pytest.approx(0.0)
    assert cw == pytest.approx(0.2)
    assert ch == pytest.approx(0.2)


def test_clamp_normalized_bbox_clamps_overflow_beyond_one() -> None:
    cx, cy, cw, ch = clamp_normalized_bbox(0.8, 0.9, 0.5, 0.3)
    assert cx == pytest.approx(0.8)
    assert cy == pytest.approx(0.9)
    assert cw == pytest.approx(0.2)
    assert ch == pytest.approx(0.1)
    assert cx + cw <= 1.0 + 1e-9
    assert cy + ch <= 1.0 + 1e-9


def test_clamp_normalized_bbox_handles_completely_out_of_bounds_or_negative_size() -> None:
    cx, cy, cw, ch = clamp_normalized_bbox(1.2, 0.5, 0.2, 0.2)
    assert cx == pytest.approx(1.0)
    assert cw == pytest.approx(0.0)
    assert 0.0 <= cy <= 1.0
    assert ch >= 0.0

    nx, ny, nw, nh = clamp_normalized_bbox(0.4, 0.4, -0.2, -0.1)
    assert (nx, ny, nw, nh) == pytest.approx((0.4, 0.4, 0.0, 0.0))


def test_normalized_to_pixel_bbox_exact_conversion() -> None:
    pixel = normalized_to_pixel_bbox(0.1, 0.25, 0.5, 0.4, image_width=1000, image_height=800)
    assert isinstance(pixel, PixelBBox)
    assert pixel.x == 100
    assert pixel.y == 200
    assert pixel.width == 500
    assert pixel.height == 320


def test_normalized_to_pixel_bbox_clamps_out_of_bounds_coordinates() -> None:
    pixel = normalized_to_pixel_bbox(-0.1, 0.8, 0.3, 0.5, image_width=1000, image_height=500)
    assert pixel.x == 0
    assert pixel.y == 400
    assert pixel.width == 200
    assert pixel.height == 100
    assert pixel.x + pixel.width <= 1000
    assert pixel.y + pixel.height <= 500


def test_normalized_to_pixel_bbox_rejects_non_positive_image_dimensions() -> None:
    with pytest.raises(ValueError):
        normalized_to_pixel_bbox(0.1, 0.1, 0.2, 0.2, image_width=0, image_height=500)
    with pytest.raises(ValueError):
        normalized_to_pixel_bbox(0.1, 0.1, 0.2, 0.2, image_width=500, image_height=-10)
