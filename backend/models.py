import enum
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db import Base
from db_types import Embedding

# ── Enums ─────────────────────────────────────────────────────────────────────


class SignalCategory(str, enum.Enum):
    FABRIC_TRANSITION = "FABRIC_TRANSITION"
    IOT_EDGE = "IOT_EDGE"
    GOVERNANCE_GAP = "GOVERNANCE_GAP"
    GENERAL_MSFT = "GENERAL_MSFT"


class LeadStatus(str, enum.Enum):
    NEW = "NEW"
    FILTERED = "FILTERED"
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SENT = "SENT"


class VideoStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    READY = "READY"
    FAILED = "FAILED"


class DeckStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    GENERATING = "GENERATING"
    READY = "READY"
    FAILED = "FAILED"


class OutreachStatus(str, enum.Enum):
    PENDING = "PENDING"
    SCHEDULED = "SCHEDULED"
    SENT = "SENT"
    BOUNCED = "BOUNCED"


# ── Core tables ───────────────────────────────────────────────────────────────


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    # Job posting
    company_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    job_title: Mapped[str] = mapped_column(String(255), nullable=False)
    job_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    raw_jd: Mapped[str | None] = mapped_column(Text, nullable=True)
    tech_stack: Mapped[Any] = mapped_column(JSON, default=list)

    # Signal classification
    signal_category: Mapped[SignalCategory | None] = mapped_column(
        Enum(SignalCategory), default=SignalCategory.GENERAL_MSFT
    )
    is_recruiter: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    pain_point_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Pipeline
    draft_pitch_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[LeadStatus] = mapped_column(
        Enum(LeadStatus), default=LeadStatus.DRAFT, nullable=False, index=True
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Contact (denormalised snapshot for speed — full record in contact_intel)
    contact_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_title: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Company meta (from Apollo enrichment)
    company_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    company_size: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Scoring snapshots
    data_maturity_score: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )  # 1.0 – 5.0  (DAAM)
    ai_readiness_score: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0 – 100

    # Vector embedding of the raw JD (text-embedding-3-small, 1536 dims)
    jd_embedding: Mapped[Any] = mapped_column(Embedding(1536), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Relationships
    contact_intel: Mapped["ContactIntel | None"] = relationship(
        "ContactIntel", back_populates="lead", uselist=False
    )
    video_assets: Mapped[list["VideoAsset"]] = relationship("VideoAsset", back_populates="lead")
    pitch_decks: Mapped[list["PitchDeck"]] = relationship("PitchDeck", back_populates="lead")
    maturity_assessments: Mapped[list["MaturityAssessment"]] = relationship(
        "MaturityAssessment", back_populates="lead"
    )
    ai_readiness_scores: Mapped[list["AIReadinessScore"]] = relationship(
        "AIReadinessScore", back_populates="lead"
    )
    outreach_items: Mapped[list["Outreach"]] = relationship("Outreach", back_populates="lead")


class Capability(Base):
    __tablename__ = "capabilities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    asset_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tech_tags: Mapped[Any] = mapped_column(JSON, default=list)
    asset_type: Mapped[str | None] = mapped_column(String(64), default="case_study")
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    client_industry: Mapped[str | None] = mapped_column(String(128), nullable=True)
    signal_match: Mapped[Any] = mapped_column(JSON, default=list)
    duration_weeks: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # pgvector — replaces previous JSON column
    vector_embedding: Mapped[Any] = mapped_column(Embedding(1536), nullable=True)

    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)


class OutreachSequence(Base):
    __tablename__ = "outreach_sequences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # steps: [{day_offset: int, subject_template: str, body_template: str}]
    steps: Mapped[Any] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)

    outreach_items: Mapped[list["Outreach"]] = relationship("Outreach", back_populates="sequence")


class Outreach(Base):
    __tablename__ = "outreach"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(Integer, ForeignKey("leads.id"), nullable=False)
    sequence_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("outreach_sequences.id"), nullable=True
    )
    draft_text: Mapped[str] = mapped_column(Text, nullable=False)

    outreach_status: Mapped[OutreachStatus] = mapped_column(
        Enum(OutreachStatus), default=OutreachStatus.PENDING, nullable=False
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    opened: Mapped[bool | None] = mapped_column(Boolean, default=False)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    clicked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    video_asset_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("video_assets.id"), nullable=True
    )
    deck_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("pitch_decks.id"), nullable=True
    )

    matched_capability_ids: Mapped[Any] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="outreach_items")
    sequence: Mapped["OutreachSequence | None"] = relationship(
        "OutreachSequence", back_populates="outreach_items"
    )
    video_asset: Mapped["VideoAsset | None"] = relationship("VideoAsset")
    deck: Mapped["PitchDeck | None"] = relationship("PitchDeck")


