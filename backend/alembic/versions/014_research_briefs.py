"""Account research briefs (M23)

- research_briefs: one row per run of the research agent for a lead. status is
  draft | approved | rejected; brief holds the summary, angle, cited claims and suggested
  case study; steps records each tool call (tool, argument, result size, refused); partial
  is true when the agent hit its step limit; cost_micros is the run's LLM spend.

Data policy: a new table only; nothing existing changes. Downgrade drops it, which deletes
the briefs (pitches already written keep their text).
"""

import sqlalchemy as sa

from alembic import op

revision = "014"
down_revision = "013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "research_briefs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "lead_id", sa.Integer(), sa.ForeignKey("leads.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("brief", sa.JSON(), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("partial", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("cost_micros", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_research_briefs_lead_id", "research_briefs", ["lead_id"])


def downgrade() -> None:
    op.drop_index("ix_research_briefs_lead_id", table_name="research_briefs")
    op.drop_table("research_briefs")
