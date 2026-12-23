"""Public tenders (M50)

Adds a nullable deadline column to company_signals, for when a tender closes. Data policy:
downgrade drops the column, so stored tender deadlines are lost; the signals themselves stay.
"""

import sqlalchemy as sa

from alembic import op

revision = "027"
down_revision = "026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("company_signals") as batch:
        batch.add_column(sa.Column("deadline", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("company_signals") as batch:
        batch.drop_column("deadline")
