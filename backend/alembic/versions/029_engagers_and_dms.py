"""Post engagers, their webhook, and LinkedIn messages (M51)

Adds the engaging person's name, title and profile link to company_signals (nullable), and a
new table linkedin_dms (one message per lead, per workspace, cascades with the lead), and a new
table webhook_tokens (the hashed secret of each workspace's inbound engager webhook). Data
policy: downgrade drops the three columns and both tables, so stored engager details, drafted
messages and webhook secrets are lost; the signals themselves stay.
"""

import sqlalchemy as sa

from alembic import op

revision = "029"
down_revision = "028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("company_signals") as batch:
        batch.add_column(sa.Column("person_name", sa.String(255), nullable=True))
        batch.add_column(sa.Column("person_title", sa.String(255), nullable=True))
        batch.add_column(sa.Column("person_url", sa.String(512), nullable=True))
    op.create_table(
        "linkedin_dms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Integer(),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE", name="fk_linkedin_dms_workspace_id"),
            nullable=False,
        ),
        sa.Column(
            "lead_id",
            sa.Integer(),
            sa.ForeignKey("leads.id", ondelete="CASCADE", name="fk_linkedin_dms_lead_id"),
            nullable=False,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("profile_url", sa.String(512), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("workspace_id", "lead_id", name="uq_linkedin_dms_lead"),
    )
    op.create_index("ix_linkedin_dms_workspace_id", "linkedin_dms", ["workspace_id"])
    op.create_index("ix_linkedin_dms_lead_id", "linkedin_dms", ["lead_id"])
    op.create_table(
        "webhook_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Integer(),
            sa.ForeignKey(
                "workspaces.id", ondelete="CASCADE", name="fk_webhook_tokens_workspace_id"
            ),
            nullable=False,
        ),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("hint", sa.String(8), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("workspace_id", "kind", name="uq_webhook_tokens_kind"),
        sa.UniqueConstraint("token_hash", name="uq_webhook_tokens_token_hash"),
    )
    op.create_index("ix_webhook_tokens_workspace_id", "webhook_tokens", ["workspace_id"])


def downgrade() -> None:
    op.drop_table("webhook_tokens")
    op.drop_table("linkedin_dms")
    with op.batch_alter_table("company_signals") as batch:
        batch.drop_column("person_url")
        batch.drop_column("person_title")
        batch.drop_column("person_name")
