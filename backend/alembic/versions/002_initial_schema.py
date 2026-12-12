"""Initial schema — all 9 tables

Revision ID: 002
Revises: 001
Create Date: 2026-04-21
"""

import sqlalchemy as sa

from alembic import op
from db_types import Embedding

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # leads
    op.create_table(
        "leads",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_name", sa.String(255), nullable=False),
        sa.Column("job_title", sa.String(255), nullable=False),
        sa.Column("job_url", sa.String(512), nullable=True),
        sa.Column("source", sa.String(64), server_default="manual", nullable=False),
        sa.Column("raw_jd", sa.Text(), nullable=True),
        sa.Column("tech_stack", sa.JSON(), server_default="[]"),
        sa.Column("signal_category", sa.String(32), server_default="GENERAL_MSFT"),
        sa.Column("is_recruiter", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("pain_point_summary", sa.Text(), nullable=True),
        sa.Column("draft_pitch_text", sa.Text(), nullable=True),
        sa.Column("status", sa.String(32), server_default="DRAFT", nullable=False),
        sa.Column("rejection_reason", sa.String(512), nullable=True),
        sa.Column("contact_name", sa.String(255), nullable=True),
        sa.Column("contact_email", sa.String(255), nullable=True),
        sa.Column("contact_title", sa.String(255), nullable=True),
        sa.Column("company_domain", sa.String(255), nullable=True),
        sa.Column("company_size", sa.String(64), nullable=True),
        sa.Column("data_maturity_score", sa.Float(), nullable=True),
        sa.Column("ai_readiness_score", sa.Float(), nullable=True),
        sa.Column("jd_embedding", Embedding(1536), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_leads_id", "leads", ["id"])
    op.create_index("ix_leads_company_name", "leads", ["company_name"])
    op.create_index("ix_leads_status", "leads", ["status"])

    # capabilities
    op.create_table(
        "capabilities",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("tech_tags", sa.JSON(), server_default="[]"),
        sa.Column("asset_type", sa.String(64), server_default="case_study"),
        sa.Column("url", sa.String(512), nullable=True),
        sa.Column("client_industry", sa.String(128), nullable=True),
        sa.Column("signal_match", sa.JSON(), server_default="[]"),
        sa.Column("duration_weeks", sa.Integer(), nullable=True),
        sa.Column("vector_embedding", Embedding(1536), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_capabilities_id", "capabilities", ["id"])

    # outreach_sequences
    op.create_table(
        "outreach_sequences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("steps", sa.JSON(), server_default="[]"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    # video_assets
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

    # pitch_decks
    op.create_table(
        "pitch_decks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column("provider", sa.String(64), server_default="gamma"),
        sa.Column("status", sa.String(32), server_default="DRAFT", nullable=False),
        sa.Column("title", sa.String(255), nullable=True),
        sa.Column("slide_count", sa.Integer(), nullable=True),
        sa.Column("deck_url", sa.String(512), nullable=True),
        sa.Column("onedrive_item_id", sa.String(255), nullable=True),
        sa.Column("outline", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
    )

    # outreach
    op.create_table(
        "outreach",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column(
            "sequence_id", sa.Integer(), sa.ForeignKey("outreach_sequences.id"), nullable=True
        ),
        sa.Column("draft_text", sa.Text(), nullable=False),
        sa.Column("outreach_status", sa.String(32), server_default="PENDING", nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("opened", sa.Boolean(), server_default=sa.false()),
        sa.Column("opened_at", sa.DateTime(), nullable=True),
        sa.Column("clicked_at", sa.DateTime(), nullable=True),
        sa.Column("replied_at", sa.DateTime(), nullable=True),
        sa.Column("video_asset_id", sa.Integer(), sa.ForeignKey("video_assets.id"), nullable=True),
        sa.Column("deck_id", sa.Integer(), sa.ForeignKey("pitch_decks.id"), nullable=True),
        sa.Column("matched_capability_ids", sa.JSON(), server_default="[]"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    # contact_intel
    op.create_table(
        "contact_intel",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column("source", sa.String(64), server_default="apollo"),
        sa.Column("first_name", sa.String(128), nullable=True),
        sa.Column("last_name", sa.String(128), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("email_confidence", sa.Float(), nullable=True),
        sa.Column("title", sa.String(255), nullable=True),
        sa.Column("linkedin_url", sa.String(512), nullable=True),
        sa.Column("seniority", sa.String(64), nullable=True),
        sa.Column("department", sa.String(128), nullable=True),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=True),
        sa.Column("enriched_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("lead_id"),
    )

    # maturity_assessments
    op.create_table(
        "maturity_assessments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column("dimension_scores", sa.JSON(), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=True),
        sa.Column("maturity_level", sa.Integer(), nullable=True),
        sa.Column("maturity_label", sa.String(64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("assessed_at", sa.DateTime(), nullable=False),
    )

    # ai_readiness_scores
    op.create_table(
        "ai_readiness_scores",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("lead_id", sa.Integer(), sa.ForeignKey("leads.id"), nullable=False),
        sa.Column("dimension_scores", sa.JSON(), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=True),
        sa.Column("readiness_tier", sa.String(32), nullable=True),
        sa.Column("signals_found", sa.JSON(), server_default="[]"),
        sa.Column("scored_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ai_readiness_scores")
    op.drop_table("maturity_assessments")
    op.drop_table("contact_intel")
    op.drop_table("outreach")
    op.drop_table("pitch_decks")
    op.drop_table("video_assets")
    op.drop_table("outreach_sequences")
    op.drop_table("capabilities")
    op.drop_table("leads")
