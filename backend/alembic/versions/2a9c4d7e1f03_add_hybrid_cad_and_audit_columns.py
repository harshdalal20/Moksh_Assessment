"""add hybrid CAD formats, spatial traceability, metadata diffs, and engineering audit columns

Revision ID: 2a9c4d7e1f03
Revises: 1741501a6378
Create Date: 2026-12-11 14:22:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "2a9c4d7e1f03"
down_revision: Union[str, Sequence[str], None] = "1741501a6378"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema for multi-format CAD, spatial BOM/TitleBlock, checkpoints, and audit."""
    op.add_column(
        "drawings",
        sa.Column("source_format", sa.String(length=16), server_default=sa.text("'png'"), nullable=False),
    )
    op.add_column("drawings", sa.Column("original_file_path", sa.Text(), nullable=True))
    op.add_column("drawings", sa.Column("parent_drawing_id", sa.Uuid(), nullable=True))
    op.add_column(
        "drawings",
        sa.Column("sheet_number", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.add_column(
        "drawings",
        sa.Column("total_sheets", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.add_column(
        "drawings",
        sa.Column(
            "vector_metadata",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
    )
    op.create_foreign_key(
        "fk_drawings_parent_drawing_id",
        "drawings",
        "drawings",
        ["parent_drawing_id"],
        ["id"],
        ondelete="CASCADE",
    )

    op.add_column("title_blocks", sa.Column("material", sa.String(length=128), nullable=True))
    op.add_column("title_blocks", sa.Column("bbox_x", sa.Float(precision=53), nullable=True))
    op.add_column("title_blocks", sa.Column("bbox_y", sa.Float(precision=53), nullable=True))
    op.add_column("title_blocks", sa.Column("bbox_w", sa.Float(precision=53), nullable=True))
    op.add_column("title_blocks", sa.Column("bbox_h", sa.Float(precision=53), nullable=True))
    op.add_column(
        "title_blocks",
        sa.Column("sheet_number", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )

    op.add_column("bom_items", sa.Column("parent_item_id", sa.Uuid(), nullable=True))
    op.add_column(
        "bom_items",
        sa.Column("assembly_level", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("bom_items", sa.Column("bbox_x", sa.Float(precision=53), nullable=True))
    op.add_column("bom_items", sa.Column("bbox_y", sa.Float(precision=53), nullable=True))
    op.add_column("bom_items", sa.Column("bbox_w", sa.Float(precision=53), nullable=True))
    op.add_column("bom_items", sa.Column("bbox_h", sa.Float(precision=53), nullable=True))
    op.add_column(
        "bom_items",
        sa.Column("sheet_number", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.create_foreign_key(
        "fk_bom_items_parent_item_id",
        "bom_items",
        "bom_items",
        ["parent_item_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column(
        "annotations",
        sa.Column("sheet_number", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.add_column("annotations", sa.Column("rotation_deg", sa.Float(precision=53), nullable=True))

    op.add_column(
        "processing_jobs",
        sa.Column(
            "checkpoints",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column(
        "processing_jobs",
        sa.Column("total_steps", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.add_column(
        "processing_jobs",
        sa.Column("completed_steps", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.drop_constraint("ck_processing_jobs_job_type", "processing_jobs", type_="check")
    op.create_check_constraint(
        "ck_processing_jobs_job_type",
        "processing_jobs",
        "job_type IN ('dataset_ingestion', 'drawing_upload', 'revision_compare', 'hybrid_extraction')",
    )

    op.create_table(
        "revision_comparison_metadata",
        sa.Column("comparison_id", sa.Uuid(), nullable=False),
        sa.Column("revision_a_id", sa.Uuid(), nullable=False),
        sa.Column("revision_b_id", sa.Uuid(), nullable=False),
        sa.Column("was_aligned", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "metadata_diffs",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["revision_a_id"], ["revisions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["revision_b_id"], ["revisions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("comparison_id"),
    )

    op.alter_column("corrections", "object_id", existing_type=sa.Uuid(), nullable=True)
    op.add_column(
        "corrections",
        sa.Column(
            "entity_type",
            sa.String(length=32),
            server_default=sa.text("'drawing_object'"),
            nullable=False,
        ),
    )
    op.add_column("corrections", sa.Column("entity_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("corrections", "entity_id")
    op.drop_column("corrections", "entity_type")
    op.alter_column("corrections", "object_id", existing_type=sa.Uuid(), nullable=False)

    op.drop_table("revision_comparison_metadata")

    op.drop_constraint("ck_processing_jobs_job_type", "processing_jobs", type_="check")
    op.create_check_constraint(
        "ck_processing_jobs_job_type",
        "processing_jobs",
        "job_type IN ('dataset_ingestion', 'drawing_upload', 'revision_compare')",
    )
    op.drop_column("processing_jobs", "completed_steps")
    op.drop_column("processing_jobs", "total_steps")
    op.drop_column("processing_jobs", "checkpoints")

    op.drop_column("annotations", "rotation_deg")
    op.drop_column("annotations", "sheet_number")

    op.drop_constraint("fk_bom_items_parent_item_id", "bom_items", type_="foreignkey")
    op.drop_column("bom_items", "sheet_number")
    op.drop_column("bom_items", "bbox_h")
    op.drop_column("bom_items", "bbox_w")
    op.drop_column("bom_items", "bbox_y")
    op.drop_column("bom_items", "bbox_x")
    op.drop_column("bom_items", "assembly_level")
    op.drop_column("bom_items", "parent_item_id")

    op.drop_column("title_blocks", "sheet_number")
    op.drop_column("title_blocks", "bbox_h")
    op.drop_column("title_blocks", "bbox_w")
    op.drop_column("title_blocks", "bbox_y")
    op.drop_column("title_blocks", "bbox_x")
    op.drop_column("title_blocks", "material")

    op.drop_constraint("fk_drawings_parent_drawing_id", "drawings", type_="foreignkey")
    op.drop_column("drawings", "vector_metadata")
    op.drop_column("drawings", "total_sheets")
    op.drop_column("drawings", "sheet_number")
    op.drop_column("drawings", "parent_drawing_id")
    op.drop_column("drawings", "original_file_path")
    op.drop_column("drawings", "source_format")
