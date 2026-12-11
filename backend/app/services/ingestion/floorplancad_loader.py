
"""FloorPlanCAD subset loader supporting local_subset and Hugging Face / FiftyOne."""

from __future__ import annotations

import json
import logging
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT
from app.core.seed import seed_annotation_classes
from app.core.storage import ensure_storage_directories
from app.models.drawing import AnnotationClass, Drawing, DrawingObject, DrawingSample
from app.services.extraction.annotation_parser import parse_ground_truth_detections
from app.services.image_processing.io import read_image_metadata

logger = logging.getLogger(__name__)

DEFAULT_LOCAL_SUBSET_DIR = REPO_ROOT / "sample_data" / "floorplancad_subset"


@dataclass(slots=True)
class IngestionResult:
    """Summary of a FloorPlanCAD subset ingestion run."""

    ingested_count: int = 0
    skipped_count: int = 0
    warnings: list[str] = field(default_factory=list)
    sample_ids: list[str] = field(default_factory=list)


def _get_class_id_map(db: Session) -> dict[str, int]:
    """Ensure canonical 30 classes exist and return name -> id mapping."""
    rows = db.scalars(select(AnnotationClass)).all()
    if len(rows) < 30:
        seed_annotation_classes(db)
        rows = db.scalars(select(AnnotationClass)).all()
    return {row.name: row.id for row in rows}


def _persist_sample(
    db: Session,
    *,
    sample_id: str,
    image_path: Path,
    detections: list[dict[str, Any]] | None,
    dataset_name: str,
    split: str,
    source_metadata: dict[str, Any],
    storage_root: Path,
    class_id_by_name: dict[str, int],
    result: IngestionResult,
) -> None:
    """Validate one FloorPlanCAD sample, copy its image, and persist DB records."""

    # Check whether this sample already exists in the database.
    existing = db.scalar(
        select(DrawingSample).where(DrawingSample.sample_id == sample_id)
    )

    if existing is not None:
        existing_drawing = db.get(Drawing, existing.drawing_id)

        if existing_drawing is None:
            result.skipped_count += 1
            msg = (
                f"Sample '{sample_id}' exists, but its drawing record "
                "could not be found. Skipping."
            )
            result.warnings.append(msg)
            logger.warning(msg)
            return

        # Resolve the existing image path from the database.
        existing_file = storage_root / existing_drawing.file_path

        # If the image exists, this sample is already fully ingested.
        if existing_file.is_file():
            result.skipped_count += 1
            msg = f"Sample '{sample_id}' already exists with image; skipping."
            result.warnings.append(msg)
            logger.info(msg)
            return

        # The database record exists, but its image is missing.
        # Restore the image without recreating the drawing or annotations.
        try:
            meta = read_image_metadata(image_path)

            existing_file.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(image_path, existing_file)

            existing_drawing.mime_type = meta.mime_type
            existing_drawing.width = meta.width
            existing_drawing.height = meta.height
            existing_drawing.channels = meta.channels

            db.commit()

            result.ingested_count += 1
            result.sample_ids.append(sample_id)

            msg = f"Restored missing image for sample '{sample_id}'."
            result.warnings.append(msg)
            logger.info(msg)
            return

        except (ValueError, OSError) as exc:
            db.rollback()
            result.skipped_count += 1
            msg = f"Could not restore image for sample '{sample_id}': {exc}"
            result.warnings.append(msg)
            logger.warning(msg)
            return

    # New sample: validate and persist its image and database records.
    try:
        meta = read_image_metadata(image_path)
    except (ValueError, OSError) as exc:
        result.skipped_count += 1
        msg = (
            f"Skipping sample '{sample_id}' due to invalid/missing "
            f"image '{image_path}': {exc}"
        )
        result.warnings.append(msg)
        logger.warning(msg)
        return

    paths = ensure_storage_directories(storage_root)

    ext = image_path.suffix.lower() if image_path.suffix else ".png"
    if ext not in {".png", ".jpg", ".jpeg"}:
        ext = ".png" if meta.mime_type == "image/png" else ".jpg"

    dest_filename = f"{sample_id}{ext}"
    dest_path = paths.originals / dest_filename

    shutil.copy2(image_path, dest_path)

    parse_res = parse_ground_truth_detections(
        sample_id=sample_id,
        detections=detections,
        image_width=meta.width,
        image_height=meta.height,
    )
    result.warnings.extend(parse_res.warnings)

    drawing = Drawing(
        filename=image_path.name,
        source_type="floorplancad",
        file_path=f"originals/{dest_filename}",
        mime_type=meta.mime_type,
        width=meta.width,
        height=meta.height,
        channels=meta.channels,
        has_ground_truth=True,
        processing_status="completed",
    )

    db.add(drawing)
    db.flush()

    sample_record = DrawingSample(
        drawing_id=drawing.id,
        sample_id=sample_id,
        dataset_name=dataset_name,
        split=split,
        source_metadata=source_metadata,
    )
    db.add(sample_record)

    for ann in parse_res.parsed:
        class_id = class_id_by_name.get(ann.label)
        if class_id is None:
            continue

        db.add(
            DrawingObject(
                drawing_id=drawing.id,
                class_id=class_id,
                original_label=ann.label,
                current_label=ann.label,
                annotation_source="ground_truth",
                source_sample_id=sample_id,
                bbox_x=ann.bbox_x,
                bbox_y=ann.bbox_y,
                bbox_w=ann.bbox_w,
                bbox_h=ann.bbox_h,
                mask_data=ann.mask_data,
                confidence=None,
                is_corrected=False,
            )
        )

    db.commit()

    result.ingested_count += 1
    result.sample_ids.append(sample_id)


