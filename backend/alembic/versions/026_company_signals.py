"""Buying signals (M49)

New table company_signals, per workspace (foreign key to workspaces, cascade), with a link to
the lead it belongs to (set to null when the lead is deleted). Data policy: downgrade drops the
table and every stored signal with it.
"""

import sqlalchemy as sa

from alembic import op

revision = "026"
down_revision = "025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "company_signals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Integer(),
            sa.ForeignKey(
                "workspaces.id", ondelete="CASCADE", name="fk_company_signals_workspace_id"
            ),
            nullable=False,
        ),
        sa.Column("company_name", sa.String(255), nullable=False),
        sa.Column("company_key", sa.String(255), nullable=False),
        sa.Column("company_domain", sa.String(255), nullable=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("headline", sa.String(300), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("url", sa.String(512), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("strength", sa.Integer(), nullable=False),
        sa.Column("dedupe_key", sa.String(512), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "lead_id",
            sa.Integer(),
            sa.ForeignKey("leads.id", ondelete="SET NULL", name="fk_company_signals_lead_id"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("workspace_id", "dedupe_key", name="uq_company_signals_dedupe_key"),
    )
    op.create_index("ix_company_signals_workspace_id", "company_signals", ["workspace_id"])
    op.create_index("ix_company_signals_company_key", "company_signals", ["company_key"])
    op.create_index("ix_company_signals_kind", "company_signals", ["kind"])
    op.create_index("ix_company_signals_lead_id", "company_signals", ["lead_id"])


def downgrade() -> None:
    op.drop_table("company_signals")
