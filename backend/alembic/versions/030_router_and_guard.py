"""Model router and security screen (M55)

Adds nullable tier and route_reason columns to llm_usage, and a new table guard_events (one
row per distinct held text, per workspace). Data policy: downgrade drops the two columns and
the table, so recorded routes and held-text reviews are lost; usage rows themselves stay.
"""

import sqlalchemy as sa

from alembic import op

revision = "030"
down_revision = "029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("llm_usage") as batch:
        batch.add_column(sa.Column("tier", sa.String(16), nullable=True))
        batch.add_column(sa.Column("route_reason", sa.String(64), nullable=True))
    op.create_table(
        "guard_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Integer(),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE", name="fk_guard_events_workspace_id"),
            nullable=False,
        ),
        sa.Column("feature", sa.String(64), nullable=False),
        sa.Column("text_hash", sa.String(64), nullable=False),
        sa.Column("reasons", sa.JSON(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("hits", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("workspace_id", "text_hash", name="uq_guard_events_text"),
    )
    op.create_index("ix_guard_events_workspace_id", "guard_events", ["workspace_id"])


def downgrade() -> None:
    op.drop_table("guard_events")
    with op.batch_alter_table("llm_usage") as batch:
        batch.drop_column("route_reason")
        batch.drop_column("tier")
