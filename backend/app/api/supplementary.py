"""Isolated supplementary engineering drawing loader and endpoints (never FloorPlanCAD)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings, get_settings
from app.core.database import get_db
from app.core.errors import NotFoundError, ValidationAppError
from app.core.storage import ensure_storage_directories, resolve_drawing_file_path
from app.models.drawing import Drawing
from app.models.revision import Correction
from app.models.supplementary import BomItem, SupplementaryAnnotation, TitleBlock
from app.schemas.common import ProcessingJobSchema
from app.schemas.drawing import DrawingDetail
from app.schemas.supplementary import (
    BomItemSchema,
    BomItemUpdateRequest,
    SupplementaryAnnotationSchema,
    SupplementaryAnnotationUpdateRequest,
    SupplementaryDrawingDetailResponse,
    SupplementaryDrawingListResponse,
    SupplementaryDrawingSummary,
    TitleBlockSchema,
    TitleBlockUpdateRequest,
)
from app.services.ai.drawing_ai import extract_engineering_fields_with_gemini
from app.services.extraction.hybrid_extractor import (
    run_hybrid_extraction,
    run_hybrid_extraction_job,
)
from app.services.extraction.ocr_extractor import extract_engineering_fields_with_ocr
from app.services.image_processing.io import read_image_metadata
from app.workers.job_runner import create_job

router = APIRouter(prefix="/supplementary", tags=["supplementary"])

SUPPLEMENTARY_ATTRIBUTION = "Supplementary Sample — Not from FloorPlanCAD"
DEFAULT_SUPPLEMENTARY_DIR = REPO_ROOT / "sample_data" / "supplementary_drawings"


def load_supplementary_samples(
    db: Session,
    storage_root: Path,
    sample_dir: Path | None = None,
) -> list[Drawing]:
    """Load isolated supplementary engineering drawing samples from sample_data/."""
    target_dir = sample_dir or DEFAULT_SUPPLEMENTARY_DIR
    if not target_dir.is_dir():
        return []

    storage_paths = ensure_storage_directories(storage_root)
    loaded: list[Drawing] = []

    for json_path in sorted(target_dir.glob("*.json")):
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        image_filename = payload.get("image_filename")
        if not image_filename:
            continue

        existing = db.scalar(
            select(Drawing).where(
                Drawing.source_type == "supplementary",
                Drawing.filename == image_filename,
            )
        )
        if existing is not None:
            loaded.append(existing)
            continue

        src_image = target_dir / image_filename
        if not src_image.is_file():
            continue

        meta = read_image_metadata(src_image)
        dest_image = storage_paths.originals / image_filename
        shutil.copy2(src_image, dest_image)

        drawing = Drawing(
            filename=image_filename,
            source_type="supplementary",
            file_path=f"originals/{image_filename}",
            mime_type=meta.mime_type,
            width=meta.width,
            height=meta.height,
            channels=meta.channels,
            has_ground_truth=False,
            processing_status="completed",
        )
        db.add(drawing)
        db.flush()

        tb = payload.get("title_block")
        if isinstance(tb, dict):
            db.add(
                TitleBlock(
                    drawing_id=drawing.id,
                    drawing_number=str(tb.get("drawing_number", "")),
                    title=str(tb.get("title", "")),
                    revision=str(tb.get("revision", "A")),
                    author=tb.get("author"),
                    date=tb.get("date"),
                    scale=tb.get("scale"),
                    units=tb.get("units"),
                )
            )

        for item in payload.get("bom_items", []):
            db.add(
                BomItem(
                    drawing_id=drawing.id,
                    item_number=int(item["item_number"]),
                    part_number=str(item["part_number"]),
                    description=str(item["description"]),
                    quantity=int(item["quantity"]),
                    material=item.get("material"),
                )
            )

        for ann in payload.get("annotations", []):
            bx, by, bw, bh = ann["bbox"]
            db.add(
                SupplementaryAnnotation(
                    drawing_id=drawing.id,
                    annotation_type=str(ann["annotation_type"]),
                    text=str(ann["text"]),
                    bbox_x=float(bx),
                    bbox_y=float(by),
                    bbox_w=float(bw),
                    bbox_h=float(bh),
                )
            )

        db.commit()
        db.refresh(drawing)
        loaded.append(drawing)

    return loaded


@router.get("/drawings", response_model=SupplementaryDrawingListResponse)
def list_supplementary_drawings(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SupplementaryDrawingListResponse:
    """List isolated supplementary engineering drawings (never FloorPlanCAD)."""
    rows = db.scalars(
        select(Drawing)
        .where(Drawing.source_type == "supplementary")
        .order_by(Drawing.created_at.desc())
    ).all()

    if not rows:
        load_supplementary_samples(db, settings.storage_root_path)
        rows = db.scalars(
            select(Drawing)
            .where(Drawing.source_type == "supplementary")
            .order_by(Drawing.created_at.desc())
        ).all()

    items: list[SupplementaryDrawingSummary] = []
    for drawing in rows:
        tb = db.scalar(select(TitleBlock).where(TitleBlock.drawing_id == drawing.id))
        bom_count = int(
            db.scalar(
                select(func.count(BomItem.id)).where(
                    BomItem.drawing_id == drawing.id
                )
            )
            or 0
        )
        ann_count = int(
            db.scalar(
                select(func.count(SupplementaryAnnotation.id)).where(
                    SupplementaryAnnotation.drawing_id == drawing.id
                )
            )
            or 0
        )
        items.append(
            SupplementaryDrawingSummary(
                id=drawing.id,
                filename=drawing.filename,
                width=drawing.width,
                height=drawing.height,
                attribution=SUPPLEMENTARY_ATTRIBUTION,
                title_block_title=tb.title if tb else None,
                drawing_number=tb.drawing_number if tb else None,
                bom_count=bom_count,
                annotation_count=ann_count,
                created_at=drawing.created_at,
            )
        )

    return SupplementaryDrawingListResponse(items=items)


def _resolve_drawing_image_path(drawing: Drawing, storage_root: Path) -> Path:
    resolved = resolve_drawing_file_path(drawing.file_path, storage_root, REPO_ROOT)
    if resolved is not None:
        return resolved
    raise NotFoundError(
        f"Image file for drawing '{drawing.id}' was not found on disk.",
        code="DRAWING_FILE_NOT_FOUND",
    )


def _build_supplementary_detail_response(
    drawing: Drawing,
    db: Session,
    *,
    extraction_method: str | None = None,
) -> SupplementaryDrawingDetailResponse:
    tb = db.scalar(select(TitleBlock).where(TitleBlock.drawing_id == drawing.id))
    bom_rows = db.scalars(
        select(BomItem)
        .where(BomItem.drawing_id == drawing.id)
        .order_by(BomItem.item_number.asc())
    ).all()
    ann_rows = db.scalars(
        select(SupplementaryAnnotation)
        .where(SupplementaryAnnotation.drawing_id == drawing.id)
        .order_by(SupplementaryAnnotation.created_at.asc())
    ).all()

    if extraction_method in {"gemini", "hybrid_gemini"}:
        attribution = f"LLM Extracted ({drawing.source_type})"
    elif extraction_method == "tesseract_ocr":
        attribution = f"Tesseract OCR Extracted ({drawing.source_type})"
    elif drawing.source_type == "supplementary":
        attribution = SUPPLEMENTARY_ATTRIBUTION
    else:
        attribution = f"Extracted ({drawing.source_type})"

    return SupplementaryDrawingDetailResponse(
        drawing=DrawingDetail.model_validate(drawing),
        attribution=attribution,
        extraction_method=extraction_method,
        title_block=TitleBlockSchema.model_validate(tb) if tb else None,
        bom_items=[BomItemSchema.model_validate(b) for b in bom_rows],
        annotations=[SupplementaryAnnotationSchema.model_validate(a) for a in ann_rows],
    )


@router.get(
    "/drawings/{drawing_id}",
    response_model=SupplementaryDrawingDetailResponse,
)
def get_supplementary_drawing_detail(
    drawing_id: UUID,
    db: Session = Depends(get_db),
) -> SupplementaryDrawingDetailResponse:
    """Return title-block, BOM, and dimension/GD&T data for a supplementary or extracted drawing."""
    drawing = db.get(Drawing, drawing_id)
    if drawing is None:
        raise NotFoundError(
            f"Supplementary drawing '{drawing_id}' was not found.",
            code="SUPPLEMENTARY_DRAWING_NOT_FOUND",
        )

    response = _build_supplementary_detail_response(drawing, db)
    has_extracted_data = bool(
        response.title_block or response.bom_items or response.annotations
    )
    if drawing.source_type != "supplementary" and not has_extracted_data:
        raise NotFoundError(
            f"Supplementary drawing '{drawing_id}' was not found.",
            code="SUPPLEMENTARY_DRAWING_NOT_FOUND",
        )
    return response


@router.post(
    "/drawings/{drawing_id}/extract",
    response_model=SupplementaryDrawingDetailResponse,
)
def extract_drawing_with_ocr(
    drawing_id: UUID,
    mode: Literal["auto", "hybrid", "gemini", "ocr"] = Query(default="auto"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SupplementaryDrawingDetailResponse:
    """Extract title block, hierarchical BOM, and GD&T annotations via hybrid or OCR pipeline."""
    drawing = db.get(Drawing, drawing_id)
    if drawing is None:
        raise NotFoundError(
            f"Drawing '{drawing_id}' was not found.",
            code="DRAWING_NOT_FOUND",
        )

    image_path = _resolve_drawing_image_path(drawing, settings.storage_root_path)

    if mode in {"auto", "hybrid"}:
        try:
            output = run_hybrid_extraction(
                db=db,
                drawing=drawing,
                image_path=image_path,
                settings=settings,
                mode=mode,
            )
        except (RuntimeError, ValueError) as exc:
            raise ValidationAppError(str(exc), code="OCR_EXTRACTION_FAILED") from exc
        return _build_supplementary_detail_response(
            drawing, db, extraction_method=output.extraction_method
        )

    if mode == "gemini":
        extraction_method = "gemini"
        extracted = extract_engineering_fields_with_gemini(
            image_path=image_path,
            filename=drawing.filename,
            settings=settings,
        )
    else:
        extraction_method = "tesseract_ocr"
        try:
            extracted = extract_engineering_fields_with_ocr(
                image_path=image_path,
                filename=drawing.filename,
            )
        except (RuntimeError, ValueError) as exc:
            raise ValidationAppError(str(exc), code="OCR_EXTRACTION_FAILED") from exc

    db.execute(delete(TitleBlock).where(TitleBlock.drawing_id == drawing.id))
    db.execute(delete(BomItem).where(BomItem.drawing_id == drawing.id))
    db.execute(
        delete(SupplementaryAnnotation).where(
            SupplementaryAnnotation.drawing_id == drawing.id
        )
    )

    if extracted.title_block is not None:
        tb = extracted.title_block
        db.add(
            TitleBlock(
                drawing_id=drawing.id,
                drawing_number=tb.drawing_number,
                title=tb.title,
                revision=tb.revision,
                author=tb.author,
                date=tb.date,
                scale=tb.scale,
                units=tb.units,
                sheet_number=drawing.sheet_number,
            )
        )

    for item in extracted.bom_items:
        db.add(
            BomItem(
                drawing_id=drawing.id,
                item_number=item.item_number,
                part_number=item.part_number,
                description=item.description,
                quantity=item.quantity,
                material=item.material,
                sheet_number=drawing.sheet_number,
            )
        )

    for ann in extracted.annotations:
        db.add(
            SupplementaryAnnotation(
                drawing_id=drawing.id,
                annotation_type=ann.annotation_type,
                text=ann.text,
                bbox_x=ann.bbox_x,
                bbox_y=ann.bbox_y,
                bbox_w=ann.bbox_w,
                bbox_h=ann.bbox_h,
                sheet_number=drawing.sheet_number,
            )
        )

    db.commit()
    return _build_supplementary_detail_response(
        drawing, db, extraction_method=extraction_method
    )


@router.post(
    "/drawings/{drawing_id}/extract-async",
    response_model=ProcessingJobSchema,
    status_code=status.HTTP_202_ACCEPTED,
)
def extract_drawing_async(
    drawing_id: UUID,
    background_tasks: BackgroundTasks,
    mode: Literal["auto", "hybrid", "gemini", "ocr"] = Query(default="auto"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ProcessingJobSchema:
    """Enqueue an asynchronous, checkpointed hybrid extraction job."""
    drawing = db.get(Drawing, drawing_id)
    if drawing is None:
        raise NotFoundError(
            f"Drawing '{drawing_id}' was not found.",
            code="DRAWING_NOT_FOUND",
        )
    _resolve_drawing_image_path(drawing, settings.storage_root_path)

    job = create_job(
        db,
        job_type="hybrid_extraction",
        target_id=drawing.id,
        initial_message=f"Queued async hybrid extraction (mode={'llm' if mode == 'gemini' else mode}) for '{drawing.filename}'.",
        total_steps=4,
        initial_checkpoints={"completed_steps": [], "data": {}, "request": {"mode": mode}},
    )
    background_tasks.add_task(
        run_hybrid_extraction_job,
        job_id=job.id,
        drawing_id=drawing.id,
        database_url=settings.database_url,
        storage_root=str(settings.storage_root_path),
        gemini_api_key=settings.gemini_api_key,
        gemini_model=settings.gemini_model,
        mode=mode,
        settings=settings,
    )
    return ProcessingJobSchema.model_validate(job)


def _record_field_correction(
    db: Session,
    *,
    drawing_id: UUID,
    entity_type: str,
    entity_id: UUID,
    original_value: dict[str, object],
    corrected_value: dict[str, object],
    user_identity: str | None,
    notes: str | None,
    default_user_identity: str,
) -> None:
    resolved_user = (
        user_identity.strip()
        if user_identity and user_identity.strip()
        else default_user_identity
    )
    db.add(
        Correction(
            object_id=None,
            entity_type=entity_type,
            entity_id=entity_id,
            drawing_id=drawing_id,
            original_value=original_value,
            corrected_value=corrected_value,
            user_identity=resolved_user,
            notes=notes,
        )
    )


@router.patch(
    "/drawings/{drawing_id}/title-block",
    response_model=TitleBlockSchema,
)
def update_title_block(
    drawing_id: UUID,
    payload: TitleBlockUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TitleBlockSchema:
    """Override Title Block fields and persist an immutable audit record."""
    tb = db.scalar(select(TitleBlock).where(TitleBlock.drawing_id == drawing_id))
    if tb is None:
        raise NotFoundError(
            f"Title block for drawing '{drawing_id}' was not found.",
            code="TITLE_BLOCK_NOT_FOUND",
        )

    updates = payload.model_dump(
        exclude_unset=True, exclude={"user_identity", "notes"}
    )
    original_vals: dict[str, object] = {}
    corrected_vals: dict[str, object] = {}
    for field_name, new_val in updates.items():
        old_val = getattr(tb, field_name)
        if old_val != new_val:
            original_vals[field_name] = old_val
            corrected_vals[field_name] = new_val
            setattr(tb, field_name, new_val)

    if corrected_vals:
        _record_field_correction(
            db,
            drawing_id=drawing_id,
            entity_type="title_block",
            entity_id=tb.id,
            original_value=original_vals,
            corrected_value=corrected_vals,
            user_identity=payload.user_identity,
            notes=payload.notes,
            default_user_identity=settings.default_user_identity,
        )
        db.commit()
        db.refresh(tb)

    return TitleBlockSchema.model_validate(tb)


@router.patch(
    "/bom-items/{bom_item_id}",
    response_model=BomItemSchema,
)
def update_bom_item(
    bom_item_id: UUID,
    payload: BomItemUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BomItemSchema:
    """Override BOM row fields and persist an immutable audit record."""
    item = db.get(BomItem, bom_item_id)
    if item is None:
        raise NotFoundError(
            f"BOM item '{bom_item_id}' was not found.",
            code="BOM_ITEM_NOT_FOUND",
        )

    updates = payload.model_dump(
        exclude_unset=True, exclude={"user_identity", "notes"}
    )
    original_vals: dict[str, object] = {}
    corrected_vals: dict[str, object] = {}
    for field_name, new_val in updates.items():
        old_val = getattr(item, field_name)
        if old_val != new_val:
            original_vals[field_name] = old_val
            corrected_vals[field_name] = new_val
            setattr(item, field_name, new_val)

    if corrected_vals:
        _record_field_correction(
            db,
            drawing_id=item.drawing_id,
            entity_type="bom_item",
            entity_id=item.id,
            original_value=original_vals,
            corrected_value=corrected_vals,
            user_identity=payload.user_identity,
            notes=payload.notes,
            default_user_identity=settings.default_user_identity,
        )
        db.commit()
        db.refresh(item)

    return BomItemSchema.model_validate(item)


@router.patch(
    "/annotations/{annotation_id}",
    response_model=SupplementaryAnnotationSchema,
)
def update_supplementary_annotation(
    annotation_id: UUID,
    payload: SupplementaryAnnotationUpdateRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SupplementaryAnnotationSchema:
    """Override a dimension/GD&T annotation and persist an immutable audit record."""
    ann = db.get(SupplementaryAnnotation, annotation_id)
    if ann is None:
        raise NotFoundError(
            f"Annotation '{annotation_id}' was not found.",
            code="ANNOTATION_NOT_FOUND",
        )

    updates = payload.model_dump(
        exclude_unset=True, exclude={"user_identity", "notes"}
    )
    original_vals: dict[str, object] = {}
    corrected_vals: dict[str, object] = {}
    for field_name, new_val in updates.items():
        old_val = getattr(ann, field_name)
        if old_val != new_val:
            original_vals[field_name] = old_val
            corrected_vals[field_name] = new_val
            setattr(ann, field_name, new_val)

    if corrected_vals:
        _record_field_correction(
            db,
            drawing_id=ann.drawing_id,
            entity_type="annotation",
            entity_id=ann.id,
            original_value=original_vals,
            corrected_value=corrected_vals,
            user_identity=payload.user_identity,
            notes=payload.notes,
            default_user_identity=settings.default_user_identity,
        )
        db.commit()
        db.refresh(ann)

    return SupplementaryAnnotationSchema.model_validate(ann)
