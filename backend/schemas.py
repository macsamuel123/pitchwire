from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from models import (
    DeckStatus,
    LeadStatus,
    OutreachStatus,
)

# ── Lead ──────────────────────────────────────────────────────────────────────


class LeadBase(BaseModel):
    company_name: str
    job_title: str
    job_url: Optional[str] = None
    source: str = "manual"
    tech_stack: List[str] = []
    signal_category: Optional[str] = None  # a signal key from signals.yaml
    is_recruiter: bool = False
    pain_point_summary: Optional[str] = None
    draft_pitch_text: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_title: Optional[str] = None
    company_domain: Optional[str] = None
    company_size: Optional[str] = None
    engagement: Optional[str] = None  # contract | outreach, from a web search lane (M60)
    lane: Optional[str] = None


class LeadCreate(LeadBase):
    """New leads always start as DRAFT: status is not an input (INV-9)."""

    raw_jd: Optional[str] = None


class LeadUpdate(BaseModel):
    """Editable fields. Status changes only through approve, reject and the sender."""

    company_name: Optional[str] = None
    job_title: Optional[str] = None
    job_url: Optional[str] = None
    tech_stack: Optional[List[str]] = None
    signal_category: Optional[str] = None
    pain_point_summary: Optional[str] = None
    draft_pitch_text: Optional[str] = None
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_title: Optional[str] = None
    company_domain: Optional[str] = None
    company_size: Optional[str] = None


class LeadRead(LeadBase):
    id: int
    status: LeadStatus
    rejection_reason: Optional[str] = None
    # Buying signals on the company (M49): warmth 0-100, filled in by the leads router.
    warmth: Optional[int] = None
    signal_kinds: List[str] = []
    signal_count: int = 0
    created_at: datetime
    updated_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class CaseStudyMatchRead(BaseModel):
    capability_id: int
    rank: int
    similarity_milli: int  # cosine or tag-overlap similarity, in thousandths
    title: str
    url: Optional[str] = None
    outcome: Optional[str] = None


class ScoreDimension(BaseModel):
    key: str
    label: str
    score: int


class ScoreGap(BaseModel):
    key: str
    recommendation: str


class LeadScoreRead(BaseModel):
    pack_id: str
    pack_name: str
    dimensions: List[ScoreDimension]
    total: int  # 0-100
    tier: str
    gaps: List[ScoreGap] = []


class LeadStageRead(BaseModel):
    stage: str
    status: str  # pending | done | skipped | failed
    error: Optional[str] = None
    updated_at: Optional[datetime] = None
    retryable: bool = False


class LeadPage(BaseModel):
    items: List[LeadRead]
    total: int
    limit: int
    offset: int


class EmailVerificationRead(BaseModel):
    model_config = {"from_attributes": True}

    email: str
    status: str  # valid | accept_all | invalid | unknown
    verified_at: datetime


class LeadImportResult(BaseModel):
    created: int
    skipped_duplicates: int
    rejected: List[Dict[str, Any]]
    run_id: Optional[int] = None


class ConversationMessageRead(BaseModel):
    id: int
    direction: str  # "out" | "in"
    author: str
    body: str
    at: Optional[datetime] = None


class ConversationRead(BaseModel):
    lead_id: int
    company_name: str
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    stage: str
    draft_reply: Optional[str] = None
    last_message_at: Optional[datetime] = None
    last_message_snippet: str = ""
    thread: List[ConversationMessageRead] = []


class StageIn(BaseModel):
    stage: str


class ReplyApproveIn(BaseModel):
    body: str  # the operator-approved (possibly edited) reply text


class EvalLabelRead(BaseModel):
    model_config = {"from_attributes": True}

    expected_tier: str
    expected_signal: str


class EvalLabelIn(BaseModel):
    expected_tier: str
    expected_signal: str


