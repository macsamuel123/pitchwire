"""Case studies from config: external_id and outcome on capabilities, plus lead matches (M10)

Adds capabilities.external_id (unique; the case-study id from case_studies.json),
capabilities.outcome, and the lead_case_study_matches table.

Data policy: upgrade adds nullable columns and a new table, so no data changes. Downgrade drops
them: stored matches, external ids and outcomes are deleted; every capability row is kept.

Revision ID: 006
Revises: 005
Create Date: 2026-12-14
"""

import sqlalchemy as sa

from alembic import op

revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("capabilities") as batch:
        batch.add_column(sa.Column("external_id", sa.String(128), nullable=True))
        batch.add_column(sa.Column("outcome", sa.Text(), nullable=True))
        batch.create_unique_constraint("uq_capabilities_external_id", ["external_id"])
    op.create_table(
        "lead_case_study_matches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "lead_id", sa.Integer(), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "capability_id",
            sa.Integer(),
            sa.ForeignKey("capabilities.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("rank", sa.Integer(), nullable=False),
        sa.Column("similarity_milli", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("lead_id", "rank", name="uq_lead_case_study_matches_rank"),
    )
    op.create_index("ix_lead_case_study_matches_lead_id", "lead_case_study_matches", ["lead_id"])


def downgrade() -> None:
    op.drop_index("ix_lead_case_study_matches_lead_id", table_name="lead_case_study_matches")
    op.drop_table("lead_case_study_matches")
    with op.batch_alter_table("capabilities") as batch:
        batch.drop_constraint("uq_capabilities_external_id", type_="unique")
        batch.drop_column("outcome")
        batch.drop_column("external_id")