def _ingest_local_subset(
    db: Session,
    *,
    limit: int,
    storage_root: Path,
    subset_dir: Path,
) -> IngestionResult:
    """Load FloorPlanCAD samples from local JSON + image files."""

    result = IngestionResult()

    if not subset_dir.is_dir():
        raise FileNotFoundError(
            f"Local subset directory does not exist: {subset_dir}"
        )

    class_id_by_name = _get_class_id_map(db)
    json_files = sorted(subset_dir.glob("*.json"))[:limit]

    for json_file in json_files:
        try:
            payload = json.loads(json_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            result.skipped_count += 1
            msg = f"Skipping malformed JSON '{json_file.name}': {exc}"
            result.warnings.append(msg)
            logger.warning(msg)
            continue

        sample_id = str(payload.get("sample_id") or json_file.stem)
        image_filename = payload.get("image_filename") or f"{json_file.stem}.png"
        image_path = subset_dir / str(image_filename)

        gt = payload.get("ground_truth")
        detections = gt.get("detections") if isinstance(gt, dict) else None

        _persist_sample(
            db,
            sample_id=sample_id,
            image_path=image_path,
            detections=detections,
            dataset_name=str(
                payload.get("dataset_name") or "Voxel51/FloorPlanCAD"
            ),
            split=str(payload.get("split") or "test"),
            source_metadata={
                "source": "local_subset",
                "json_file": json_file.name,
            },
            storage_root=storage_root,
            class_id_by_name=class_id_by_name,
            result=result,
        )

    return result


def _fo_detection_to_dict(det: Any) -> dict[str, Any]:
    """Convert a FiftyOne Detection object into a parser-compatible dictionary."""

    out: dict[str, Any] = {
        "label": getattr(det, "label", None),
        "bounding_box": getattr(det, "bounding_box", None),
    }

    mask = getattr(det, "mask", None)
    if mask is not None:
        out["mask"] = mask.tolist() if hasattr(mask, "tolist") else mask

    return out


def _ingest_huggingface(
    db: Session,
    *,
    limit: int,
    storage_root: Path,
) -> IngestionResult:
    """Load FloorPlanCAD subset from Hugging Face via FiftyOne."""

    try:
        import fiftyone.utils.huggingface as fouh  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "FiftyOne is not installed in the backend environment; "
            "use source='local_subset' or install fiftyone."
        ) from exc

    dataset = fouh.load_from_hub("Voxel51/FloorPlanCAD", max_samples=limit)
    class_id_by_name = _get_class_id_map(db)
    result = IngestionResult()

    for sample in dataset:
        sample_id = str(
            getattr(sample, "id", None) or Path(sample.filepath).stem
        )
        image_path = Path(sample.filepath)

        gt_field = getattr(sample, "ground_truth", None)
        raw_dets = (
            getattr(gt_field, "detections", None)
            if gt_field is not None
            else None
        )

        detections = (
            [_fo_detection_to_dict(d) for d in raw_dets]
            if isinstance(raw_dets, list)
            else None
        )

        tags = list(getattr(sample, "tags", []) or [])

        _persist_sample(
            db,
            sample_id=sample_id,
            image_path=image_path,
            detections=detections,
            dataset_name="Voxel51/FloorPlanCAD",
            split="test",
            source_metadata={
                "source": "huggingface",
                "filepath": str(image_path),
                "tags": tags,
            },
            storage_root=storage_root,
            class_id_by_name=class_id_by_name,
            result=result,
        )

    return result


def ingest_floorplancad_subset(
    db: Session,
    *,
    source: Literal["local_subset", "huggingface"] = "local_subset",
    limit: int = 50,
    storage_root: Path,
    subset_dir: Path | None = None,
) -> IngestionResult:
    """Ingest a FloorPlanCAD subset from local_subset or Hugging Face via FiftyOne."""

    if limit <= 0:
        raise ValueError("limit must be a positive integer.")

    if source == "local_subset":
        return _ingest_local_subset(
            db,
            limit=limit,
            storage_root=storage_root,
            subset_dir=subset_dir or DEFAULT_LOCAL_SUBSET_DIR,
        )

    if source == "huggingface":
        return _ingest_huggingface(
            db,
            limit=limit,
            storage_root=storage_root,
        )

    raise ValueError(f"Unsupported ingestion source: {source}")
