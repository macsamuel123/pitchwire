"""API keys and the mailbox saved in Settings → Connections (M38)

- credentials: one row per environment-variable name, the value encrypted with SECRETS_KEY.

Data policy: a new table only; nothing existing changes. Downgrade drops it, losing the saved
keys; environment variables still apply after that.
"""

import sqlalchemy as sa

from alembic import op

revision = "022"
down_revision = "021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "credentials",
        sa.Column("name", sa.String(64), primary_key=True),
        sa.Column("value_encrypted", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("credentials")
