"""Content calendar posts (M24)

- content_posts: one row per drafted piece of content. kind is "blog" for now; status is
  draft | approved | rejected; slug is unique; warnings lists banned phrases found in the
  text (approval is blocked while any remain).

Data policy: a new table only; nothing existing changes. Downgrade drops it, which deletes
the posts.
"""

import sqlalchemy as sa

from alembic import op

revision = "015"
down_revision = "014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "content_posts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("topic", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("slug", sa.String(200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("body_markdown", sa.Text(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_content_posts_slug", "content_posts", ["slug"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_content_posts_slug", table_name="content_posts")
    op.drop_table("content_posts")
