"""FloorPlanCAD ground_truth.detections parser with 30-class validation and coordinate mapping."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.classes import is_valid_class_name
from app.services.extraction.coordinates import (
    PixelBBox,
    clamp_normalized_bbox,
    normalized_to_pixel_bbox,
)


@dataclass(frozen=True, slots=True)
class ParsedAnnotation:
    """Single validated ground-truth annotation extracted from FloorPlanCAD."""

    label: str
    bbox_x: float
    bbox_y: float
    bbox_w: float
    bbox_h: float
    pixel_bbox: PixelBBox
    mask_data: dict[str, Any] | list[Any] | None
    source_sample_id: str
    annotation_source: Literal["ground_truth"] = "ground_truth"
    confidence: None = None


@dataclass(slots=True)
class ParseResult:
    """Result of parsing a sample's ground_truth detections."""

    parsed: list[ParsedAnnotation] = field(default_factory=list)
    skipped_count: int = 0
    warnings: list[str] = field(default_factory=list)


def _extract_mask_data(det: dict[str, Any]) -> dict[str, Any] | list[Any] | None:
    """Extract optional mask metadata/polygons if present."""
    mask = det.get("mask")
    if mask is None:
        mask = det.get("mask_data")
    if isinstance(mask, (dict, list)):
        return mask
    return None


def parse_ground_truth_detections(
    sample_id: str,
    detections: list[dict[str, Any]] | None,
    image_width: int,
    image_height: int,
) -> ParseResult:
    """Parse FloorPlanCAD ground_truth detections into validated ParsedAnnotation records.

    Invalid detections (unknown class label, malformed bounding box, or zero-area box)
    are skipped and logged in warnings without halting the batch.
    """
    result = ParseResult()
    if detections is None or not isinstance(detections, list):
        result.warnings.append(
            f"Sample '{sample_id}' has missing or non-list ground_truth.detections."
        )
        return result

    for idx, det in enumerate(detections):
        if not isinstance(det, dict):
            result.skipped_count += 1
            result.warnings.append(
                f"Sample '{sample_id}' detection[{idx}] is not a dict."
            )
            continue

        label = det.get("label")
        if not isinstance(label, str) or not is_valid_class_name(label):
            result.skipped_count += 1
            result.warnings.append(
                f"Sample '{sample_id}' detection[{idx}] has unsupported class label '{label}'."
            )
            continue

        raw_bbox = det.get("bounding_box")
        if not isinstance(raw_bbox, (list, tuple)) or len(raw_bbox) != 4:
            result.skipped_count += 1
            result.warnings.append(
                f"Sample '{sample_id}' detection[{idx}] has malformed bounding_box."
            )
            continue

        try:
            rx, ry, rw, rh = (float(v) for v in raw_bbox)
        except (TypeError, ValueError):
            result.skipped_count += 1
            result.warnings.append(
                f"Sample '{sample_id}' detection[{idx}] has non-numeric bounding_box values."
            )
            continue

        cx, cy, cw, ch = clamp_normalized_bbox(rx, ry, rw, rh)
        if cw <= 0.0 or ch <= 0.0:
            result.skipped_count += 1
            result.warnings.append(
                f"Sample '{sample_id}' detection[{idx}] ({label}) has zero-area bounding_box after clamping."
            )
            continue

        pixel_bbox = normalized_to_pixel_bbox(cx, cy, cw, ch, image_width, image_height)
        result.parsed.append(
            ParsedAnnotation(
                label=label,
                bbox_x=cx,
                bbox_y=cy,
                bbox_w=cw,
                bbox_h=ch,
                pixel_bbox=pixel_bbox,
                mask_data=_extract_mask_data(det),
                source_sample_id=sample_id,
                annotation_source="ground_truth",
                confidence=None,
            )
        )

    return result
