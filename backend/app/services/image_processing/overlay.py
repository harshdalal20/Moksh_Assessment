"""Color-coded difference overlay PNG rendering for revision comparison."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

COLOR_BY_CHANGE_TYPE: dict[str, tuple[int, int, int]] = {
    "added": (60, 180, 60),           # Green (BGR)
    "removed": (60, 60, 220),         # Red (BGR)
    "moved": (0, 165, 255),           # Amber/Orange (BGR)
    "modified_region": (210, 150, 40),  # Cyan/Blue (BGR)
}


@dataclass(frozen=True, slots=True)
class DiffOverlayBox:
    """Single diff box to render onto the composite difference overlay PNG."""

    change_type: str
    label: str
    bbox_norm: tuple[float, float, float, float]
    previous_bbox_norm: tuple[float, float, float, float] | None = None


def _norm_to_px_rect(
    bbox_norm: tuple[float, float, float, float], width: int, height: int
) -> tuple[int, int, int, int]:
    bx, by, bw, bh = bbox_norm
    x1 = max(0, min(width - 1, int(round(bx * width))))
    y1 = max(0, min(height - 1, int(round(by * height))))
    x2 = max(x1 + 1, min(width, int(round((bx + bw) * width))))
    y2 = max(y1 + 1, min(height, int(round((by + bh) * height))))
    return x1, y1, x2, y2


def render_difference_overlay(
    base_img_b: np.ndarray,
    diff_boxes: Sequence[DiffOverlayBox],
    output_path: Path | str,
) -> Path:
    """Render color-coded diff boxes onto base_img_b and save as PNG."""
    if base_img_b is None or base_img_b.size == 0:
        raise ValueError("Base image for overlay rendering must be non-empty.")

    if base_img_b.ndim == 2:
        canvas = cv2.cvtColor(base_img_b, cv2.COLOR_GRAY2BGR)
    elif base_img_b.shape[2] == 4:
        canvas = cv2.cvtColor(base_img_b, cv2.COLOR_BGRA2BGR)
    else:
        canvas = base_img_b.copy()

    height, width = canvas.shape[:2]
    fill_layer = canvas.copy()

    for item in diff_boxes:
        color = COLOR_BY_CHANGE_TYPE.get(item.change_type, (180, 180, 180))
        x1, y1, x2, y2 = _norm_to_px_rect(item.bbox_norm, width, height)
        cv2.rectangle(fill_layer, (x1, y1), (x2, y2), color, -1)

    blended = cv2.addWeighted(fill_layer, 0.25, canvas, 0.75, 0.0)

    for item in diff_boxes:
        color = COLOR_BY_CHANGE_TYPE.get(item.change_type, (180, 180, 180))
        x1, y1, x2, y2 = _norm_to_px_rect(item.bbox_norm, width, height)

        if item.previous_bbox_norm is not None:
            px1, py1, px2, py2 = _norm_to_px_rect(
                item.previous_bbox_norm, width, height
            )
            cv2.rectangle(blended, (px1, py1), (px2, py2), color, 1)
            old_center = ((px1 + px2) // 2, (py1 + py2) // 2)
            new_center = ((x1 + x2) // 2, (y1 + y2) // 2)
            cv2.arrowedLine(
                blended, old_center, new_center, color, 2, tipLength=0.25
            )

        thickness = 2 if item.change_type != "modified_region" else 1
        cv2.rectangle(blended, (x1, y1), (x2, y2), color, thickness)

        tag = f"{item.change_type}: {item.label}"
        text_y = max(14, y1 - 4)
        cv2.putText(
            blended,
            tag,
            (x1, text_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.42,
            color,
            1,
            cv2.LINE_AA,
        )

    dest = Path(output_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(dest), blended):
        raise RuntimeError(f"Failed to write difference overlay PNG to {dest}")
    return dest
