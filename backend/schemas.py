from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from models import (
    DeckStatus,
    LeadStatus,
    OutreachStatus,
    SignalCategory,
    VideoStatus,
)

# ── Lead ──────────────────────────────────────────────────────────────────────


class LeadBase(BaseModel):
    company_name: str
    job_title: str
    job_url: Optional[str] = None
    source: str = "manual"
    tech_stack: List[str] = []
    signal_category: SignalCategory = SignalCategory.GENERAL_MSFT
    is_recruiter: bool = False
    pain_point_summary: Optional[str] = None
    draft_pitch_text: Optional[str] = None
    status: LeadStatus = LeadStatus.DRAFT
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_title: Optional[str] = None
    company_domain: Optional[str] = None
    company_size: Optional[str] = None
    data_maturity_score: Optional[float] = None
    ai_readiness_score: Optional[float] = None


class LeadCreate(LeadBase):
    raw_jd: Optional[str] = None


class LeadRead(LeadBase):
    id: int
    rejection_reason: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class LeadRejectRequest(BaseModel):
    reason: Optional[str] = None


class LeadActionResponse(BaseModel):
    id: int
    status: LeadStatus
    message: str


class PipelineStats(BaseModel):
    new: int = 0
    draft: int = 0
    approved: int = 0
    rejected: int = 0
    filtered: int = 0
    sent: int = 0
    total: int = 0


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
    video_asset_id: Optional[int] = None
    deck_id: Optional[int] = None
    created_at: datetime
    model_config = {"from_attributes": True}


# ── Video Asset ───────────────────────────────────────────────────────────────


class VideoAssetBase(BaseModel):
    lead_id: int
    provider: str = "heygen"
    script_text: Optional[str] = None
    avatar_id: Optional[str] = None


class VideoAssetCreate(VideoAssetBase):
    pass


class VideoAssetRead(VideoAssetBase):
    id: int
    provider_video_id: Optional[str] = None
    status: VideoStatus
    video_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    duration_seconds: Optional[float] = None
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


# ── Pitch Deck ────────────────────────────────────────────────────────────────


class PitchDeckBase(BaseModel):
    lead_id: int
    provider: str = "gamma"
    title: Optional[str] = None


class PitchDeckCreate(PitchDeckBase):
    pass


class PitchDeckRead(PitchDeckBase):
    id: int
    status: DeckStatus
    slide_count: Optional[int] = None
    deck_url: Optional[str] = None
    onedrive_item_id: Optional[str] = None
    outline: Optional[List[Any]] = None
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


# ── Maturity Assessment ───────────────────────────────────────────────────────


class MaturityDimensions(BaseModel):
    data_strategy: float = 1.0
    data_governance: float = 1.0
    data_architecture: float = 1.0
    data_culture: float = 1.0
    data_quality: float = 1.0
    analytics_capability: float = 1.0
    ai_ml_adoption: float = 1.0


class MaturityAssessmentCreate(BaseModel):
    lead_id: int
    dimension_scores: MaturityDimensions
    notes: Optional[str] = None


class MaturityAssessmentRead(BaseModel):
    id: int
    lead_id: int
    dimension_scores: Dict[str, float]
    overall_score: Optional[float] = None
    maturity_level: Optional[int] = None
    maturity_label: Optional[str] = None
    notes: Optional[str] = None
    assessed_at: datetime
    model_config = {"from_attributes": True}


# ── AI Readiness Score ────────────────────────────────────────────────────────


class AIReadinessScoreRead(BaseModel):
    id: int
    lead_id: int
    dimension_scores: Dict[str, float]
    overall_score: Optional[float] = None
    readiness_tier: Optional[str] = None
    signals_found: List[str] = []
    scored_at: datetime
    model_config = {"from_attributes": True}


# ── Blacklist ──────────────────────────────────────────────────────────────────


class BlacklistCreate(BaseModel):
    name: str
    type: str = "company"


class BlacklistRead(BaseModel):
    id: int
    name: str
    type: str
    added_at: datetime
    model_config = {"from_attributes": True}
