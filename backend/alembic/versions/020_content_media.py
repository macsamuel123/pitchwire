"""Narration and video for content posts (M29)

- content_media: a narration script per blog post, its status (draft | approved | rejected |
  produced | final), and the audio and video files once made.

Data policy: a new table only; nothing existing changes. Downgrade drops it, losing the
scripts and the media files.
"""

import sqlalchemy as sa

from alembic import op

revision = "020"
down_revision = "019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "content_media",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "content_post_id",
            sa.Integer(),
            sa.ForeignKey("content_posts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("script", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("audio", sa.LargeBinary(), nullable=True),
        sa.Column("video", sa.LargeBinary(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_content_media_content_post_id", "content_media", ["content_post_id"])


def downgrade() -> None:
    op.drop_index("ix_content_media_content_post_id", table_name="content_media")
    op.drop_table("content_media")
