import enum
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db import Base
from db_types import Embedding
from tenancy import Tenant
from tenancy import current as current_workspace

# ── Enums ─────────────────────────────────────────────────────────────────────


class LeadStatus(str, enum.Enum):
    """The only lead statuses (BRD state machine). Change them only via services.lead_status."""

    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SENT = "SENT"


class DeckStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    GENERATING = "GENERATING"
    READY = "READY"
    FAILED = "FAILED"


class OutreachStatus(str, enum.Enum):
    PENDING = "PENDING"  # a draft (a follow-up waiting for approval)
    APPROVED = "APPROVED"  # approved; sent next, or blocked by the gate and kept for a retry
    SCHEDULED = "SCHEDULED"
    SENT = "SENT"
    BOUNCED = "BOUNCED"
    CANCELLED = "CANCELLED"  # a follow-up draft dropped because its sequence stopped


# ── Core tables ───────────────────────────────────────────────────────────────


class Workspace(Base):
    """One company using Pitchwire (M39). Every tenant row points at one."""

    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Lead(Tenant, Base):
    __tablename__ = "leads"
    __table_args__ = (Index("uq_leads_dedupe_key", "workspace_id", "dedupe_key", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    # Job posting
    company_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    job_title: Mapped[str] = mapped_column(String(255), nullable=False)
    job_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source: Mapped[str] = mapped_column(String(64), default="manual", nullable=False)
    raw_jd: Mapped[str | None] = mapped_column(Text, nullable=True)
    tech_stack: Mapped[Any] = mapped_column(JSON, default=list)

    # Signal classification
    # A signal key from signals.yaml. Keys the active config doesn't know render as its fallback.
    signal_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Normalised company name + job URL; unique, so a re-ingested posting creates no new lead.
    dedupe_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # Set for leads a web search lane found (M60): contract | outreach, and the lane's key.
    engagement: Mapped[str | None] = mapped_column(String(16), nullable=True)
    lane: Mapped[str | None] = mapped_column(String(64), nullable=True)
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

    # Vector embedding of the raw JD (text-embedding-3-small, 1536 dims)
    jd_embedding: Mapped[Any] = mapped_column(Embedding(1536), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    # Follow-ups (M21): set once the sequence stops (replied, suppressed, bounced, operator).
    sequence_stopped_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sequence_stopped_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # The conversation stage shown in the inbox (M61), separate from the lead status machine
    # (INV-9). Null means derive it from the data (sent / replied / no_reply); a value set by the
    # operator (in_conversation, meeting_booked, won, lost, …) overrides the derivation.
    conversation_stage: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # A drafted reply to a warm inbound message, waiting for the operator to approve (M67). It is
    # screened like any model draft; cleared once sent. Never sent without approval.
    reply_draft: Mapped[str | None] = mapped_column(Text, nullable=True)
    # An out-of-office reply (M22) holds the next follow-up until this time.
    followups_resume_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    contact_intel: Mapped["ContactIntel | None"] = relationship(
        "ContactIntel", back_populates="lead", uselist=False
    )
    pitch_decks: Mapped[list["PitchDeck"]] = relationship("PitchDeck", back_populates="lead")
    outreach_items: Mapped[list["Outreach"]] = relationship("Outreach", back_populates="lead")


class Capability(Tenant, Base):
    __tablename__ = "capabilities"
    __table_args__ = (
        UniqueConstraint("workspace_id", "external_id", name="uq_capabilities_external_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    asset_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    tech_tags: Mapped[Any] = mapped_column(JSON, default=list)
    asset_type: Mapped[str | None] = mapped_column(String(64), default="case_study")
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    client_industry: Mapped[str | None] = mapped_column(String(128), nullable=True)
    signal_match: Mapped[Any] = mapped_column(JSON, default=list)
    # Case-study id from case_studies.json; NULL for capabilities added in the UI (M10).
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    outcome: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_weeks: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # pgvector — replaces previous JSON column
    vector_embedding: Mapped[Any] = mapped_column(Embedding(1536), nullable=True)

    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)


class OutreachSequence(Tenant, Base):
    __tablename__ = "outreach_sequences"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name", name="uq_outreach_sequences_ws_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # steps: [{day_offset: int, subject_template: str, body_template: str}]
    steps: Mapped[Any] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)

    outreach_items: Mapped[list["Outreach"]] = relationship("Outreach", back_populates="sequence")


class Outreach(Tenant, Base):
    __tablename__ = "outreach"
    __table_args__ = (
        Index(
            "uq_outreach_lead_followup_step",
            "lead_id",
            "step",
            unique=True,
            sqlite_where=text("step > 0"),
            postgresql_where=text("step > 0"),
        ),
    )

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

    deck_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("pitch_decks.id"), nullable=True
    )

    # Threading (M21): step 0 is the first email, 1.. the follow-ups.
    step: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    to_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    subject: Mapped[str | None] = mapped_column(String(512), nullable=True)
    thread_subject: Mapped[str | None] = mapped_column(String(512), nullable=True)
    message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    stopped_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)

    matched_capability_ids: Mapped[Any] = mapped_column(JSON, default=list)

    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="outreach_items")
    sequence: Mapped["OutreachSequence | None"] = relationship(
        "OutreachSequence", back_populates="outreach_items"
    )
    deck: Mapped["PitchDeck | None"] = relationship("PitchDeck")


