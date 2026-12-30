"""Eval labels (M65)

Adds the eval_labels table: one operator-supplied correct answer (expected_tier,
expected_signal) per lead, per workspace. Collected by reviewing leads so the eval set builds
itself instead of being hand-written in eval/leads.jsonl.

Data policy: downgrade drops the whole table, so any labels collected in the dashboard are lost;
the leads themselves and the config eval/leads.jsonl are untouched.
"""

import sqlalchemy as sa

from alembic import op

revision = "032"
down_revision = "031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "eval_labels",
        sa.Column("workspace_id", sa.Integer(), nullable=False),
        sa.Column("lead_id", sa.Integer(), nullable=False),
        sa.Column("expected_tier", sa.String(length=64), nullable=False),
        sa.Column("expected_signal", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lead_id"], ["leads.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("workspace_id", "lead_id"),
    )


def downgrade() -> None:
    op.drop_table("eval_labels")
