"""Social posts (M28)

- social_posts: text made from an approved blog post for the configured platforms; status
  draft | approved | rejected | posting | posted | failed; the posting service's id and
  per-platform results once posted.

Data policy: a new table only; nothing existing changes. Downgrade drops it, losing the
social drafts and the record of what was posted (the posts on the networks stay).
"""

import sqlalchemy as sa

from alembic import op

revision = "019"
down_revision = "018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "social_posts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "content_post_id",
            sa.Integer(),
            sa.ForeignKey("content_posts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("platforms", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("provider_post_id", sa.String(200), nullable=True),
        sa.Column("results", sa.JSON(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_social_posts_content_post_id", "social_posts", ["content_post_id"])


def downgrade() -> None:
    op.drop_index("ix_social_posts_content_post_id", table_name="social_posts")
    op.drop_table("social_posts")