# ── Enrichment tables ─────────────────────────────────────────────────────────


class ContactIntel(Tenant, Base):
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
    # ISO 3166-1 alpha-2, upper case, from the enrichment provider; NULL when it gave none (M14)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    raw_payload: Mapped[Any] = mapped_column(JSON, nullable=True)  # full Apollo/Hunter response

    enriched_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="contact_intel")


# ── Media tables ──────────────────────────────────────────────────────────────


class PitchDeck(Tenant, Base):
    __tablename__ = "pitch_decks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    lead_id: Mapped[int] = mapped_column(Integer, ForeignKey("leads.id"), nullable=False)
    provider: Mapped[str | None] = mapped_column(String(64), default="claude")  # claude | upload
    status: Mapped[DeckStatus] = mapped_column(
        Enum(DeckStatus), default=DeckStatus.DRAFT, nullable=False
    )

    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    slide_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deck_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    outline: Mapped[Any] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime | None] = mapped_column(DateTime, default=datetime.utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    lead: Mapped["Lead"] = relationship("Lead", back_populates="pitch_decks")


# ── Blacklist ─────────────────────────────────────────────────────────────────


class Blacklist(Tenant, Base):
    __tablename__ = "blacklist"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    type: Mapped[str | None] = mapped_column(
        String(64), default="company"
    )  # company | keyword | domain
    added_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)


# ── Scoring (M11) ─────────────────────────────────────────────────────────────


