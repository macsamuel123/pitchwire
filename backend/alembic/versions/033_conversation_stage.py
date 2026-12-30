"""Conversation stage (M61)

Adds leads.conversation_stage: the inbox stage the operator sets (in_conversation, meeting_booked,
won, lost, …), separate from the lead status machine. Null means derive it from the data.

Data policy: downgrade drops the column, losing any operator-set stages; the leads and their
outreach/replies are untouched, and stages fall back to being derived.
"""

import sqlalchemy as sa

from alembic import op

revision = "033"
down_revision = "032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("leads", sa.Column("conversation_stage", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("leads", "conversation_stage")
