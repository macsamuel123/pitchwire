export type LeadStatus = "NEW" | "FILTERED" | "DRAFT" | "APPROVED" | "REJECTED" | "SENT";

/** A signal key from the consultancy config (signals.yaml). Unknown keys show as the fallback. */
export type SignalCategory = string;

export type AssetType = "case_study" | "dashboard" | "whitepaper" | "github" | "other";

export type DeckStatus = "DRAFT" | "GENERATING" | "READY" | "FAILED";
export type OutreachStatus = "PENDING" | "SCHEDULED" | "SENT" | "BOUNCED";
export type ReadinessTier = "Low" | "Medium" | "High" | "Leader";

// ── Core interfaces ───────────────────────────────────────────────────────────

export interface Lead {
  id: number;
  company_name: string;
  job_title: string;
  job_url: string | null;
  source: string;
  tech_stack: string[];
  signal_category: SignalCategory;
  is_recruiter: boolean;
  pain_point_summary: string | null;
  draft_pitch_text: string | null;
  status: LeadStatus;
  rejection_reason?: string | null;
  // Contact snapshot
  contact_name: string | null;
  contact_email: string | null;
  contact_title: string | null;
  // Company meta
  company_domain: string | null;
  company_size: string | null;
  // Scoring snapshots
  data_maturity_score: number | null;
  ai_readiness_score: number | null;
  created_at: string;
  updated_at: string | null;
}

export interface Capability {
  id: number;
  asset_name: string;
  description: string;
  tech_tags: string[];
  asset_type: AssetType;
  url: string;
  signal_match: SignalCategory[];
  client_industry: string;
  duration_weeks?: number;
  created_at: string;
}

export interface SimilarCapability extends Capability {
  similarity: number;
}

export interface Outreach {
  id: number;
  lead_id: number;
  draft_text: string;
  sequence_id: number | null;
  outreach_status: OutreachStatus;
  sent_at: string | null;
  opened: boolean;
  opened_at: string | null;
  clicked_at: string | null;
  replied_at: string | null;
  deck_id: number | null;
  matched_capability_ids: number[];
  created_at: string;
}

export interface OutreachWithLead extends Outreach {
  company_name: string | null;
  contact_title: string | null;
}

export interface OutreachSequence {
  id: number;
  name: string;
  description: string | null;
  steps: Array<{
    day_offset: number;
    subject_template: string;
    body_template: string;
  }>;
  created_at: string;
}

// ── Enrichment interfaces ─────────────────────────────────────────────────────

export interface ContactIntel {
  id: number;
  lead_id: number;
  source: string;
  first_name: string | null;
  last_name: string | null;
  email: string | null;
  email_confidence: number | null;
  title: string | null;
  linkedin_url: string | null;
  seniority: string | null;
  department: string | null;
  phone: string | null;
  enriched_at: string | null;
}

// ── Deck interfaces ──────────────────────────────────────────────────────────

export interface PitchDeck {
  id: number;
  lead_id: number;
  provider: string;
  status: DeckStatus;
  title: string | null;
  slide_count: number | null;
  deck_url: string | null;
  outline: unknown[] | null;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

// ── Assessment interfaces ─────────────────────────────────────────────────────

export interface MaturityDimensions {
  data_strategy: number;
  data_governance: number;
  data_architecture: number;
  data_culture: number;
  data_quality: number;
  analytics_capability: number;
  ai_ml_adoption: number;
}

export interface MaturityAssessment {
  id: number;
  lead_id: number;
  dimension_scores: MaturityDimensions;
  overall_score: number | null;
  maturity_level: number | null;
  maturity_label: string | null;
  notes: string | null;
  assessed_at: string;
}

export interface AIReadinessDimensions {
  data_infrastructure: number;
  ai_tooling_signals: number;
  talent_signals: number;
  cloud_adoption: number;
  governance_readiness: number;
  experimentation_culture: number;
}

export interface AIReadinessScore {
  id: number;
  lead_id: number;
  dimension_scores: AIReadinessDimensions;
  overall_score: number | null;
  readiness_tier: ReadinessTier | null;
  signals_found: string[];
  scored_at: string;
}

// ── Utility types ─────────────────────────────────────────────────────────────

export interface BlacklistEntry {
  id: number;
  name: string;
  type: "company" | "keyword" | "domain";
  added_at: string;
}

export interface RedFlagRule {
  id: number;
  pattern: string;
  description: string;
  enabled: boolean;
  category: "agency_proxy" | "staffing_model" | "vague_identity" | "compensation";
}

export interface PipelineStats {
  new: number;
  draft: number;
  approved: number;
  rejected: number;
  filtered: number;
  sent: number;
  total: number;
}

export interface LeadActionResponse {
  id: number;
  status: LeadStatus;
  message: string;
}

/** GET /spend. Every amount is integer micro-dollars; format with formatMicros for display. */
export interface SpendSummary {
  today_micros: number;
  week_micros: number;
  by_feature: Array<{ feature: string; micros: number }>;
  caps: { per_run_micros: number; per_day_micros: number };
  remaining_today_micros: number;
  paid_api_calls_today: Array<{ provider: string; count: number }>;
}

/** GET /config/public: the display parts of the consultancy config. */
export interface PublicConfig {
  company: {
    name: string;
    tagline: string;
    website: string;
    sender_name: string;
    sender_email: string;
  };
  signals: Array<{ key: string; label: string; color: string }>;
  fallback_signal: string;
  scoring: {
    pack_id: string;
    label: string;
    dimensions: Array<{ key: string; label: string }>;
    tiers: Array<{ min_total: number; label: string }>;
  };
  sources: Array<{ key: string; label: string; configured: boolean }>;
}
