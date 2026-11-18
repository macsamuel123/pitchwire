import enum
from datetime import datetime
from sqlalchemy import (
    Boolean, Column, DateTime, Enum, Float, ForeignKey,
    Integer, JSON, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import relationship
from pgvector.sqlalchemy import Vector
from db import Base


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

    id = Column(Integer, primary_key=True, index=True)

    # Job posting
    company_name = Column(String(255), nullable=False, index=True)
    job_title = Column(String(255), nullable=False)
    job_url = Column(String(512), nullable=True)
    source = Column(String(64), default="manual", nullable=False)
    raw_jd = Column(Text, nullable=True)
    tech_stack = Column(JSON, default=list)

    # Signal classification
    signal_category = Column(Enum(SignalCategory), default=SignalCategory.GENERAL_MSFT)
    is_recruiter = Column(Boolean, default=False, nullable=False)
    pain_point_summary = Column(Text, nullable=True)

    # Pipeline
    draft_pitch_text = Column(Text, nullable=True)
    status = Column(Enum(LeadStatus), default=LeadStatus.DRAFT, nullable=False, index=True)
    rejection_reason = Column(String(512), nullable=True)

    # Contact (denormalised snapshot for speed — full record in contact_intel)
    contact_name = Column(String(255), nullable=True)
    contact_email = Column(String(255), nullable=True)
    contact_title = Column(String(255), nullable=True)

    # Company meta (from Apollo enrichment)
    company_domain = Column(String(255), nullable=True)
    company_size = Column(String(64), nullable=True)

    # Scoring snapshots
    data_maturity_score = Column(Float, nullable=True)   # 1.0 – 5.0  (DAAM)
    ai_readiness_score = Column(Float, nullable=True)    # 0 – 100

    # Vector embedding of the raw JD (text-embedding-3-small, 1536 dims)
    jd_embedding = Column(Vector(1536), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    contact_intel = relationship("ContactIntel", back_populates="lead", uselist=False)
    video_assets = relationship("VideoAsset", back_populates="lead")
    pitch_decks = relationship("PitchDeck", back_populates="lead")
    maturity_assessments = relationship("MaturityAssessment", back_populates="lead")
    ai_readiness_scores = relationship("AIReadinessScore", back_populates="lead")
    outreach_items = relationship("Outreach", back_populates="lead")


class Capability(Base):
    __tablename__ = "capabilities"

    id = Column(Integer, primary_key=True, index=True)
    asset_name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    tech_tags = Column(JSON, default=list)
    asset_type = Column(String(64), default="case_study")
    url = Column(String(512), nullable=True)
    client_industry = Column(String(128), nullable=True)
    signal_match = Column(JSON, default=list)
    duration_weeks = Column(Integer, nullable=True)

    # pgvector — replaces previous JSON column
    vector_embedding = Column(Vector(1536), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)


class OutreachSequence(Base):
    __tablename__ = "outreach_sequences"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, unique=True)
    description = Column(Text, nullable=True)
    # steps: [{day_offset: int, subject_template: str, body_template: str}]
    steps = Column(JSON, default=list)
    created_at = Column(DateTime, default=datetime.utcnow)

    outreach_items = relationship("Outreach", back_populates="sequence")


class Outreach(Base):
    __tablename__ = "outreach"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    sequence_id = Column(Integer, ForeignKey("outreach_sequences.id"), nullable=True)
    draft_text = Column(Text, nullable=False)

    outreach_status = Column(Enum(OutreachStatus), default=OutreachStatus.PENDING, nullable=False)
    sent_at = Column(DateTime, nullable=True)
    opened = Column(Boolean, default=False)
    opened_at = Column(DateTime, nullable=True)
    clicked_at = Column(DateTime, nullable=True)
    replied_at = Column(DateTime, nullable=True)

    video_asset_id = Column(Integer, ForeignKey("video_assets.id"), nullable=True)
    deck_id = Column(Integer, ForeignKey("pitch_decks.id"), nullable=True)

    matched_capability_ids = Column(JSON, default=list)

    created_at = Column(DateTime, default=datetime.utcnow)

    lead = relationship("Lead", back_populates="outreach_items")
    sequence = relationship("OutreachSequence", back_populates="outreach_items")
    video_asset = relationship("VideoAsset")
    deck = relationship("PitchDeck")


# ── Enrichment tables ─────────────────────────────────────────────────────────

class ContactIntel(Base):
    __tablename__ = "contact_intel"
    __table_args__ = (UniqueConstraint("lead_id"),)

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    source = Column(String(64), default="apollo")  # apollo | hunter | manual

    first_name = Column(String(128), nullable=True)
    last_name = Column(String(128), nullable=True)
    email = Column(String(255), nullable=True)
    email_confidence = Column(Float, nullable=True)  # 0.0 – 1.0
    title = Column(String(255), nullable=True)
    linkedin_url = Column(String(512), nullable=True)
    seniority = Column(String(64), nullable=True)   # director / vp / c_suite
    department = Column(String(128), nullable=True)
    phone = Column(String(32), nullable=True)
    raw_payload = Column(JSON, nullable=True)       # full Apollo/Hunter response

    enriched_at = Column(DateTime, nullable=True)

    lead = relationship("Lead", back_populates="contact_intel")


# ── Media tables ──────────────────────────────────────────────────────────────

class VideoAsset(Base):
    __tablename__ = "video_assets"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    provider = Column(String(64), default="heygen")   # heygen | synthesia | d-id
    provider_video_id = Column(String(255), nullable=True)
    status = Column(Enum(VideoStatus), default=VideoStatus.QUEUED, nullable=False)

    script_text = Column(Text, nullable=True)
    avatar_id = Column(String(255), nullable=True)
    video_url = Column(String(512), nullable=True)
    thumbnail_url = Column(String(512), nullable=True)
    duration_seconds = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    lead = relationship("Lead", back_populates="video_assets")


class PitchDeck(Base):
    __tablename__ = "pitch_decks"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)
    provider = Column(String(64), default="gamma")    # graph | gamma
    status = Column(Enum(DeckStatus), default=DeckStatus.DRAFT, nullable=False)

    title = Column(String(255), nullable=True)
    slide_count = Column(Integer, nullable=True)
    deck_url = Column(String(512), nullable=True)
    onedrive_item_id = Column(String(255), nullable=True)  # MS Graph only
    outline = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    lead = relationship("Lead", back_populates="pitch_decks")


