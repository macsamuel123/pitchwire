"""Remove public tenders

Public tenders (027) were taken out of the product, so the deadline column on company_signals
goes. Data policy: upgrade drops stored tender deadlines; tender signals already stored stay as
ordinary signals. Downgrade adds the column back empty.
"""

import sqlalchemy as sa

from alembic import op

revision = "028"
down_revision = "027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("company_signals") as batch:
        batch.drop_column("deadline")


def downgrade() -> None:
    with op.batch_alter_table("company_signals") as batch:
        batch.add_column(sa.Column("deadline", sa.DateTime(timezone=True), nullable=True))
