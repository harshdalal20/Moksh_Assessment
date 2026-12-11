"""OpenCV image alignment utilities for synthetic Revision A and Revision B pairs."""

from __future__ import annotations

from dataclasses import dataclass
import math

import cv2
import numpy as np


@dataclass(frozen=True, slots=True)
class AlignmentResult:
    """Result of aligning Revision B image to Revision A dimensions/coordinates."""

    aligned_b: np.ndarray
    shift_x: float
    shift_y: float
    was_aligned: bool


def _to_gray_float32(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        gray = img
    elif img.shape[2] == 4:
        gray = cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
    else:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Invert so dark CAD lines on white background become high-signal foreground
    return (255.0 - gray.astype(np.float32)) / 255.0


def align_revision_images(
    img_a: np.ndarray,
    img_b: np.ndarray,
    max_aspect_ratio_diff: float = 0.25,
) -> AlignmentResult:
    """Validate dimension compatibility and align img_b to img_a if resized or shifted."""
    if img_a is None or img_a.size == 0 or img_b is None or img_b.size == 0:
        raise ValueError("Both Revision A and Revision B images must be non-empty.")

    h_a, w_a = img_a.shape[:2]
    h_b, w_b = img_b.shape[:2]
    if h_a <= 0 or w_a <= 0 or h_b <= 0 or w_b <= 0:
        raise ValueError("Revision images must have positive dimensions.")

    ar_a = w_a / h_a
    ar_b = w_b / h_b
    if abs(ar_a - ar_b) / max(ar_a, ar_b) > max_aspect_ratio_diff:
        raise ValueError(
            f"Incompatible revision dimensions: {w_a}x{h_a} vs {w_b}x{h_b}."
        )

    was_aligned = False
    working_b = img_b.copy()
    if (h_b, w_b) != (h_a, w_a):
        working_b = cv2.resize(working_b, (w_a, h_a), interpolation=cv2.INTER_AREA)
        was_aligned = True

    gray_a = _to_gray_float32(img_a)
    gray_b = _to_gray_float32(working_b)

    shift_x = 0.0
    shift_y = 0.0
    if np.any(gray_a > 0) and np.any(gray_b > 0):
        (dx, dy), response = cv2.phaseCorrelate(gray_b, gray_a)
        dist = math.hypot(dx, dy)
        if response >= 0.1 and 0.5 <= dist <= 50.0:
            shift_x = float(dx)
            shift_y = float(dy)
            matrix = np.float32([[1.0, 0.0, shift_x], [0.0, 1.0, shift_y]])
            border = (255, 255, 255) if working_b.ndim == 3 else 255
            working_b = cv2.warpAffine(
                working_b,
                matrix,
                (w_a, h_a),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=border,
            )
            was_aligned = True

    return AlignmentResult(
        aligned_b=working_b,
        shift_x=shift_x,
        shift_y=shift_y,
        was_aligned=was_aligned,
    )