class LeadDetail(LeadRead):
    case_study_matches: List[CaseStudyMatchRead] = []
    score: Optional[LeadScoreRead] = None
    stages: List[LeadStageRead] = []
    contact_country: Optional[str] = None  # ISO 3166-1 alpha-2
    blacklisted_as: Optional[str] = None  # the blacklist entry this company matches, if any
    email_verification: Optional[EmailVerificationRead] = None  # for contact_email (M20)
    eval_label: Optional[EvalLabelRead] = None  # the operator's correct answer (M65)


class LeadRejectRequest(BaseModel):
    reason: Optional[str] = None


class LeadActionResponse(BaseModel):
    id: int
    status: LeadStatus
    message: str


class PipelineStats(BaseModel):
    draft: int = 0
    approved: int = 0
    rejected: int = 0
    sent: int = 0
    total: int = 0
    # Postings the noise gate kept out (M30): they never became leads.
    filtered: int = 0


# ── Capability ────────────────────────────────────────────────────────────────


class CapabilityBase(BaseModel):
    asset_name: str
    description: Optional[str] = None
    tech_tags: List[str] = []
    asset_type: str = "case_study"
    url: Optional[str] = None
    client_industry: Optional[str] = None
    signal_match: List[str] = []
    duration_weeks: Optional[int] = None


class CapabilityCreate(CapabilityBase):
    pass


class CapabilityRead(CapabilityBase):
    id: int
    created_at: datetime
    model_config = {"from_attributes": True}


class SimilarCapability(CapabilityRead):
    similarity: float


# ── Contact Intel ─────────────────────────────────────────────────────────────


class ContactIntelBase(BaseModel):
    lead_id: int
    source: str = "apollo"
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    email_confidence: Optional[float] = None
    title: Optional[str] = None
    linkedin_url: Optional[str] = None
    seniority: Optional[str] = None
    department: Optional[str] = None
    phone: Optional[str] = None


class ContactIntelRead(ContactIntelBase):
    id: int
    raw_payload: Optional[Dict[str, Any]] = None
    enriched_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


# ── Outreach Sequence ─────────────────────────────────────────────────────────


class OutreachSequenceBase(BaseModel):
    name: str
    description: Optional[str] = None
    steps: List[Dict[str, Any]] = []


class OutreachSequenceCreate(OutreachSequenceBase):
    pass


class OutreachSequenceRead(OutreachSequenceBase):
    id: int
    created_at: datetime
    model_config = {"from_attributes": True}


# ── Outreach ──────────────────────────────────────────────────────────────────


class OutreachBase(BaseModel):
    lead_id: int
    draft_text: str
    sequence_id: Optional[int] = None
    matched_capability_ids: List[int] = []


class OutreachCreate(OutreachBase):
    pass


class OutreachRead(OutreachBase):
    id: int
    outreach_status: OutreachStatus
    sent_at: Optional[datetime] = None
    opened: bool
    opened_at: Optional[datetime] = None
    clicked_at: Optional[datetime] = None
    replied_at: Optional[datetime] = None
    deck_id: Optional[int] = None
    created_at: datetime
    model_config = {"from_attributes": True}


# ── Pitch Deck ────────────────────────────────────────────────────────────────


class PitchDeckBase(BaseModel):
    lead_id: int
    provider: str = "claude"
    title: Optional[str] = None


class PitchDeckCreate(PitchDeckBase):
    pass


class PitchDeckRead(PitchDeckBase):
    id: int
    status: DeckStatus
    slide_count: Optional[int] = None
    deck_url: Optional[str] = None
    outline: Optional[List[Any]] = None
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


# ── Blacklist ──────────────────────────────────────────────────────────────────


class BlacklistCreate(BaseModel):
    name: str
    type: str = "company"


class NoiseGateLogRead(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    run_id: Optional[int] = None
    source: str
    company_name: str
    job_title: str
    job_url: Optional[str] = None
    reason_code: str
    reason: str
    created_at: datetime


class BlacklistRead(BaseModel):
    id: int
    name: str
    type: str
    added_at: datetime
    model_config = {"from_attributes": True}


class BlacklistCreated(BlacklistRead):
    open_lead_ids: List[int] = []  # DRAFT or APPROVED leads this entry now matches
