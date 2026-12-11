"""Synthetic Revision A / Revision B registration, comparison, and overlay endpoints."""

from __future__ import annotations

from collections import defaultdict
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import REPO_ROOT, Settings, get_settings
from app.core.database import get_db
from app.core.errors import ConflictError, NotFoundError, ValidationAppError
from app.core.storage import resolve_drawing_file_path
from app.models.drawing import Drawing
from app.models.revision import Revision, RevisionComparisonMetadata, RevisionDiff
from app.schemas.revisions import (
    MetadataDiffReportSchema,
    RevisionAiSummaryResponse,
    RevisionCompareRequest,
    RevisionComparisonReport,
    RevisionComparisonSummaryCounts,
    RevisionDiffItemSchema,
    RevisionInfo,
    RevisionPairCreateRequest,
    RevisionPairListResponse,
    RevisionPairSummary,
)
from app.services.ai.drawing_ai import summarize_revision_diff_with_gemini
from app.services.revision_diff.engine import RevisionDiffEngine

router = APIRouter(prefix="/revisions", tags=["revisions"])
_diff_engine = RevisionDiffEngine()


@router.get("", response_model=RevisionPairListResponse)
def list_revision_pairs(
    pair_key: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RevisionPairListResponse:
    """List registered synthetic Revision A / Revision B pairs."""
    stmt = select(Revision)
    if pair_key:
        stmt = stmt.where(Revision.pair_key == pair_key)
    rows = db.scalars(stmt.order_by(Revision.created_at.desc())).all()

    grouped: dict[str, dict[str, Revision]] = defaultdict(dict)
    for row in rows:
        grouped[row.pair_key][row.revision_label] = row

    pairs: list[RevisionPairSummary] = []
    for key, labels in grouped.items():
        rev_a = labels.get("A")
        rev_b = labels.get("B")
        if rev_a is None or rev_b is None:
            continue
        pairs.append(
            RevisionPairSummary(
                pair_key=key,
                is_synthetic=bool(rev_a.is_synthetic and rev_b.is_synthetic),
                revision_a=RevisionInfo.model_validate(rev_a),
                revision_b=RevisionInfo.model_validate(rev_b),
                manifest_path=rev_b.manifest_path or rev_a.manifest_path,
                notes=rev_b.notes or rev_a.notes,
            )
        )

    return RevisionPairListResponse(pairs=pairs)


@router.post(
    "/pairs",
    response_model=RevisionPairSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_revision_pair(
    payload: RevisionPairCreateRequest,
    db: Session = Depends(get_db),
) -> RevisionPairSummary:
    """Register a synthetic Revision A / Revision B pair."""
    if payload.revision_a_drawing_id == payload.revision_b_drawing_id:
        raise ValidationAppError(
            "Revision A and Revision B must reference distinct drawings.",
            code="INVALID_REVISION_PAIR",
        )

    existing = db.scalar(
        select(Revision).where(Revision.pair_key == payload.pair_key).limit(1)
    )
    if existing is not None:
        raise ConflictError(
            f"Revision pair '{payload.pair_key}' already exists.",
            code="DUPLICATE_PAIR_KEY",
        )

    drawing_a = db.get(Drawing, payload.revision_a_drawing_id)
    if drawing_a is None:
        raise NotFoundError(
            f"Drawing '{payload.revision_a_drawing_id}' for Revision A was not found.",
            code="DRAWING_NOT_FOUND",
        )

    drawing_b = db.get(Drawing, payload.revision_b_drawing_id)
    if drawing_b is None:
        raise NotFoundError(
            f"Drawing '{payload.revision_b_drawing_id}' for Revision B was not found.",
            code="DRAWING_NOT_FOUND",
        )

    rev_a = Revision(
        pair_key=payload.pair_key,
        revision_label="A",
        drawing_id=drawing_a.id,
        is_synthetic=True,
        manifest_path=payload.manifest_path,
        notes=payload.notes,
    )
    db.add(rev_a)
    db.flush()

    rev_b = Revision(
        pair_key=payload.pair_key,
        revision_label="B",
        drawing_id=drawing_b.id,
        parent_revision_id=rev_a.id,
        is_synthetic=True,
        manifest_path=payload.manifest_path,
        notes=payload.notes,
    )
    db.add(rev_b)
    db.commit()
    db.refresh(rev_a)
    db.refresh(rev_b)

    return RevisionPairSummary(
        pair_key=payload.pair_key,
        is_synthetic=True,
        revision_a=RevisionInfo.model_validate(rev_a),
        revision_b=RevisionInfo.model_validate(rev_b),
        manifest_path=payload.manifest_path,
        notes=payload.notes,
    )


@router.post("/compare", response_model=RevisionComparisonReport)
def compare_revisions(
    payload: RevisionCompareRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RevisionComparisonReport:
    """Run alignment, IoU matching, pixel diffing, and generate difference overlay."""
    result = _diff_engine.compare_revisions(
        db=db,
        revision_a_id=payload.revision_a_id,
        revision_b_id=payload.revision_b_id,
        storage_root=settings.storage_root_path,
        iou_match_threshold=payload.iou_match_threshold,
        iou_unchanged_threshold=payload.iou_unchanged_threshold,
        move_threshold_px=payload.move_threshold_px,
    )

    total_changes = (
        result.added_count
        + result.removed_count
        + result.moved_count
        + result.modified_region_count
    )
    return RevisionComparisonReport(
        comparison_id=result.comparison_id,
        pair_key=result.pair_key,
        revision_a_id=result.revision_a_id,
        revision_b_id=result.revision_b_id,
        is_synthetic=result.is_synthetic,
        was_aligned=result.was_aligned,
        summary=RevisionComparisonSummaryCounts(
            added=result.added_count,
            removed=result.removed_count,
            moved=result.moved_count,
            modified_region=result.modified_region_count,
            total_changes=total_changes,
        ),
        metadata_diffs=MetadataDiffReportSchema.model_validate(result.metadata_diffs),
        overlay_url=f"/api/v1/revisions/comparisons/{result.comparison_id}/overlay",
        diffs=[RevisionDiffItemSchema.model_validate(row) for row in result.diffs],
        created_at=result.created_at,
    )


@router.get(
    "/comparisons/{comparison_id}",
    response_model=RevisionComparisonReport,
)
def get_comparison_report(
    comparison_id: UUID,
    db: Session = Depends(get_db),
) -> RevisionComparisonReport:
    """Retrieve stored diff report for a completed revision comparison."""
    rows = db.scalars(
        select(RevisionDiff)
        .where(RevisionDiff.comparison_id == comparison_id)
        .order_by(RevisionDiff.created_at.asc())
    ).all()
    meta_row = db.get(RevisionComparisonMetadata, comparison_id)

    if not rows and meta_row is None:
        raise NotFoundError(
            f"Revision comparison '{comparison_id}' was not found.",
            code="COMPARISON_NOT_FOUND",
        )

    revision_a_id = rows[0].revision_a_id if rows else meta_row.revision_a_id  # type: ignore[union-attr]
    revision_b_id = rows[0].revision_b_id if rows else meta_row.revision_b_id  # type: ignore[union-attr]
    created_at = rows[0].created_at if rows else meta_row.created_at  # type: ignore[union-attr]

    rev_a = db.get(Revision, revision_a_id)
    rev_b = db.get(Revision, revision_b_id)

    added = sum(1 for r in rows if r.change_type == "added")
    removed = sum(1 for r in rows if r.change_type == "removed")
    moved = sum(1 for r in rows if r.change_type == "moved")
    modified = sum(1 for r in rows if r.change_type == "modified_region")

    metadata_diffs = (
        MetadataDiffReportSchema.model_validate(meta_row.metadata_diffs)
        if meta_row is not None
        else MetadataDiffReportSchema()
    )

    return RevisionComparisonReport(
        comparison_id=comparison_id,
        pair_key=rev_a.pair_key if rev_a else "",
        revision_a_id=revision_a_id,
        revision_b_id=revision_b_id,
        is_synthetic=bool(
            (rev_a.is_synthetic if rev_a else True)
            and (rev_b.is_synthetic if rev_b else True)
        ),
        was_aligned=meta_row.was_aligned if meta_row is not None else False,
        summary=RevisionComparisonSummaryCounts(
            added=added,
            removed=removed,
            moved=moved,
            modified_region=modified,
            total_changes=len(rows),
        ),
        metadata_diffs=metadata_diffs,
        overlay_url=f"/api/v1/revisions/comparisons/{comparison_id}/overlay",
        diffs=[RevisionDiffItemSchema.model_validate(r) for r in rows],
        created_at=created_at,
    )


@router.get("/comparisons/{comparison_id}/overlay")
def get_comparison_overlay(
    comparison_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Stream the generated difference overlay PNG for a comparison."""
    diff_row = db.scalar(
        select(RevisionDiff)
        .where(RevisionDiff.comparison_id == comparison_id)
        .limit(1)
    )
    if diff_row is None or not diff_row.overlay_path:
        raise NotFoundError(
            f"Overlay for comparison '{comparison_id}' was not found.",
            code="OVERLAY_NOT_FOUND",
        )

    storage_root = settings.storage_root_path.resolve()
    overlay_file = (storage_root / diff_row.overlay_path).resolve()
    if not overlay_file.is_relative_to(storage_root) or not overlay_file.is_file():
        raise NotFoundError(
            f"Overlay image file for comparison '{comparison_id}' was not found on disk.",
            code="OVERLAY_FILE_NOT_FOUND",
        )

    return FileResponse(
        path=str(overlay_file),
        media_type="image/png",
        filename=f"{comparison_id}_overlay.png",
    )


@router.post(
    "/comparisons/{comparison_id}/summarize",
    response_model=RevisionAiSummaryResponse,
)
def summarize_comparison_with_gemini(
    comparison_id: UUID,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RevisionAiSummaryResponse:
    """Use Gemini Vision to explain visual and structural differences for a comparison."""
    rows = db.scalars(
        select(RevisionDiff)
        .where(RevisionDiff.comparison_id == comparison_id)
        .order_by(RevisionDiff.created_at.asc())
    ).all()
    meta_row = db.get(RevisionComparisonMetadata, comparison_id)
    if not rows and meta_row is None:
        raise NotFoundError(
            f"Revision comparison '{comparison_id}' was not found.",
            code="COMPARISON_NOT_FOUND",
        )

    revision_a_id = rows[0].revision_a_id if rows else meta_row.revision_a_id  # type: ignore[union-attr]
    revision_b_id = rows[0].revision_b_id if rows else meta_row.revision_b_id  # type: ignore[union-attr]
    rev_a = db.scalar(
        select(Revision)
        .options(joinedload(Revision.drawing))
        .where(Revision.id == revision_a_id)
    )
    rev_b = db.scalar(
        select(Revision)
        .options(joinedload(Revision.drawing))
        .where(Revision.id == revision_b_id)
    )
    if rev_a is None or rev_b is None or rev_a.drawing is None or rev_b.drawing is None:
        raise NotFoundError(
            f"Revision drawings for comparison '{comparison_id}' were not found.",
            code="REVISION_NOT_FOUND",
        )

    path_a = resolve_drawing_file_path(
        rev_a.drawing.file_path, settings.storage_root_path, REPO_ROOT
    )
    path_b = resolve_drawing_file_path(
        rev_b.drawing.file_path, settings.storage_root_path, REPO_ROOT
    )
    if path_a is None or path_b is None:
        raise NotFoundError(
            "One or both revision image files could not be found on disk.",
            code="DRAWING_FILE_NOT_FOUND",
        )

    summary_counts = {
        "added": sum(1 for r in rows if r.change_type == "added"),
        "removed": sum(1 for r in rows if r.change_type == "removed"),
        "moved": sum(1 for r in rows if r.change_type == "moved"),
        "modified_region": sum(1 for r in rows if r.change_type == "modified_region"),
    }
    diff_payload = [
        {
            "change_type": r.change_type,
            "object_class": r.object_class,
            "bbox": [round(r.bbox_x, 3), round(r.bbox_y, 3), round(r.bbox_w, 3), round(r.bbox_h, 3)],
            "iou_score": r.iou_score,
            "displacement_px": r.displacement_px,
        }
        for r in rows
    ]

    ai_summary = summarize_revision_diff_with_gemini(
        image_a_path=path_a,
        image_b_path=path_b,
        pair_key=rev_a.pair_key,
        summary_counts=summary_counts,
        diffs=diff_payload,
        settings=settings,
        metadata_diffs=meta_row.metadata_diffs if meta_row is not None else None,
    )
    return RevisionAiSummaryResponse(
        comparison_id=comparison_id,
        pair_key=rev_a.pair_key,
        model=ai_summary.model,
        summary=ai_summary.summary,
        highlights=ai_summary.highlights,
        engineering_impact=ai_summary.engineering_impact,
    )