class LeadScore(Tenant, Base):
    """A lead's score under one scoring pack from scoring.yaml. Dimension keys come from config."""

    __tablename__ = "lead_scores"
    __table_args__ = (UniqueConstraint("lead_id", "pack_id", name="uq_lead_scores_lead_pack"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pack_id: Mapped[str] = mapped_column(String(64), nullable=False)
    dimension_scores: Mapped[Any] = mapped_column(JSON, nullable=False)  # {key: int}
    total: Mapped[int] = mapped_column(Integer, nullable=False)  # 0-100
    tier: Mapped[str] = mapped_column(String(64), nullable=False)
    scored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LeadStage(Tenant, Base):
    """Progress of one pipeline stage for one lead (scoring from M11; the rest from M14)."""

    __tablename__ = "lead_stages"
    __table_args__ = (UniqueConstraint("lead_id", "stage", name="uq_lead_stages_lead_stage"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # pending|done|skipped|failed
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# ── Cost tracking (M2) ────────────────────────────────────────────────────────


class Run(Tenant, Base):
    """One user action (``api:<endpoint>``) or scheduled job (``cron:<job>``)."""

    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    summary: Mapped[Any] = mapped_column(JSON, nullable=True)  # search-run counts (M12)


class LlmUsage(Tenant, Base):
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
    # M55: the tier the router chose and why (null for embeddings and older rows).
    tier: Mapped[str | None] = mapped_column(String(16), nullable=True)
    route_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)


class GuardEvent(Tenant, Base):
    """Untrusted text the security screen held before it reached a model (M55). One row per
    distinct text (by SHA-256); a person allows or blocks it."""

    __tablename__ = "guard_events"
    __table_args__ = (UniqueConstraint("workspace_id", "text_hash", name="uq_guard_events_text"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    feature: Mapped[str] = mapped_column(String(64), nullable=False)
    text_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    reasons: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    excerpt: Mapped[str] = mapped_column(Text, nullable=False)  # masked, at most 300 chars
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # held | allowed | blocked
    hits: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    session_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ApiUsage(Tenant, Base):
    """One job-board, enrichment or other non-LLM HTTP call."""

    __tablename__ = "api_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer, ForeignKey("runs.id"), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    feature: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LeadCaseStudyMatch(Tenant, Base):
    """A case study matched to a lead by services/matcher.py, best first (rank 1)."""

    __tablename__ = "lead_case_study_matches"
    __table_args__ = (UniqueConstraint("lead_id", "rank", name="uq_lead_case_study_matches_rank"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    capability_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("capabilities.id", ondelete="CASCADE"), nullable=False
    )
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    similarity_milli: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    capability: Mapped[Capability] = relationship("Capability")


# ── Search (M12) ──────────────────────────────────────────────────────────────


class SearchQueryOverride(Tenant, Base):
    """Operator search queries; when any exist they replace the queries built from config."""

    __tablename__ = "search_query_overrides"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    query: Mapped[str] = mapped_column(String(255), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class NoiseGateLog(Tenant, Base):
    """A posting that never became a lead: gated, excluded or a competitor, with the reason."""

    __tablename__ = "noise_gate_log"
    __table_args__ = (Index("ix_noise_gate_log_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("runs.id"), nullable=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    job_title: Mapped[str] = mapped_column(String(255), nullable=False)
    job_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    reason_code: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class LeadEvent(Tenant, Base):
    """Every status change and draft reset of a lead (M14)."""

    __tablename__ = "lead_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(32), nullable=False)  # status_change | draft_reset
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# ── Compliance (M15) ──────────────────────────────────────────────────────────


class Suppression(Tenant, Base):
    """An address or a whole domain that is never sent to (unsubscribes and manual entries)."""

    __tablename__ = "suppressions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "email", "domain", name="uq_suppressions_email_domain"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True, index=True)
    domain: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)  # unsubscribe | manual
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ComplianceAudit(Tenant, Base):
    """One row per rule per send attempt, passed or blocked (INV-10)."""

    __tablename__ = "compliance_audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_id: Mapped[str] = mapped_column(String(128), nullable=False)
    region: Mapped[str] = mapped_column(String(16), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    outreach_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("outreach.id"), nullable=True
    )


class EmailVerification(Tenant, Base):
    """The latest check of one address (M20). Status: valid | accept_all | invalid | unknown."""

    __tablename__ = "email_verifications"
    __table_args__ = (
        UniqueConstraint("workspace_id", "email", name="uq_email_verifications_email"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)  # stored lower case
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class InboxMessage(Tenant, Base):
    """A message read from the sending mailbox (M22). Unmatched ones have no lead."""

    __tablename__ = "inbox_messages"
    __table_args__ = (
        UniqueConstraint("workspace_id", "message_id", name="uq_inbox_messages_message_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[str] = mapped_column(String(512), nullable=False)
    from_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    subject: Mapped[str | None] = mapped_column(String(512), nullable=True)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    lead_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    outreach_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("outreach.id", ondelete="SET NULL"), nullable=True
    )
    # interested | referral | not_now | objection | out_of_office | unsubscribe | bounce | other
    category: Mapped[str | None] = mapped_column(String(32), nullable=True)
    category_source: Mapped[str | None] = mapped_column(
        String(16), nullable=True
    )  # rule|ai|operator
    needs_review: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ResearchBrief(Tenant, Base):
    """One research agent run for a lead (M23). Only an approved brief reaches the pitch."""

    __tablename__ = "research_briefs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # draft|approved|rejected
    # {summary, angle, claims: [{text, source_url}], case_study_id}
    brief: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    # [{tool, argument, result_chars, refused}]
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False)
    partial: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0", nullable=False
    )
    cost_micros: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ContentPost(Tenant, Base):
    """A drafted piece of content (M24). Only a person moves it from draft to approved."""

    __tablename__ = "content_posts"
    __table_args__ = (UniqueConstraint("workspace_id", "slug", name="uq_content_posts_slug"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # blog
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # draft|approved|rejected
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    body_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # M25: the live copy on the site. published_slug is set while a version is live, even after
    # an edit sends the post back to draft (the site keeps the last published version).
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    published_slug: Mapped[str | None] = mapped_column(String(200), nullable=True)
    published_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # M26: issues the verification pass found ([{kind, quote, note}]); None means not checked.
    checks: Mapped[list[dict[str, str]] | None] = mapped_column(JSON, nullable=True)


class ContentTopic(Tenant, Base):
    """A topic proposed from web research (M26). Accepted topics join the rotation."""

    __tablename__ = "content_topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # proposed|accepted|rejected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ContentSlot(Tenant, Base):
    """A planned post (M27): a date, a topic and a headline a person approves before writing."""

    __tablename__ = "content_slots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    due_on: Mapped[date] = mapped_column(Date, nullable=False)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    headline: Mapped[str] = mapped_column(Text, nullable=False)
    angle: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False
    )  # proposed|approved|rejected|written
    post_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("content_posts.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SocialPost(Tenant, Base):
    """A social post made from an approved blog post (M28), approved again before posting."""

    __tablename__ = "social_posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    content_post_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("content_posts.id", ondelete="CASCADE"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    platforms: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    # draft | approved | rejected | posting | posted | failed
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    provider_post_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    results: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LinkedInDm(Tenant, Base):
    """A LinkedIn message for a lead's contact (M51). LinkedIn's API can't send messages, so a
    person sends it by hand and marks it sent; the lead's own status is not touched."""

    __tablename__ = "linkedin_dms"
    __table_args__ = (UniqueConstraint("workspace_id", "lead_id", name="uq_linkedin_dms_lead"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    profile_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # draft | sent
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WebhookToken(Tenant, Base):
    """A workspace's secret for an inbound webhook (M51: post engagers from Trigify or similar).
    Only the SHA-256 of the secret is stored; the secret is shown once, when it is made."""

    __tablename__ = "webhook_tokens"
    __table_args__ = (UniqueConstraint("workspace_id", "kind", name="uq_webhook_tokens_kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # engagers
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    hint: Mapped[str] = mapped_column(String(8), nullable=False)  # last four characters
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ContentMedia(Tenant, Base):
    """Narration and video for an approved blog post (M29).

    The script is approved before any audio is paid for; editing it clears the audio and the
    video, and the finished video is approved last."""

    __tablename__ = "content_media"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    content_post_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("content_posts.id", ondelete="CASCADE"), nullable=False
    )
    script: Mapped[str] = mapped_column(Text, nullable=False)
    # draft | approved | rejected | produced | final
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    audio: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    video: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class CompanySignal(Tenant, Base):
    """One buying event at a company (M49): a job posting, funding round, new technology, new
    leader or news. Signals on one company add up to its warmth, each fading with a half-life."""

    __tablename__ = "company_signals"
    __table_args__ = (
        UniqueConstraint("workspace_id", "dedupe_key", name="uq_company_signals_dedupe_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    company_key: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    company_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    headline: Mapped[str] = mapped_column(String(300), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Post engagement only (M51): the person who engaged.
    person_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    person_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    person_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    strength: Mapped[int] = mapped_column(Integer, nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="new")
    lead_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ContentChat(Tenant, Base):
    """One conversation with the content assistant (M44)."""

    __tablename__ = "content_chats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class ContentChatMessage(Tenant, Base):
    """A message in a content-assistant chat (M44). An assistant message keeps the agent's
    steps (thought, tool, input, observation) and what it created (``refs``)."""

    __tablename__ = "content_chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    chat_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("content_chats.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    text: Mapped[str] = mapped_column(Text, nullable=False)
    steps: Mapped[Any] = mapped_column(JSON, nullable=False, default=list)
    refs: Mapped[Any] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class WorkspaceSetting(Tenant, Base):
    """One section of the settings saved in the dashboard (M33): brand, company, targeting,
    scoring, or setup. The value is JSON laid over the config files when they load."""

    __tablename__ = "workspace_settings"

    workspace_id: Mapped[int] = mapped_column(  # type: ignore[assignment]
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        primary_key=True,
        default=current_workspace,
    )
    section: Mapped[str] = mapped_column(String(32), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Credential(Tenant, Base):
    """An API key or mailbox setting saved in Settings → Connections (M38), encrypted with
    SECRETS_KEY. ``name`` is the environment variable it overrides."""

    __tablename__ = "credentials"

    workspace_id: Mapped[int] = mapped_column(  # type: ignore[assignment]
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        primary_key=True,
        default=current_workspace,
    )
    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class EvalLabel(Tenant, Base):
    """The operator's correct answer for one lead (M65): the tier and signal it should get.

    Collected by reviewing leads in the dashboard, so the eval set builds itself instead of being
    hand-written in eval/leads.jsonl. The eval harness reads these alongside the config file.
    """

    __tablename__ = "eval_labels"

    workspace_id: Mapped[int] = mapped_column(  # type: ignore[assignment]
        Integer,
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        primary_key=True,
        default=current_workspace,
    )
    lead_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("leads.id", ondelete="CASCADE"), primary_key=True
    )
    expected_tier: Mapped[str] = mapped_column(String(64), nullable=False)
    expected_signal: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
