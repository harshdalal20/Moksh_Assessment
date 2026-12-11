"""Pydantic v2 schemas for synthetic Revision A/B pairs and comparison reports."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class RevisionInfo(BaseModel):
    """Metadata for a single synthetic Revision A or Revision B record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    pair_key: str
    revision_label: Literal["A", "B"]
    drawing_id: UUID
    is_synthetic: bool
    manifest_path: str | None = None
    notes: str | None = None
    created_at: datetime


class RevisionPairCreateRequest(BaseModel):
    """Request payload for POST /api/v1/revisions/pairs."""

    pair_key: str = Field(min_length=1, max_length=128)
    revision_a_drawing_id: UUID
    revision_b_drawing_id: UUID
    manifest_path: str | None = None
    notes: str | None = None


class RevisionPairSummary(BaseModel):
    """Paired synthetic Revision A and Revision B records."""

    pair_key: str
    is_synthetic: bool = True
    revision_a: RevisionInfo
    revision_b: RevisionInfo
    manifest_path: str | None = None
    notes: str | None = None


class RevisionPairListResponse(BaseModel):
    """Response payload for GET /api/v1/revisions."""

    pairs: list[RevisionPairSummary]


class RevisionCompareRequest(BaseModel):
    """Request payload for POST /api/v1/revisions/compare."""

    revision_a_id: UUID
    revision_b_id: UUID
    iou_match_threshold: float = Field(default=0.30, ge=0.0, le=1.0)
    iou_unchanged_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    move_threshold_px: float = Field(default=10.0, ge=0.0)


class RevisionDiffItemSchema(BaseModel):
    """Single object-level or supporting pixel-level diff record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    change_type: Literal["added", "removed", "moved", "modified_region"]
    object_class: str
    source_object_a_id: UUID | None = None
    source_object_b_id: UUID | None = None
    bbox_x: float
    bbox_y: float
    bbox_w: float
    bbox_h: float
    iou_score: float | None = None
    displacement_px: float | None = None
    overlay_path: str | None = None
    created_at: datetime


class RevisionComparisonSummaryCounts(BaseModel):
    """Counts of detected changes by category."""

    added: int
    removed: int
    moved: int
    modified_region: int
    total_changes: int


class MetadataDiffReportSchema(BaseModel):
    """Title block, BOM, and dimension/GD&T diffs between Revision A and B."""

    title_block_diffs: list[dict[str, Any]] = Field(default_factory=list)
    bom_diffs: list[dict[str, Any]] = Field(default_factory=list)
    annotation_diffs: list[dict[str, Any]] = Field(default_factory=list)
    total_metadata_changes: int = 0


class RevisionComparisonReport(BaseModel):
    """Full comparison report for a synthetic Revision A / Revision B pair."""

    comparison_id: UUID
    pair_key: str
    revision_a_id: UUID
    revision_b_id: UUID
    is_synthetic: bool
    was_aligned: bool = False
    summary: RevisionComparisonSummaryCounts
    metadata_diffs: MetadataDiffReportSchema = Field(
        default_factory=MetadataDiffReportSchema
    )
    overlay_url: str
    diffs: list[RevisionDiffItemSchema]
    created_at: datetime


class RevisionAiSummaryResponse(BaseModel):
    """Gemini-generated summary and impact analysis for a revision comparison."""

    comparison_id: UUID
    pair_key: str
    model: str
    summary: str
    highlights: list[str]
    engineering_impact: str
