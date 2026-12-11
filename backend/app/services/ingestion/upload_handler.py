"""Multi-format drawing upload validation (PNG, JPG, PDF, SVG, DXF, STEP) and persistence."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile, status
from sqlalchemy.orm import Session

from app.core.errors import AppError, ValidationAppError
from app.core.storage import ensure_storage_directories, safe_storage_file
from app.models.drawing import Drawing
from app.models.job import ProcessingJob
from app.models.supplementary import BomItem, SupplementaryAnnotation
from app.services.extraction.ocr_extractor import _DIMENSION_PATTERN, _GDT_PATTERN
from app.services.image_processing.io import read_image_metadata
from app.services.ingestion.vector_parser import (
    ParsedDocumentSheet,
    parse_multiformat_document,
)
from app.workers.job_runner import create_job, mark_completed, mark_processing

ALLOWED_IMAGE_EXTENSIONS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg"})
ALLOWED_VECTOR_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".svg", ".dxf", ".step", ".stp"}
)
ALLOWED_EXTENSIONS: frozenset[str] = ALLOWED_IMAGE_EXTENSIONS | ALLOWED_VECTOR_EXTENSIONS
ALLOWED_UPLOAD_MIMES: frozenset[str] = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/jpg",
        "application/pdf",
        "image/svg+xml",
        "application/dxf",
        "image/vnd.dxf",
        "application/step",
        "application/sla",
        "text/plain",
        "application/octet-stream",
    }
)
MAX_UPLOAD_BYTES: int = 50 * 1024 * 1024  # 50 MB


@dataclass(frozen=True, slots=True)
class UploadResult:
    """Result of validating and persisting a user-uploaded drawing or multi-sheet package."""

    drawing: Drawing
    job: ProcessingJob
    sheets: list[Drawing] = field(default_factory=list)


def _classify_programmatic_text(text: str) -> str:
    if _GDT_PATTERN.search(text):
        return "gdt"
    if _DIMENSION_PATTERN.search(text):
        return "dimension"
    return "note"


def _persist_sheet_programmatic_records(
    db: Session,
    drawing: Drawing,
    sheet: ParsedDocumentSheet,
) -> None:
    """Persist programmatic vector annotations and hierarchical BOM items extracted from CAD/PDF."""
    for te in sheet.text_elements:
        db.add(
            SupplementaryAnnotation(
                drawing_id=drawing.id,
                annotation_type=_classify_programmatic_text(te.text),
                text=te.text,
                bbox_x=te.bbox_x,
                bbox_y=te.bbox_y,
                bbox_w=te.bbox_w,
                bbox_h=te.bbox_h,
                sheet_number=sheet.sheet_number,
                rotation_deg=te.rotation_deg,
            )
        )

    item_id_by_num: dict[int, object] = {}
    for node in sheet.bom_nodes:
        parent_uuid = (
            item_id_by_num.get(node.parent_item_number)
            if node.parent_item_number is not None
            else None
        )
        bom_row = BomItem(
            drawing_id=drawing.id,
            parent_item_id=parent_uuid,
            assembly_level=node.assembly_level,
            item_number=node.item_number,
            part_number=node.part_number,
            description=node.description,
            quantity=node.quantity,
            material=node.material,
            sheet_number=sheet.sheet_number,
        )
        db.add(bom_row)
        db.flush()
        item_id_by_num[node.item_number] = bom_row.id


async def handle_drawing_upload(
    db: Session,
    upload_file: UploadFile,
    storage_root: Path,
) -> UploadResult:
    """Validate and persist an uploaded PNG, JPG, PDF, SVG, DXF, or STEP drawing."""
    raw_name = upload_file.filename or ""
    clean_name = Path(raw_name).name
    if not clean_name:
        raise ValidationAppError(
            "Uploaded file must have a valid filename.",
            code="INVALID_FILENAME",
        )

    ext = Path(clean_name).suffix.lower()
    content_type = (upload_file.content_type or "").lower().split(";")[0].strip()

    if ext not in ALLOWED_EXTENSIONS or (
        content_type and content_type not in ALLOWED_UPLOAD_MIMES
    ):
        raise AppError(
            f"Unsupported file type '{content_type or ext}'. Supported formats: PNG, JPG, PDF, SVG, DXF, STEP.",
            code="UNSUPPORTED_MEDIA_TYPE",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )

    raw_bytes = await upload_file.read()
    if not raw_bytes:
        raise ValidationAppError(
            "Uploaded drawing file is empty.",
            code="EMPTY_FILE",
        )

    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise AppError(
            f"Uploaded file exceeds maximum size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
            code="PAYLOAD_TOO_LARGE",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )

    storage_paths = ensure_storage_directories(storage_root)

    if ext in ALLOWED_IMAGE_EXTENSIONS:
        try:
            meta = read_image_metadata(raw_bytes)
        except ValueError as exc:
            raise ValidationAppError(str(exc), code="INVALID_IMAGE") from exc

        stored_filename = f"{uuid4().hex}_{clean_name}"
        dest_path = safe_storage_file(storage_paths.originals, stored_filename)
        dest_path.write_bytes(raw_bytes)
        relative_path = f"originals/{dest_path.name}"

        drawing = Drawing(
            filename=clean_name,
            source_type="user_upload",
            source_format="jpeg" if ext in {".jpg", ".jpeg"} else "png",
            file_path=relative_path,
            original_file_path=relative_path,
            mime_type=meta.mime_type,
            width=meta.width,
            height=meta.height,
            channels=meta.channels,
            sheet_number=1,
            total_sheets=1,
            has_ground_truth=False,
            processing_status="completed",
        )
        db.add(drawing)
        db.commit()
        db.refresh(drawing)

        job = create_job(
            db,
            job_type="drawing_upload",
            target_id=drawing.id,
            initial_message=f"Received upload '{clean_name}' ({len(raw_bytes)} bytes).",
        )
        mark_processing(db, job.id, "Validated PNG/JPG header and extracted dimensions.")
        job = mark_completed(
            db,
            job.id,
            f"Saved original drawing ({meta.width}x{meta.height}, {meta.channels}ch) to {relative_path}.",
        )
        return UploadResult(drawing=drawing, job=job, sheets=[drawing])

    # Multi-format PDF / Vector CAD (SVG, DXF) / 3D STEP path
    try:
        sheets = parse_multiformat_document(raw_bytes, ext=ext, filename=clean_name)
    except ValueError as exc:
        raise ValidationAppError(str(exc), code="INVALID_CAD_DOCUMENT") from exc

    batch_prefix = uuid4().hex
    raw_stored_name = f"{batch_prefix}_{clean_name}"
    raw_dest = safe_storage_file(storage_paths.originals, raw_stored_name)
    raw_dest.write_bytes(raw_bytes)
    original_rel_path = f"originals/{raw_dest.name}"

    created_sheets: list[Drawing] = []
    parent_id = None

    for sheet in sheets:
        sheet_png_name = f"{batch_prefix}_sheet_{sheet.sheet_number}.png"
        sheet_png_path = safe_storage_file(storage_paths.processed, sheet_png_name)
        sheet_png_path.write_bytes(sheet.rendered_png_bytes)
        preview_rel_path = f"processed/{sheet_png_path.name}"

        sheet_filename = (
            clean_name
            if sheet.total_sheets == 1
            else f"{Path(clean_name).stem} (Sheet {sheet.sheet_number}/{sheet.total_sheets})"
        )
        drawing = Drawing(
            filename=sheet_filename,
            source_type="user_upload",
            source_format=sheet.source_format,
            file_path=preview_rel_path,
            original_file_path=original_rel_path,
            mime_type="image/png",
            width=sheet.width,
            height=sheet.height,
            channels=sheet.channels,
            parent_drawing_id=parent_id,
            sheet_number=sheet.sheet_number,
            total_sheets=sheet.total_sheets,
            vector_metadata=sheet.vector_metadata,
            has_ground_truth=False,
            processing_status="completed",
        )
        db.add(drawing)
        db.flush()
        if parent_id is None:
            parent_id = drawing.id

        _persist_sheet_programmatic_records(db, drawing, sheet)
        created_sheets.append(drawing)

    db.commit()
    for sheet_drawing in created_sheets:
        db.refresh(sheet_drawing)

    primary = created_sheets[0]
    job = create_job(
        db,
        job_type="drawing_upload",
        target_id=primary.id,
        initial_message=(
            f"Received {primary.source_format.upper()} upload '{clean_name}' "
            f"({len(created_sheets)} sheet(s))."
        ),
    )
    mark_processing(
        db,
        job.id,
        f"Parsed {primary.source_format.upper()} vector/CAD geometry and rendered {len(created_sheets)} high-DPI sheet(s).",
    )
    job = mark_completed(
        db,
        job.id,
        f"Saved original '{original_rel_path}' and {len(created_sheets)} sheet preview(s).",
    )

    return UploadResult(drawing=primary, job=job, sheets=created_sheets)
