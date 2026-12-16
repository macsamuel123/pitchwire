"""Pluggable scoring packs: lead_scores and lead_stages; drop the old score columns (M11)

Adds lead_scores (one row per lead and pack; dimension keys come from scoring.yaml) and
lead_stages (per-lead pipeline progress, unique per lead and stage). Drops
leads.data_maturity_score, leads.ai_readiness_score and the maturity_assessments and
ai_readiness_scores tables.

Data policy: old score data is discarded (decision 8). Upgrade deletes the old score columns and
tables; lead rows are kept and are simply unscored until the scorer runs. Downgrade drops
lead_scores and lead_stages (their data is deleted too) and recreates the old columns and tables
empty: NULL columns and no rows.

Revision ID: 007
Revises: 006
Create Date: 2026-12-14
"""

import sqlalchemy as sa

from alembic import op

revision = "007"
down_revision = "006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_table("ai_readiness_scores")
    op.drop_table("maturity_assessments")
    with op.batch_alter_table("leads") as batch:
        batch.drop_column("data_maturity_score")
        batch.drop_column("ai_readiness_score")

    op.create_table(
        "lead_scores",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "lead_id", sa.Integer(), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("pack_id", sa.String(64), nullable=False),
        sa.Column("dimension_scores", sa.JSON(), nullable=False),
        sa.Column("total", sa.Integer(), nullable=False),
        sa.Column("tier", sa.String(64), nullable=False),
        sa.Column("scored_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("lead_id", "pack_id", name="uq_lead_scores_lead_pack"),
    )
    op.create_index("ix_lead_scores_lead_id", "lead_scores", ["lead_id"])
    op.create_table(
        "lead_stages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "lead_id", sa.Integer(), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("stage", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("lead_id", "stage", name="uq_lead_stages_lead_stage"),
    )
    op.create_index("ix_lead_stages_lead_id", "lead_stages", ["lead_id"])


def downgrade() -> None:
    op.drop_index("ix_lead_stages_lead_id", table_name="lead_stages")
    op.drop_table("lead_stages")
    op.drop_index("ix_lead_scores_lead_id", table_name="lead_scores")
    op.drop_table("lead_scores")

    with op.batch_alter_table("leads") as batch:
        batch.add_column(sa.Column("data_maturity_score", sa.Float(), nullable=True))
        batch.add_column(sa.Column("ai_readiness_score", sa.Float(), nullable=True))
    op.create_table(
        "maturity_assessments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column("dimension_scores", sa.JSON(), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=True),
        sa.Column("maturity_level", sa.Integer(), nullable=True),
        sa.Column("maturity_label", sa.String(64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("assessed_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "ai_readiness_scores",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column("dimension_scores", sa.JSON(), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=True),
        sa.Column("readiness_tier", sa.String(32), nullable=True),
        sa.Column("signals_found", sa.JSON(), server_default="[]"),
        sa.Column("scored_at", sa.DateTime(), nullable=False),
    )
