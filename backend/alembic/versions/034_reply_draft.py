"""Reply draft (M67)

Adds leads.reply_draft: a drafted reply to a warm inbound message, waiting for the operator to
approve. Cleared once sent.

Data policy: downgrade drops the column, losing any unsent drafts; leads and their messages are
untouched, and drafts can be regenerated from the inbound reply.
"""

import sqlalchemy as sa

from alembic import op

revision = "034"
down_revision = "033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("leads", sa.Column("reply_draft", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("leads", "reply_draft")
