"""Hybrid programmatic + Gemini Vision extraction with high-res crops and checkpoints."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import REPO_ROOT, Settings
from app.core.database import SessionLocal, get_engine
from app.core.storage import ensure_storage_directories, resolve_drawing_file_path
from app.models.drawing import Drawing
from app.models.supplementary import BomItem, SupplementaryAnnotation, TitleBlock
from app.services.ai.drawing_ai import (
    _parse_normalized_bbox,
    _safe_float,
    _safe_int,
)
from app.services.ai.gemini_client import GeminiClient, GeminiImageInput
from app.services.ai.llm_client import LlmClient
from app.services.extraction.ocr_extractor import (
    ExtractedAnnotation,
    ExtractedBomItem,
    ExtractedTitleBlock,
    _classify_annotations,
    _OcrLine,
    _parse_bom_items,
    _parse_title_block,
    extract_engineering_fields_with_ocr,
)
from app.services.image_processing.tiling import (
    RegionCrop,
    generate_high_res_crops_and_tiles,
    tile_to_sheet_bbox,
)
from app.workers.job_runner import (
    append_log,
    get_job,
    mark_completed,
    mark_failed,
    mark_processing,
    record_checkpoint,
)


@dataclass(slots=True)
class HybridBomRecord:
    item_number: int
    part_number: str
    description: str
    quantity: int
    material: str | None = None
    assembly_level: int = 0
    parent_item_number: int | None = None
    bbox: tuple[float, float, float, float] | None = None


@dataclass(slots=True)
class HybridTitleBlockRecord:
    drawing_number: str
    title: str
    revision: str = "A"
    author: str | None = None
    date: str | None = None
    scale: str | None = None
    units: str | None = None
    material: str | None = None
    bbox: tuple[float, float, float, float] | None = None


@dataclass(slots=True)
class HybridAnnotationRecord:
    annotation_type: Literal["dimension", "gdt", "note"]
    text: str
    bbox: tuple[float, float, float, float]
    rotation_deg: float | None = None


@dataclass(slots=True)
class HybridExtractionOutput:
    extraction_method: str
    title_block: HybridTitleBlockRecord | None = None
    bom_items: list[HybridBomRecord] = field(default_factory=list)
    annotations: list[HybridAnnotationRecord] = field(default_factory=list)


def _extract_title_block_from_crop_gemini(
    crop: RegionCrop,
    filename: str,
    gemini: GeminiClient,
) -> HybridTitleBlockRecord | None:
    prompt = (
        "You are parsing ONLY the Title Block region cropped from an engineering drawing "
        f"('{filename}'). Extract every readable title-block field.\n"
        "Return a JSON object with key 'title_block': {\n"
        '  "drawing_number": string or null,\n'
        '  "title": string or null,\n'
        '  "revision": string or null,\n'
        '  "author": string or null,\n'
        '  "date": string or null,\n'
        '  "scale": string or null,\n'
        '  "units": string or null,\n'
        '  "material": string or null,\n'
        '  "bbox": [x, y, width, height] normalized [0.0, 1.0] within this crop\n'
        "} (or null if no title block is visible in this crop)."
    )
    payload = gemini.generate_json(
        prompt, images=[GeminiImageInput.from_path(crop.image_path)], temperature=0.1
    )
    raw_tb = payload.get("title_block")
    if not isinstance(raw_tb, dict) or not any(raw_tb.values()):
        return None

    stem = Path(filename).stem
    local_bbox = _parse_normalized_bbox(raw_tb.get("bbox")) or (0.02, 0.02, 0.96, 0.96)
    sheet_bbox = tile_to_sheet_bbox(*local_bbox, crop)
    return HybridTitleBlockRecord(
        drawing_number=str(raw_tb.get("drawing_number") or stem).strip()[:128],
        title=str(raw_tb.get("title") or stem).strip()[:255],
        revision=(str(raw_tb.get("revision") or "A").strip()[:32] or "A"),
        author=str(raw_tb["author"]).strip()[:128] if raw_tb.get("author") else None,
        date=str(raw_tb["date"]).strip()[:64] if raw_tb.get("date") else None,
        scale=str(raw_tb["scale"]).strip()[:64] if raw_tb.get("scale") else None,
        units=str(raw_tb["units"]).strip()[:32] if raw_tb.get("units") else None,
        material=str(raw_tb["material"]).strip()[:128] if raw_tb.get("material") else None,
        bbox=sheet_bbox,
    )


def _extract_bom_from_crop_gemini(
    crop: RegionCrop,
    gemini: GeminiClient,
) -> list[HybridBomRecord]:
    prompt = (
        "You are parsing ONLY a cropped Bill of Materials (BOM) / Parts List table.\n"
        "Extract every tabular row including parent-child assembly hierarchy if indented or numbered "
        "(e.g., level 0 = top assembly, level 1 = sub-assembly/child).\n"
        "Return JSON: {\"bom_items\": [{\n"
        '  "item_number": integer,\n'
        '  "part_number": string,\n'
        '  "description": string,\n'
        '  "quantity": integer,\n'
        '  "material": string or null,\n'
        '  "assembly_level": integer (0 for top-level, 1+ for nested children),\n'
        '  "parent_item_number": integer or null,\n'
        '  "bbox": [x, y, width, height] normalized [0.0, 1.0] of this row inside the crop\n'
        "}]}. Return {\"bom_items\": []} if no parts table is visible."
    )
    payload = gemini.generate_json(
        prompt, images=[GeminiImageInput.from_path(crop.image_path)], temperature=0.1
    )
    raw_bom = payload.get("bom_items")
    if not isinstance(raw_bom, list):
        return []

    records: list[HybridBomRecord] = []
    seen: set[tuple[int, str]] = set()
    for idx, item in enumerate(raw_bom, start=1):
        if not isinstance(item, dict):
            continue
        item_num = _safe_int(item.get("item_number")) or idx
        part_num = str(item.get("part_number") or f"PART-{item_num}").strip()[:128]
        desc = str(item.get("description") or part_num).strip()
        qty = _safe_int(item.get("quantity")) or 1
        if item_num <= 0 or qty <= 0 or not part_num:
            continue
        key = (item_num, part_num)
        if key in seen:
            continue
        seen.add(key)

        level = max(0, _safe_int(item.get("assembly_level")) or 0)
        parent_num = _safe_int(item.get("parent_item_number"))
        local_bbox = _parse_normalized_bbox(item.get("bbox"))
        sheet_bbox = (
            tile_to_sheet_bbox(*local_bbox, crop)
            if local_bbox is not None
            else (crop.norm_x, crop.norm_y, crop.norm_w, crop.norm_h)
        )
        records.append(
            HybridBomRecord(
                item_number=item_num,
                part_number=part_num,
                description=desc,
                quantity=qty,
                material=str(item["material"]).strip()[:128] if item.get("material") else None,
                assembly_level=level,
                parent_item_number=parent_num,
                bbox=sheet_bbox,
            )
        )
    return records


def _extract_callouts_from_region_gemini(
    region: RegionCrop,
    gemini: GeminiClient,
) -> list[HybridAnnotationRecord]:
    prompt = (
        f"You are inspecting a high-resolution drawing region ({region.label or region.region_type}).\n"
        "Identify all visible engineering dimensions, GD&T tolerances (including rotated text, "
        "diameters, datum frames, flatness, perpendicularity, concentricity), and manufacturing notes.\n"
        "Return JSON: {\"annotations\": [{\n"
        '  "annotation_type": "dimension" | "gdt" | "note",\n'
        '  "text": string,\n'
        '  "rotation_deg": float (0 for horizontal, 90 for vertical, etc.),\n'
        '  "bbox": [x, y, width, height] normalized [0.0, 1.0] inside this image\n'
        "}]}. Return {\"annotations\": []} if none are visible."
    )
    payload = gemini.generate_json(
        prompt, images=[GeminiImageInput.from_path(region.image_path)], temperature=0.1
    )
    raw_anns = payload.get("annotations")
    if not isinstance(raw_anns, list):
        return []

    out: list[HybridAnnotationRecord] = []
    for ann in raw_anns:
        if not isinstance(ann, dict):
            continue
        txt = str(ann.get("text") or "").strip()
        if not txt:
            continue
        raw_type = str(ann.get("annotation_type") or "note").strip().lower()
        ann_type: Literal["dimension", "gdt", "note"] = (
            raw_type if raw_type in {"dimension", "gdt", "note"} else "note"  # type: ignore[assignment]
        )
        local_bbox = _parse_normalized_bbox(ann.get("bbox")) or (0.05, 0.05, 0.25, 0.06)
        sheet_bbox = tile_to_sheet_bbox(*local_bbox, region)
        rot = _safe_float(ann.get("rotation_deg"))
        out.append(
            HybridAnnotationRecord(
                annotation_type=ann_type,
                text=txt,
                bbox=sheet_bbox,
                rotation_deg=rot,
            )
        )
    return out


def _programmatic_extract_from_existing_annotations(
    existing_anns: list[SupplementaryAnnotation],
    existing_bom: list[BomItem],
    filename: str,
) -> tuple[HybridTitleBlockRecord | None, list[HybridBomRecord], list[HybridAnnotationRecord]]:
    """Use programmatic vector text/BOM records if already extracted from PDF/SVG/DXF/STEP."""
    if not existing_anns and not existing_bom:
        return None, [], []

    ocr_lines = [
        _OcrLine(
            text=ann.text,
            bbox_x=ann.bbox_x,
            bbox_y=ann.bbox_y,
            bbox_w=ann.bbox_w,
            bbox_h=ann.bbox_h,
        )
        for ann in existing_anns
    ]
    parsed_tb: ExtractedTitleBlock | None = (
        _parse_title_block(ocr_lines, filename=filename) if ocr_lines else None
    )
    tb_record = (
        HybridTitleBlockRecord(
            drawing_number=parsed_tb.drawing_number,
            title=parsed_tb.title,
            revision=parsed_tb.revision,
            author=parsed_tb.author,
            date=parsed_tb.date,
            scale=parsed_tb.scale,
            units=parsed_tb.units,
            bbox=(0.55, 0.72, 0.43, 0.26),
        )
        if parsed_tb is not None
        else None
    )

    bom_records: list[HybridBomRecord] = []
    if existing_bom:
        num_by_id = {b.id: b.item_number for b in existing_bom}
        for b in existing_bom:
            bbox = (
                (b.bbox_x, b.bbox_y, b.bbox_w, b.bbox_h)
                if b.bbox_x is not None and b.bbox_y is not None and b.bbox_w and b.bbox_h
                else None
            )
            bom_records.append(
                HybridBomRecord(
                    item_number=b.item_number,
                    part_number=b.part_number,
                    description=b.description,
                    quantity=b.quantity,
                    material=b.material,
                    assembly_level=b.assembly_level,
                    parent_item_number=num_by_id.get(b.parent_item_id) if b.parent_item_id else None,
                    bbox=bbox,
                )
            )
    else:
        for b_item in _parse_bom_items(ocr_lines):
            bom_records.append(
                HybridBomRecord(
                    item_number=b_item.item_number,
                    part_number=b_item.part_number,
                    description=b_item.description,
                    quantity=b_item.quantity,
                    material=b_item.material,
                )
            )

    ann_records = [
        HybridAnnotationRecord(
            annotation_type=ann.annotation_type,  # type: ignore[arg-type]
            text=ann.text,
            bbox=(ann.bbox_x, ann.bbox_y, ann.bbox_w, ann.bbox_h),
            rotation_deg=ann.rotation_deg,
        )
        for ann in existing_anns
    ]
    return tb_record, bom_records, ann_records


def _dedupe_annotations(
    items: list[HybridAnnotationRecord],
) -> list[HybridAnnotationRecord]:
    seen: set[tuple[str, str]] = set()
    unique: list[HybridAnnotationRecord] = []
    for item in items:
        key = (item.annotation_type, " ".join(item.text.lower().split()))
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def persist_hybrid_extraction_results(
    db: Session,
    drawing: Drawing,
    output: HybridExtractionOutput,
) -> None:
    """Persist extracted TitleBlock, hierarchical BomItems, and spatial Annotations."""
    db.execute(delete(TitleBlock).where(TitleBlock.drawing_id == drawing.id))
    db.execute(delete(BomItem).where(BomItem.drawing_id == drawing.id))
    db.execute(
        delete(SupplementaryAnnotation).where(
            SupplementaryAnnotation.drawing_id == drawing.id
        )
    )

    if output.title_block is not None:
        tb = output.title_block
        bx, by, bw, bh = tb.bbox if tb.bbox else (None, None, None, None)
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
                material=tb.material,
                bbox_x=bx,
                bbox_y=by,
                bbox_w=bw,
                bbox_h=bh,
                sheet_number=drawing.sheet_number,
            )
        )

    bom_id_by_item_num: dict[int, UUID] = {}
    for item in output.bom_items:
        bx, by, bw, bh = item.bbox if item.bbox else (None, None, None, None)
        parent_uuid = (
            bom_id_by_item_num.get(item.parent_item_number)
            if item.parent_item_number is not None
            else None
        )
        row = BomItem(
            drawing_id=drawing.id,
            parent_item_id=parent_uuid,
            assembly_level=item.assembly_level,
            item_number=item.item_number,
            part_number=item.part_number,
            description=item.description,
            quantity=item.quantity,
            material=item.material,
            bbox_x=bx,
            bbox_y=by,
            bbox_w=bw,
            bbox_h=bh,
            sheet_number=drawing.sheet_number,
        )
        db.add(row)
        db.flush()
        bom_id_by_item_num[item.item_number] = row.id

    for ann in output.annotations:
        bx, by, bw, bh = ann.bbox
        db.add(
            SupplementaryAnnotation(
                drawing_id=drawing.id,
                annotation_type=ann.annotation_type,
                text=ann.text,
                bbox_x=bx,
                bbox_y=by,
                bbox_w=bw,
                bbox_h=bh,
                sheet_number=drawing.sheet_number,
                rotation_deg=ann.rotation_deg,
            )
        )

    db.commit()


def run_hybrid_extraction(
    db: Session,
    drawing: Drawing,
    image_path: Path,
    settings: Settings,
    *,
    mode: Literal["auto", "gemini", "ocr", "hybrid"] = "auto",
    job_id: UUID | None = None,
    gemini_client: GeminiClient | None = None,
) -> HybridExtractionOutput:
    """Execute programmatic + high-res crop/tile + selective Gemini extraction with checkpoints."""
    use_gemini = mode in {"gemini", "hybrid"} or (
        mode == "auto" and settings.llm_configured
    )
    storage_paths = ensure_storage_directories(settings.storage_root_path)

    existing_anns = list(
        db.scalars(
            select(SupplementaryAnnotation).where(
                SupplementaryAnnotation.drawing_id == drawing.id
            )
        ).all()
    )
    existing_bom = list(
        db.scalars(
            select(BomItem)
            .where(BomItem.drawing_id == drawing.id)
            .order_by(BomItem.item_number.asc())
        ).all()
    )

    completed_steps: set[str] = set()
    checkpoint_data: dict[str, Any] = {}
    if job_id is not None:
        job = get_job(db, job_id)
        completed_steps = set(job.checkpoints.get("completed_steps", []))
        checkpoint_data = dict(job.checkpoints.get("data", {}))

    # Step 1: Programmatic vector/table inspection
    prog_tb, prog_bom, prog_anns = _programmatic_extract_from_existing_annotations(
        existing_anns, existing_bom, drawing.filename
    )
    if job_id is not None and "programmatic_vector" not in completed_steps:
        record_checkpoint(
            db,
            job_id,
            "programmatic_vector",
            {"vector_annotations": len(prog_anns), "vector_bom": len(prog_bom)},
            f"Programmatic check found {len(prog_anns)} vector text item(s) and {len(prog_bom)} BOM item(s).",
        )

    if not use_gemini:
        ocr_res = extract_engineering_fields_with_ocr(
            image_path=image_path,
            filename=drawing.filename,
        )
        tb_out = (
            HybridTitleBlockRecord(
                drawing_number=ocr_res.title_block.drawing_number,
                title=ocr_res.title_block.title,
                revision=ocr_res.title_block.revision,
                author=ocr_res.title_block.author,
                date=ocr_res.title_block.date,
                scale=ocr_res.title_block.scale,
                units=ocr_res.title_block.units,
                bbox=(0.55, 0.72, 0.43, 0.26),
            )
            if ocr_res.title_block
            else prog_tb
        )
        bom_out = (
            [
                HybridBomRecord(
                    item_number=b.item_number,
                    part_number=b.part_number,
                    description=b.description,
                    quantity=b.quantity,
                    material=b.material,
                )
                for b in ocr_res.bom_items
            ]
            or prog_bom
        )
        anns_out = _dedupe_annotations(
            prog_anns
            + [
                HybridAnnotationRecord(
                    annotation_type=a.annotation_type,
                    text=a.text,
                    bbox=(a.bbox_x, a.bbox_y, a.bbox_w, a.bbox_h),
                )
                for a in ocr_res.annotations
            ]
        )
        output = HybridExtractionOutput(
            extraction_method="tesseract_ocr",
            title_block=tb_out,
            bom_items=bom_out,
            annotations=anns_out,
        )
        persist_hybrid_extraction_results(db, drawing, output)
        return output

    # Hybrid Gemini mode: generate high-res region crops and tiles
    gemini = gemini_client or LlmClient.from_settings(settings)
    crops = generate_high_res_crops_and_tiles(
        image_path, storage_paths.processed, prefix=str(drawing.id)
    )
    tb_crop = next((c for c in crops if c.region_type == "title_block"), None)
    bom_crop = next((c for c in crops if c.region_type == "bom_table"), None)
    tile_crops = [c for c in crops if c.region_type == "tile"]
    if not tile_crops:
        tile_crops = [
            RegionCrop(
                region_type="tile",
                image_path=image_path,
                norm_x=0.0,
                norm_y=0.0,
                norm_w=1.0,
                norm_h=1.0,
                label="Full Sheet",
            )
        ]

    # Step 2: Title Block extraction on targeted crop
    tb_result = prog_tb
    if "title_block" in completed_steps and "title_block" in checkpoint_data:
        saved = checkpoint_data["title_block"]
        if saved:
            tb_result = HybridTitleBlockRecord(**saved)
    elif tb_crop is not None:
        tb_ai = _extract_title_block_from_crop_gemini(tb_crop, drawing.filename, gemini)
        if tb_ai is not None:
            tb_result = tb_ai
        if job_id is not None:
            record_checkpoint(
                db,
                job_id,
                "title_block",
                {
                    "drawing_number": tb_result.drawing_number,
                    "title": tb_result.title,
                    "revision": tb_result.revision,
                    "author": tb_result.author,
                    "date": tb_result.date,
                    "scale": tb_result.scale,
                    "units": tb_result.units,
                    "material": tb_result.material,
                    "bbox": list(tb_result.bbox) if tb_result.bbox else None,
                }
                if tb_result
                else None,
                "Completed Title Block crop extraction.",
            )

    # Step 3: Hierarchical BOM extraction on targeted crop
    bom_result = prog_bom
    if "bom_table" in completed_steps and "bom_table" in checkpoint_data:
        bom_result = [
            HybridBomRecord(**row) for row in checkpoint_data["bom_table"]
        ]
    elif bom_crop is not None and not prog_bom:
        bom_ai = _extract_bom_from_crop_gemini(bom_crop, gemini)
        if bom_ai:
            bom_result = bom_ai
        if job_id is not None:
            record_checkpoint(
                db,
                job_id,
                "bom_table",
                [
                    {
                        "item_number": b.item_number,
                        "part_number": b.part_number,
                        "description": b.description,
                        "quantity": b.quantity,
                        "material": b.material,
                        "assembly_level": b.assembly_level,
                        "parent_item_number": b.parent_item_number,
                        "bbox": list(b.bbox) if b.bbox else None,
                    }
                    for b in bom_result
                ],
                f"Completed BOM table crop extraction ({len(bom_result)} item(s)).",
            )

    # Step 4: Rotated Callouts & GD&T extraction across high-res tiles (skip if vector text already rich & non-empty)
    collected_anns: list[HybridAnnotationRecord] = list(prog_anns)
    for idx, tile in enumerate(tile_crops):
        step_key = f"tile_{idx}"
        if step_key in completed_steps and step_key in checkpoint_data:
            for a in checkpoint_data[step_key]:
                collected_anns.append(
                    HybridAnnotationRecord(
                        annotation_type=a["annotation_type"],
                        text=a["text"],
                        bbox=tuple(a["bbox"]),
                        rotation_deg=a.get("rotation_deg"),
                    )
                )
            continue

        tile_anns = _extract_callouts_from_region_gemini(tile, gemini)
        collected_anns.extend(tile_anns)
        if job_id is not None:
            record_checkpoint(
                db,
                job_id,
                step_key,
                [
                    {
                        "annotation_type": a.annotation_type,
                        "text": a.text,
                        "bbox": list(a.bbox),
                        "rotation_deg": a.rotation_deg,
                    }
                    for a in tile_anns
                ],
                f"Completed {tile.label} ({len(tile_anns)} callouts/GD&T).",
            )

    output = HybridExtractionOutput(
        extraction_method="hybrid_gemini",
        title_block=tb_result,
        bom_items=bom_result,
        annotations=_dedupe_annotations(collected_anns),
    )
    persist_hybrid_extraction_results(db, drawing, output)
    return output


def run_hybrid_extraction_job(
    job_id: UUID,
    drawing_id: UUID,
    database_url: str,
    storage_root: str,
    gemini_api_key: str,
    gemini_model: str,
    mode: Literal["auto", "gemini", "ocr", "hybrid"] = "auto",
    *,
    settings: Settings | None = None,
) -> None:
    """Background-task entrypoint for checkpointed asynchronous hybrid extraction."""
    from app.workers.recovery import claim_job, heartbeat

    if not claim_job(database_url, job_id):
        return
    with heartbeat(database_url, job_id):
        _run_claimed_hybrid_job(
            job_id, drawing_id, database_url, storage_root, gemini_api_key, gemini_model, mode,
            settings=settings,
        )


def _run_claimed_hybrid_job(
    job_id: UUID, drawing_id: UUID, database_url: str, storage_root: str,
    gemini_api_key: str, gemini_model: str,
    mode: Literal["auto", "gemini", "ocr", "hybrid"] = "auto",
    *,
    settings: Settings | None = None,
) -> None:
    engine = get_engine(database_url)
    settings = settings or Settings(
        DATABASE_URL=database_url,
        STORAGE_ROOT=storage_root,
        GEMINI_API_KEY=gemini_api_key,
        GEMINI_MODEL=gemini_model,
    )
    with SessionLocal(bind=engine) as db:
        try:
            mark_processing(db, job_id, "Asynchronous hybrid extraction started.")
            drawing = db.get(Drawing, drawing_id)
            if drawing is None:
                mark_failed(db, job_id, f"Drawing '{drawing_id}' was not found.")
                return
            image_path = resolve_drawing_file_path(
                drawing.file_path, settings.storage_root_path, REPO_ROOT
            )
            if image_path is None:
                mark_failed(db, job_id, f"Image file for '{drawing_id}' not found.")
                return

            output = run_hybrid_extraction(
                db=db,
                drawing=drawing,
                image_path=image_path,
                settings=settings,
                mode=mode,
                job_id=job_id,
            )
            append_log(
                db,
                job_id,
                f"Persisted title_block={bool(output.title_block)}, "
                f"bom_items={len(output.bom_items)}, annotations={len(output.annotations)}.",
            )
            mark_completed(
                db,
                job_id,
                f"Hybrid extraction ({output.extraction_method}) completed.",
            )
        except Exception as exc:
            db.rollback()
            mark_failed(db, job_id, str(exc))