# ── Enrichment tables ─────────────────────────────────────────────────────────


class ContactIntel(Base):
    __tablename__ = "contact_intel"
    __table_args__ = (UniqueConstraint("lead_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(Integer, ForeignKey("leads.id"), nullable=False)
    source: Mapped[str | None] = mapped_column(
        String(64), default="apollo"
    )  # apollo | hunter | manual

    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0.0 – 1.0
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    seniority: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )  # director / vp / c_suite
    department: Mapped[str | None] = mapped_column(String(128), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    raw_payload: Mapped[Any] = mapped_column(JSON, nullable=True)  # full Apollo/Hunter response

    enriched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="contact_intel")


# ── Media tables ──────────────────────────────────────────────────────────────


class VideoAsset(Base):
    __tablename__ = "video_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(Integer, ForeignKey("leads.id"), nullable=False)
    provider: Mapped[str | None] = mapped_column(
        String(64), default="heygen"
    )  # heygen | synthesia | d-id
    provider_video_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[VideoStatus] = mapped_column(
        Enum(VideoStatus), default=VideoStatus.QUEUED, nullable=False
    )

    script_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    avatar_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    video_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="video_assets")


class PitchDeck(Base):
    __tablename__ = "pitch_decks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(Integer, ForeignKey("leads.id"), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(64), default="gamma")  # graph | gamma
    status: Mapped[DeckStatus] = mapped_column(
        Enum(DeckStatus), default=DeckStatus.DRAFT, nullable=False
    )

    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    slide_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deck_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    onedrive_item_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )  # MS Graph only
    outline: Mapped[Any] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="pitch_decks")


# ── Blacklist ─────────────────────────────────────────────────────────────────


class Blacklist(Base):
    __tablename__ = "blacklist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    type: Mapped[str | None] = mapped_column(
        String(64), default="company"
    )  # company | keyword | domain
    added_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


# ── Assessment tables ─────────────────────────────────────────────────────────


class MaturityAssessment(Base):
    """7-dimension Microsoft DAAM model (1–5 scale per dimension)."""

    __tablename__ = "maturity_assessments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(Integer, ForeignKey("leads.id"), nullable=False)

    # dimension_scores: {data_strategy, data_governance, data_architecture,
    #                    data_culture, data_quality, analytics_capability, ai_ml_adoption}
    dimension_scores: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    overall_score: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )  # weighted avg 1.0–5.0
    maturity_level: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1–5
    maturity_label: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )  # Initial/Developing/Defined/Managed/Optimised
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    assessed_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="maturity_assessments")


class AIReadinessScore(Base):
    """6-dimension AI readiness extracted from JD signals (0–100 per dimension)."""

    __tablename__ = "ai_readiness_scores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(Integer, ForeignKey("leads.id"), nullable=False)

    # dimension_scores: {data_infrastructure, ai_tooling_signals, talent_signals,
    #                    cloud_adoption, governance_readiness, experimentation_culture}
    dimension_scores: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    overall_score: Mapped[float | None] = mapped_column(Float, nullable=True)  # 0–100
    readiness_tier: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )  # Low / Medium / High / Leader
    signals_found: Mapped[Any] = mapped_column(JSON, default=list)  # list of matched keywords

    scored_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="ai_readiness_scores")


# ── Cost tracking (M2) ────────────────────────────────────────────────────────


class Run(Base):
    """One user action (``api:<endpoint>``) or scheduled job (``cron:<job>``)."""

    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LlmUsage(Base):
    """One LLM or embedding call. Cost is integer micro-dollars."""

    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer, ForeignKey("runs.id"), nullable=False)
    feature: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    cost_micros: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ApiUsage(Base):
    """One job-board, enrichment or other non-LLM HTTP call."""

    __tablename__ = "api_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer, ForeignKey("runs.id"), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    feature: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
