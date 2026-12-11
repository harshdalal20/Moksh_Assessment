"""Unit tests for FloorPlanCAD 30-class ground_truth annotation parsing (T023)."""

from __future__ import annotations

from app.core.classes import FLOORPLANCAD_CLASS_NAMES
from app.services.extraction.annotation_parser import (
    ParsedAnnotation,
    parse_ground_truth_detections,
)


def test_parse_all_30_canonical_classes_as_ground_truth() -> None:
    detections = [
        {"label": name, "bounding_box": [0.1, 0.2, 0.25, 0.15]}
        for name in sorted(FLOORPLANCAD_CLASS_NAMES)
    ]

    result = parse_ground_truth_detections(
        sample_id="fp_sample_001",
        detections=detections,
        image_width=1000,
        image_height=1000,
    )

    assert len(result.parsed) == 30
    assert result.skipped_count == 0
    assert result.warnings == []

    parsed_labels = {item.label for item in result.parsed}
    assert parsed_labels == FLOORPLANCAD_CLASS_NAMES
    assert "wall" in parsed_labels
    assert "parking" in parsed_labels

    first = result.parsed[0]
    assert isinstance(first, ParsedAnnotation)
    assert first.annotation_source == "ground_truth"
    assert first.source_sample_id == "fp_sample_001"
    assert first.confidence is None
    assert first.pixel_bbox.x == 100
    assert first.pixel_bbox.y == 200
    assert first.pixel_bbox.width == 250
    assert first.pixel_bbox.height == 150


def test_parse_handles_missing_and_present_masks_gracefully() -> None:
    detections = [
        {
            "label": "single_door",
            "bounding_box": [0.2, 0.3, 0.1, 0.1],
        },
        {
            "label": "wall",
            "bounding_box": [0.0, 0.0, 0.5, 0.05],
            "mask": {"polygons": [[[0, 0], [500, 0], [500, 50], [0, 50]]]},
        },
    ]

    result = parse_ground_truth_detections(
        sample_id="fp_sample_002",
        detections=detections,
        image_width=1000,
        image_height=1000,
    )

    assert len(result.parsed) == 2
    assert result.skipped_count == 0
    assert result.parsed[0].mask_data is None
    assert result.parsed[1].mask_data == {
        "polygons": [[[0, 0], [500, 0], [500, 50], [0, 50]]]
    }


def test_parse_skips_invalid_detections_without_crashing() -> None:
    detections = [
        {"label": "unknown_widget", "bounding_box": [0.1, 0.1, 0.2, 0.2]},
        {"label": "sofa", "bounding_box": [0.1, 0.1]},  # malformed bbox
        {"label": "chair", "bounding_box": [0.5, 0.5, 0.0, 0.2]},  # zero-area bbox
        {"label": "toilet", "bounding_box": [-0.05, 0.2, 0.25, 0.3]},  # valid after clamp
    ]

    result = parse_ground_truth_detections(
        sample_id="fp_sample_003",
        detections=detections,
        image_width=800,
        image_height=600,
    )

    assert len(result.parsed) == 1
    assert result.parsed[0].label == "toilet"
    assert result.parsed[0].bbox_x == 0.0
    assert result.skipped_count == 3
    assert len(result.warnings) == 3


def test_parse_handles_none_or_empty_detections() -> None:
    result_empty = parse_ground_truth_detections(
        sample_id="fp_sample_empty",
        detections=[],
        image_width=512,
        image_height=512,
    )
    assert result_empty.parsed == []
    assert result_empty.skipped_count == 0

    result_none = parse_ground_truth_detections(
        sample_id="fp_sample_none",
        detections=None,  # type: ignore[arg-type]
        image_width=512,
        image_height=512,
    )
    assert result_none.parsed == []
    assert result_none.skipped_count == 0
    assert len(result_none.warnings) == 1
