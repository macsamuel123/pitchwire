"""Settings saved in the dashboard (M33)

- workspace_settings: one row per section (brand, company, targeting, scoring, setup) holding
  JSON that is laid over the consultancy config files when they load.

Data policy: a new table only; nothing existing changes. Downgrade drops it, losing the saved
settings; the config files are untouched, so the app falls back to them.
"""

import sqlalchemy as sa

from alembic import op

revision = "021"
down_revision = "020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspace_settings",
        sa.Column("section", sa.String(32), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("workspace_settings")