# ── Blacklist ─────────────────────────────────────────────────────────────────

class Blacklist(Base):
    __tablename__ = "blacklist"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    type = Column(String(64), default="company")  # company | keyword | domain
    added_at = Column(DateTime, default=datetime.utcnow, nullable=False)


# ── Assessment tables ─────────────────────────────────────────────────────────

class MaturityAssessment(Base):
    """7-dimension Microsoft DAAM model (1–5 scale per dimension)."""
    __tablename__ = "maturity_assessments"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)

    # dimension_scores: {data_strategy, data_governance, data_architecture,
    #                    data_culture, data_quality, analytics_capability, ai_ml_adoption}
    dimension_scores = Column(JSON, nullable=False, default=dict)
    overall_score = Column(Float, nullable=True)       # weighted avg 1.0–5.0
    maturity_level = Column(Integer, nullable=True)    # 1–5
    maturity_label = Column(String(64), nullable=True) # Initial/Developing/Defined/Managed/Optimised
    notes = Column(Text, nullable=True)

    assessed_at = Column(DateTime, default=datetime.utcnow)

    lead = relationship("Lead", back_populates="maturity_assessments")


class AIReadinessScore(Base):
    """6-dimension AI readiness extracted from JD signals (0–100 per dimension)."""
    __tablename__ = "ai_readiness_scores"

    id = Column(Integer, primary_key=True, index=True)
    lead_id = Column(Integer, ForeignKey("leads.id"), nullable=False)

    # dimension_scores: {data_infrastructure, ai_tooling_signals, talent_signals,
    #                    cloud_adoption, governance_readiness, experimentation_culture}
    dimension_scores = Column(JSON, nullable=False, default=dict)
    overall_score = Column(Float, nullable=True)       # 0–100
    readiness_tier = Column(String(32), nullable=True) # Low / Medium / High / Leader
    signals_found = Column(JSON, default=list)         # list of matched keywords

    scored_at = Column(DateTime, default=datetime.utcnow)

    lead = relationship("Lead", back_populates="ai_readiness_scores")
