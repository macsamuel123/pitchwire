"""Remove the video and Graph/OneDrive deck features (M8, decision 7)

Drops the video_assets table, outreach.video_asset_id and pitch_decks.onedrive_item_id, and makes
"claude" the default deck provider.

Data policy: video jobs, their links from outreach rows and OneDrive item ids are deleted on
upgrade. Every other row and column in outreach and pitch_decks is kept. Downgrade recreates the
table and columns empty (NULL); the deleted data does not come back.

Revision ID: 005
Revises: 004
Create Date: 2026-12-13
"""

import sqlalchemy as sa

from alembic import op

revision = "005"
down_revision = "004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("outreach") as batch:
        batch.drop_column("video_asset_id")
    op.drop_table("video_assets")
    with op.batch_alter_table("pitch_decks") as batch:
        batch.drop_column("onedrive_item_id")
        batch.alter_column(
            "provider", existing_type=sa.String(64), server_default="claude", existing_nullable=True
        )


def downgrade() -> None:
    op.create_table(
        "video_assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column("provider", sa.String(64), server_default="heygen"),
        sa.Column("provider_video_id", sa.String(255), nullable=True),
        sa.Column("status", sa.String(32), server_default="QUEUED", nullable=False),
        sa.Column("script_text", sa.Text(), nullable=True),
        sa.Column("avatar_id", sa.String(255), nullable=True),
        sa.Column("video_url", sa.String(512), nullable=True),
        sa.Column("thumbnail_url", sa.String(512), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
    )
    with op.batch_alter_table("outreach") as batch:
        batch.add_column(sa.Column("video_asset_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_outreach_video_asset_id", "video_assets", ["video_asset_id"], ["id"]
        )
    with op.batch_alter_table("pitch_decks") as batch:
        batch.add_column(sa.Column("onedrive_item_id", sa.String(255), nullable=True))
        batch.alter_column(
            "provider", existing_type=sa.String(64), server_default="gamma", existing_nullable=True
        )
