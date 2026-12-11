"""Normalized [0, 1] bounding-box clamping and pixel coordinate conversion."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class PixelBBox:
    """Axis-aligned pixel bounding box relative to top-left image origin."""

    x: int
    y: int
    width: int
    height: int

    @property
    def x2(self) -> int:
        """Right-edge pixel coordinate."""
        return self.x + self.width

    @property
    def y2(self) -> int:
        """Bottom-edge pixel coordinate."""
        return self.y + self.height

    def to_dict(self) -> dict[str, int]:
        """Serialize pixel bounding box to a JSON-friendly dict."""
        return {
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
        }


def clamp_normalized_bbox(
    bbox_x: float,
    bbox_y: float,
    bbox_w: float,
    bbox_h: float,
) -> tuple[float, float, float, float]:
    """Clamp a normalized [x, y, w, h] bounding box to the [0.0, 1.0] unit square."""
    x1 = min(max(float(bbox_x), 0.0), 1.0)
    y1 = min(max(float(bbox_y), 0.0), 1.0)

    raw_w = max(float(bbox_w), 0.0)
    raw_h = max(float(bbox_h), 0.0)

    x2 = min(max(float(bbox_x) + raw_w, 0.0), 1.0)
    y2 = min(max(float(bbox_y) + raw_h, 0.0), 1.0)

    clamped_w = max(0.0, x2 - x1)
    clamped_h = max(0.0, y2 - y1)
    return (
        round(x1, 10),
        round(y1, 10),
        round(clamped_w, 10),
        round(clamped_h, 10),
    )


def normalized_to_pixel_bbox(
    bbox_x: float,
    bbox_y: float,
    bbox_w: float,
    bbox_h: float,
    image_width: int,
    image_height: int,
) -> PixelBBox:
    """Convert normalized [x, y, w, h] coordinates to clamped pixel coordinates."""
    if image_width <= 0 or image_height <= 0:
        raise ValueError(
            f"Image dimensions must be positive integers, got {image_width}x{image_height}."
        )

    cx, cy, cw, ch = clamp_normalized_bbox(bbox_x, bbox_y, bbox_w, bbox_h)

    px = int(round(cx * image_width))
    py = int(round(cy * image_height))
    px2 = int(round((cx + cw) * image_width))
    py2 = int(round((cy + ch) * image_height))

    px = min(max(px, 0), image_width)
    py = min(max(py, 0), image_height)
    px2 = min(max(px2, px), image_width)
    py2 = min(max(py2, py), image_height)

    return PixelBBox(
        x=px,
        y=py,
        width=px2 - px,
        height=py2 - py,
    )
