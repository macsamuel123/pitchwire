"""Email verification results, one row per address (M20)

- email_verifications: the latest check of an address (valid, accept_all, invalid, unknown),
  which provider answered and when. The compliance rule require_verified_email reads it.

Data policy: a new table only; no existing data changes. Downgrade drops it, which deletes the
verification history (addresses are simply checked again).
"""

import sqlalchemy as sa

from alembic import op

revision = "011"
down_revision = "010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_verifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email", name="uq_email_verifications_email"),
    )


def downgrade() -> None:
    op.drop_table("email_verifications")
