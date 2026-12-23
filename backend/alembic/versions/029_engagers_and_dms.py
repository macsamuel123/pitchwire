"""Post engagers and LinkedIn messages (M51)

Adds the engaging person's name, title and profile link to company_signals (nullable), and a
new table linkedin_dms (one message per lead, per workspace, cascades with the lead). Data
policy: downgrade drops the three columns and the table, so stored engager details and drafted
messages are lost; the signals themselves stay.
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


def downgrade() -> None:
    op.drop_table("linkedin_dms")
    with op.batch_alter_table("company_signals") as batch:
        batch.drop_column("person_url")
        batch.drop_column("person_title")
        batch.drop_column("person_name")
