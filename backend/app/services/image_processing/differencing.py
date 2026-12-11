"""OpenCV pixel-level differencing as a supporting signal for revision comparison."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class PixelDiffRegion:
    """Normalized bounding box of a pixel-level changed region."""

    bbox_norm: tuple[float, float, float, float]
    area_px: int


def _to_gray_uint8(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return img
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def compute_pixel_diff_regions(
    img_a: np.ndarray,
    img_b: np.ndarray,
    threshold: int = 25,
    min_area_px: int = 100,
) -> list[PixelDiffRegion]:
    """Compute significant pixel difference regions via cv2.absdiff + contours."""
    if img_a is None or img_a.size == 0 or img_b is None or img_b.size == 0:
        raise ValueError("Both images must be non-empty for pixel differencing.")

    h, w = img_a.shape[:2]
    gray_a = _to_gray_uint8(img_a)
    gray_b = _to_gray_uint8(img_b)
    if gray_b.shape != gray_a.shape:
        gray_b = cv2.resize(gray_b, (w, h), interpolation=cv2.INTER_AREA)

    diff = cv2.absdiff(gray_a, gray_b)
    _, binary = cv2.threshold(diff, threshold, 255, cv2.THRESH_BINARY)
    kernel = np.ones((3, 3), dtype=np.uint8)
    dilated = cv2.dilate(binary, kernel, iterations=1)

    contours, _ = cv2.findContours(
        dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    regions: list[PixelDiffRegion] = []
    for contour in contours:
        x, y, bw, bh = cv2.boundingRect(contour)
        area = bw * bh
        if area < min_area_px:
            continue
        regions.append(
            PixelDiffRegion(
                bbox_norm=(
                    round(x / w, 6),
                    round(y / h, 6),
                    round(bw / w, 6),
                    round(bh / h, 6),
                ),
                area_px=int(area),
            )
        )

    regions.sort(key=lambda r: r.area_px, reverse=True)
    return regions
