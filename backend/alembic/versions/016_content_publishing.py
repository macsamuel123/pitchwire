"""Publishing state for content posts (M25)

Adds published_at, published_slug and published_url to content_posts. They are set while a
version of the post is live on the site.

Data policy: new nullable columns only; existing rows keep their values and read as never
published. Downgrade drops the three columns, losing only the record of what is live (the
site's own table is not touched).
"""

import sqlalchemy as sa

from alembic import op

revision = "016"
down_revision = "015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("content_posts") as batch:
        batch.add_column(sa.Column("published_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("published_slug", sa.String(200), nullable=True))
        batch.add_column(sa.Column("published_url", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("content_posts") as batch:
        batch.drop_column("published_url")
        batch.drop_column("published_slug")
        batch.drop_column("published_at")
