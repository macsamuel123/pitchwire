"""Content assistant chats (M44)

New tables content_chats and content_chat_messages, both per workspace (foreign key to
workspaces, cascade). Data policy: downgrade drops both tables and every saved chat with them.
"""

import sqlalchemy as sa

from alembic import op

revision = "025"
down_revision = "024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "content_chats",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Integer(),
            sa.ForeignKey(
                "workspaces.id", ondelete="CASCADE", name="fk_content_chats_workspace_id"
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_content_chats_workspace_id", "content_chats", ["workspace_id"])
    op.create_table(
        "content_chat_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.Integer(),
            sa.ForeignKey(
                "workspaces.id", ondelete="CASCADE", name="fk_content_chat_messages_workspace_id"
            ),
            nullable=False,
        ),
        sa.Column(
            "chat_id",
            sa.Integer(),
            sa.ForeignKey("content_chats.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("refs", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_content_chat_messages_workspace_id", "content_chat_messages", ["workspace_id"]
    )
    op.create_index("ix_content_chat_messages_chat_id", "content_chat_messages", ["chat_id"])


def downgrade() -> None:
    op.drop_table("content_chat_messages")
    op.drop_table("content_chats")
