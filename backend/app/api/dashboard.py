"""Dashboard summary endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.drawing import Drawing, DrawingObject, DrawingSample
from app.models.revision import RevisionDiff
from app.schemas.objects import DashboardComparisonSummary, DashboardSummaryResponse

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    """Return high-level counts and recent revision comparisons for the dashboard."""
    total_drawings = int(db.scalar(select(func.count(Drawing.id))) or 0)
    dataset_samples = int(db.scalar(select(func.count(DrawingSample.id))) or 0)
    uploaded_drawings = int(
        db.scalar(
            select(func.count(Drawing.id)).where(Drawing.source_type == "user_upload")
        )
        or 0
    )
    processed_drawings = int(
        db.scalar(
            select(func.count(Drawing.id)).where(
                Drawing.processing_status == "completed"
            )
        )
        or 0
    )
    total_objects = int(db.scalar(select(func.count(DrawingObject.id))) or 0)

    recent_rows = db.execute(
        select(
            RevisionDiff.comparison_id,
            RevisionDiff.revision_a_id,
            RevisionDiff.revision_b_id,
            func.count(RevisionDiff.id).label("diff_count"),
            func.max(RevisionDiff.created_at).label("created_at"),
        )
        .group_by(
            RevisionDiff.comparison_id,
            RevisionDiff.revision_a_id,
            RevisionDiff.revision_b_id,
        )
        .order_by(func.max(RevisionDiff.created_at).desc())
        .limit(5)
    ).all()

    recent_comparisons = [
        DashboardComparisonSummary(
            comparison_id=row.comparison_id,
            revision_a_id=row.revision_a_id,
            revision_b_id=row.revision_b_id,
            diff_count=int(row.diff_count),
            created_at=row.created_at,
        )
        for row in recent_rows
    ]

    return DashboardSummaryResponse(
        total_drawings=total_drawings,
        dataset_samples=dataset_samples,
        uploaded_drawings=uploaded_drawings,
        processed_drawings=processed_drawings,
        total_objects=total_objects,
        recent_comparisons=recent_comparisons,
    )
