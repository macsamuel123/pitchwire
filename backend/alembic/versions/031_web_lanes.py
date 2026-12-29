"""Web search lanes (M60)

Adds two nullable columns to leads: engagement (contract | outreach, for leads found by a web
search lane) and lane (the lane's key from signals.yaml). Data policy: downgrade drops both
columns, so which lane found a lead and its engagement are lost; the leads themselves stay.
"""

import sqlalchemy as sa

from alembic import op

revision = "031"
down_revision = "030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("leads") as batch:
        batch.add_column(sa.Column("engagement", sa.String(16), nullable=True))
        batch.add_column(sa.Column("lane", sa.String(64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("leads") as batch:
        batch.drop_column("lane")
        batch.drop_column("engagement")
