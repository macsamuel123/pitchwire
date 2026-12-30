/** The only lead statuses. DRAFT→APPROVED, DRAFT→REJECTED and APPROVED→SENT are the only moves. */
export type LeadStatus = "DRAFT" | "APPROVED" | "REJECTED" | "SENT";

/** A signal key from the consultancy config (signals.yaml). Unknown keys show as the fallback. */
export type SignalCategory = string;

export type AssetType = "case_study" | "dashboard" | "whitepaper" | "github" | "other";

export type DeckStatus = "DRAFT" | "GENERATING" | "READY" | "FAILED";
export type OutreachStatus = "PENDING" | "APPROVED" | "SCHEDULED" | "SENT" | "BOUNCED" | "CANCELLED";

// ── Core interfaces ───────────────────────────────────────────────────────────

export interface Lead {
  id: number;
  company_name: string;
  job_title: string;
  job_url: string | null;
  source: string;
  /** Set when a web search lane found the lead (M60). */
  engagement?: "contract" | "outreach" | null;
  lane?: string | null;
  tech_stack: string[];
  signal_category: SignalCategory | null;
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
  // Only the lead detail endpoint returns these.
  score?: LeadScore | null;
  stages?: LeadStage[];
  contact_country?: string | null; // ISO 3166-1 alpha-2
  blacklisted_as?: string | null; // the blacklist entry this company now matches
  email_verification?: EmailVerification | null; // for contact_email; detail endpoint only
  /** Stacked buying signals on this company, 0-100, decayed over time (M49). */
  warmth?: number | null;
  /** The kinds of signal behind the warmth, e.g. "funding" (M49). */
  signal_kinds?: string[];
  /** How many signals the warmth comes from (M49). */
  signal_count?: number;
  /** The operator's "correct answer" for this lead, used by the eval harness (M65). Detail endpoint only. */
  eval_label?: EvalLabel | null;
  created_at: string;
  updated_at: string | null;
}

/** An operator-supplied correct answer for a lead, collected by reviewing (M65). */
export interface EvalLabel {
  expected_tier: string;
  expected_signal: string;
}

/** The result of checking that an address can receive mail (M20). */
export type VerificationStatus = "valid" | "accept_all" | "invalid" | "unknown";

export interface EmailVerification {
  email: string;
  status: VerificationStatus;
  verified_at: string;
}

/** POST /leads/import: what happened to each row of the CSV (M20). */
export interface ImportResult {
  created: number;
  skipped_duplicates: number;
  rejected: { row: number; reason: string }[];
  run_id: number | null;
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

/** One email already sent in a thread (M21). */
export interface ThreadMessage {
  step: number; // 0 is the first email
  subject: string;
  body: string;
  sent_at: string;
}

/** A follow-up drafted because its step came due; waits for an operator (M21-C7). */
export interface FollowupDraft {
  id: number;
  lead_id: number;
  company_name: string;
  step: number; // 1-based follow-up number
  total_steps: number;
  to_email: string;
  subject: string;
  draft_text: string;
  status: "PENDING" | "APPROVED";
  due_at: string;
  thread: ThreadMessage[];
}

export interface FollowupPreviewItem {
  lead_id: number;
  company_name: string;
  step: number;
  due_at: string;
}

export interface FollowupRunResult {
  drafted: number;
  sent: number;
  stopped: number;
}

export interface ApproveAllResult {
  sent: number[];
  blocked: { id: number; reason: string }[];
}

export type SequenceStepStatus = "sent" | "drafted" | "approved" | "scheduled" | "cancelled";

/** The emails of one lead's sequence, sent and still to come (M21-C7). */
export interface SequenceTimeline {
  lead_id: number;
  stopped_reason: string | null;
  stopped_at: string | null;
  steps: {
    step: number;
    status: SequenceStepStatus;
    subject: string | null;
    due_at: string | null;
    sent_at: string | null;
  }[];
}

/** How a reply was sorted (M22-C3). Bounces and unsubscribes are found by rules, the rest by one AI call. */
export type ReplyCategory =
  | "interested"
  | "referral"
  | "not_now"
  | "objection"
  | "out_of_office"
  | "unsubscribe"
  | "bounce"
  | "other";

/** A message read from the sending mailbox and matched to a lead (M22-C6). */
export interface Reply {
  id: number;
  lead_id: number;
  company_name: string;
  from_email: string;
  subject: string;
  body: string;
  category: ReplyCategory;
  category_source: "rule" | "ai" | "operator";
  needs_review: boolean;
  received_at: string;
  read_at: string | null;
}

/** A tracked conversation after a lead is sent (M61). Lives on the Outreach inbox. */
export type ConversationStage =
  | "sent"
  | "replied"
  | "in_conversation"
  | "meeting_booked"
  | "won"
  | "lost"
  | "no_reply";

export interface ConversationMessage {
  id: number;
  direction: "out" | "in"; // out = from you, in = from the lead
  author: string;
  body: string;
  at: string;
}

export interface Conversation {
  lead_id: number;
  company_name: string;
  contact_name: string | null;
  contact_email: string | null;
  stage: ConversationStage;
  /** A reply drafted for a hot lead, waiting for your approval; null when none is waiting. */
  draft_reply: string | null;
  last_message_at: string;
  last_message_snippet: string;
  thread: ConversationMessage[];
}

export interface InboxPollResult {
  fetched: number;
  matched: number;
  unmatched: number;
  /** False when no mailbox is set up, so nothing was read (M57). */
  configured: boolean;
}

/** One claim in a research brief; it must cite a page the agent actually read (M23-C4). */
export interface ResearchClaim {
  text: string;
  source_url: string;
}

/** What the research agent did in one step (M23-C6). */
export interface ResearchStep {
  tool: string;
  argument: string;
  result_chars: number;
  refused: boolean;
}

/** A lead's research state: the latest brief, and whether research can run here (on tap). */
export interface LeadResearch {
  brief: ResearchBrief | null;
  /** Research is turned on in this deployment, so "Research this company" works. */
  available?: boolean;
  /** Leads at or above this warmth are researched by themselves; null means on tap only. */
  auto_min_warmth?: number | null;
}

/** The account research brief for a lead, waiting for or past human review (M23-C8). */
export interface ResearchBrief {
  id: number;
  lead_id: number;
  status: "draft" | "approved" | "rejected";
  partial: boolean;
  summary: string;
  angle: string;
  claims: ResearchClaim[];
  case_study_id: string | null;
  case_study_title: string | null;
  steps: ResearchStep[];
  cost_micros: number;
  created_at: string;
  reviewed_at: string | null;
}

export interface ResearchApproval {
  removed_claims: number[]; // indexes into claims
  angle?: string;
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

// ── Scoring (dimension keys are config strings, never a union) ────────────────

export interface LeadScoreDimension {
  key: string;
  label: string;
  score: number;
}

export interface LeadScoreGap {
  key: string;
  recommendation: string;
}

export interface LeadScore {
  pack_id: string;
  pack_name: string;
  dimensions: LeadScoreDimension[];
  total: number; // 0-100
  tier: string;
  gaps: LeadScoreGap[];
}

// ── Utility types ─────────────────────────────────────────────────────────────

export interface BlacklistEntry {
  id: number;
  name: string;
  type: "company" | "keyword" | "domain";
  added_at: string;
}

export interface PipelineStats {
  draft: number;
  approved: number;
  rejected: number;
  sent: number;
  total: number;
  /** Postings the noise gate kept out (M30). */
  filtered: number;
}

/** What the Overview page shows (M30). */
export interface OverviewData {
  stats: PipelineStats;
  actions: { drafts_to_review: number; followups_due: number; unread_replies: number; filtered: number };
  signals: { key: string; label: string; color: string; count: number }[];
  system: { key: string; label: string; state: "ok" | "warn" | "off"; detail: string }[];
}

/** The noise-gate rules from the config, read-only (M30). */
export interface NoiseGateRules {
  excluded_companies: string[];
  competitors: string[];
  staffing_agencies: string[];
  recruiter_terms: string[];
  domain_patterns: string[];
  llm_layer: { enabled: boolean; min_confidence: number };
}

// ── Pipeline stages and paging (M14) ──────────────────────────────────────────

export type StageStatus = "pending" | "done" | "skipped" | "failed" | "waiting_review";

export interface LeadStage {
  stage: string;
  status: StageStatus;
  error: string | null;
  updated_at: string | null;
  retryable: boolean;
}

export interface LeadPage {
  items: Lead[];
  total: number;
  limit: number;
  offset: number;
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
  /** M55: how the router sent calls in the last 7 days (tier and the reason it chose it). */
  by_route?: Array<{ tier: string; reason: string; calls: number; micros: number }>;
}

/** Something the security screen held before it reached a model (M55). */
export interface GuardEvent {
  id: number;
  feature: string;
  /** What looked like a prompt-injection attempt, in plain words. */
  reasons: string[];
  score: number;
  /** The start of the held text, with emails and phone numbers masked. */
  excerpt: string;
  /** held (waiting for a person), allowed (passes from now on) or blocked (stays out). */
  status: "held" | "allowed" | "blocked";
  /** How many times the same text was held. */
  hits: number;
  created_at: string;
  reviewed_at: string | null;
}

/** GET /config/public: the display parts of the consultancy config. */
export interface PublicConfig {
  /** M34: how the dashboard looks (accent_hex is the token's colour). */
  brand: { app_name: string; logo_url: string; accent: string; accent_hex: string };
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
    name: string;
    scale: { min: number; max: number };
    label: string;
    dimensions: Array<{ key: string; label: string }>;
    tiers: Array<{ min_total: number; label: string }>;
  };
  sources: Array<{ key: string; label: string; configured: boolean }>;
}

// ── Search runs (M12) ─────────────────────────────────────────────────────────

export type SearchRunStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "budget_exceeded"
  | "interrupted";

export interface ScraperRun {
  run_id: number;
  name: string;
  status: SearchRunStatus;
  created_at: string;
  finished_at: string | null;
  counts: Record<string, number>;
  sources_run: string[];
  sources_skipped: string[];
  warnings: string[];
}

export interface ScraperSource {
  key: string;
  label: string;
  status: "configured" | "missing_keys";
}

export interface ScraperStatus {
  last_run: { run_id: number; status: SearchRunStatus; created_at: string } | null;
  queries: string[];
  queries_from: "override" | "config";
  sources: ScraperSource[];
}

/** Web search lanes (M60): weekly web searches whose results become leads. */
export interface WebLanes {
  enabled: boolean;
  configured: boolean;
  schedule: string;
  lanes: Array<{ key: string; label: string; engagement: "contract" | "outreach" }>;
  last_run: {
    id: number;
    status: SearchRunStatus;
    created_at: string;
    summary: { created?: number; failed?: Array<{ lane: string; reason: string }> };
  } | null;
}

export interface SearchQueries {
  queries: string[];
  source: "override" | "config";
}

export interface NoiseGateLogEntry {
  id: number;
  run_id: number | null;
  source: string;
  company_name: string;
  job_title: string;
  job_url: string | null;
  reason_code: string;
  reason: string;
  created_at: string;
}

// ── Compliance (M15) ──────────────────────────────────────────────────────────

export interface ComplianceResult {
  rule_id: string;
  region: string;
  passed: boolean;
  reason: string;
}

export interface ComplianceCheck {
  final_message: { to: string; subject: string; body: string };
  results: ComplianceResult[];
  passed: boolean;
  recipient_country: string | null;
}

// ── Content (M24) ─────────────────────────────────────────────────────────────

export type ContentStatus = "draft" | "approved" | "rejected" | "published";

/** A blog post the AI drafted; a person edits and approves it before anything publishes. */
export interface ContentPost {
  id: number;
  kind: "blog";
  status: ContentStatus;
  topic: string;
  title: string;
  slug: string;
  summary: string;
  body_markdown: string;
  /** Banned or risky phrases found in the text; approval is blocked while any remain. */
  warnings: string[];
  created_at: string;
  updated_at: string;
  reviewed_at: string | null;
  /** A version is live on the site (it may be older than the text here after an edit). */
  live: boolean;
  published_at: string | null;
  published_url: string | null;
  /** Problems the automatic check found; null means the current text hasn't been checked. */
  checks: ContentCheck[] | null;
  /** Social posts made from this blog post (M28). */
  social: SocialPost[];
  /** Narration and video made from this blog post (M29). */
  media: ContentMedia[];
}

export interface ContentMedia {
  id: number;
  content_post_id: number;
  script: string;
  status: "draft" | "approved" | "rejected" | "producing" | "produced" | "final";
  has_audio: boolean;
  has_video: boolean;
  audio_bytes: number;
  video_bytes: number;
  error: string | null;
  created_at: string;
  updated_at: string;
}

export interface SocialPost {
  id: number;
  content_post_id: number;
  text: string;
  platforms: string[];
  status: "draft" | "approved" | "rejected" | "posting" | "posted" | "failed";
  warnings: string[];
  results: { platform: string; status: string; url: string | null }[] | null;
  error: string | null;
  max_chars: number;
  created_at: string;
  posted_at: string | null;
}

export interface ContentCheck {
  kind: string;
  quote: string;
  note: string;
}

/** A topic suggested from web research, waiting for a person to accept or reject it. */
export interface ContentTopic {
  id: number;
  topic: string;
  reason: string;
  source_url: string | null;
  status: "proposed" | "accepted" | "rejected";
  created_at: string;
}

/** A planned post: a date and headline a person approves before anything is written (M27). */
export interface ContentSlot {
  id: number;
  due_on: string;
  topic: string;
  headline: string;
  angle: string;
  status: "proposed" | "approved" | "rejected" | "written";
  post_id: number | null;
}

export interface SlotEdit {
  headline: string;
  angle: string;
  due_on: string;
}

/** The content calendar: settings from the config plus every post, newest first. */
export interface ContentCalendar {
  enabled: boolean;
  cadence_days: number;
  topics: string[];
  next_due_at: string | null;
  publish_enabled: boolean;
  research_enabled: boolean;
  proposals: ContentTopic[];
  plan_approval: boolean;
  plan: ContentSlot[];
  social_enabled: boolean;
  social_platforms: string[];
  media_enabled: boolean;
  posts: ContentPost[];
}

export interface ContentEdit {
  title: string;
  summary: string;
  body_markdown: string;
}

// ── Workspace settings (M32): what a company sets up in the wizard and edits in Settings ──────
// Each section mirrors a config file, so the backend can validate it with the same schema.

/** How the dashboard looks: the product name, a logo and an accent colour token. */
export interface BrandSettings {
  app_name: string;
  /** A logo image as a data URL or https URL; empty for the initial-letter badge. */
  logo_url: string;
  /** A colour token from shared/color-tokens.json. */
  accent: string;
}

export interface SenderSettings {
  name: string;
  email: string;
  postal_address: string;
}

/** company.yaml: who is sending, what they sell and how they write. */
export interface CompanySettings {
  name: string;
  tagline: string;
  website: string;
  /** ISO 3166-1 alpha-2 country the sender is based in. */
  region: string;
  sender: SenderSettings;
  services: string[];
  tone: string;
  call_to_action: string;
}

export interface TargetingCategory {
  key: string;
  label: string;
  color: string;
  keywords: string[];
}

export interface SearchRegionSetting {
  country: string;
  location: string;
}

export interface RelevanceSetting {
  min_description_matches: number;
  require_title_and_keywords: boolean;
}

export interface NoiseGateSetting {
  staffing_agencies: string[];
  recruiter_terms: string[];
}

/** signals.yaml: which postings to look for and which to keep out. */
export interface TargetingSettings {
  categories: TargetingCategory[];
  fallback_category: string;
  job_titles: string[];
  keywords: string[];
  technologies: string[];
  regions: SearchRegionSetting[];
  excluded_companies: string[];
  competitors: string[];
  relevance: RelevanceSetting;
  noise_gate: NoiseGateSetting;
}

export interface ScoringDimensionSetting {
  key: string;
  label: string;
  weight: number;
  rubric: string;
}

export interface ScoringTierSetting {
  min_total: number;
  label: string;
}

export interface ScoringPackSetting {
  id: string;
  name: string;
  label: string;
  scale: { min: number; max: number };
  dimensions: ScoringDimensionSetting[];
  tiers: ScoringTierSetting[];
}

/** scoring.yaml: how each lead is scored. */
export interface ScoringSettings {
  active_pack: string;
  packs: ScoringPackSetting[];
}

/** compliance.yaml, read-only: rules change only in the file, so the send gate can't be switched off by a click. */
export interface ComplianceView {
  sender_region: string;
  regions: { key: string; law: string; rules: { id: string; type: string; summary: string }[] }[];
  footer_template: string;
}

export interface WorkspaceSettings {
  setup_complete: boolean;
  brand: BrandSettings;
  company: CompanySettings;
  targeting: TargetingSettings;
  scoring: ScoringSettings;
  compliance: ComplianceView;
}

export type EditableSettings = Pick<WorkspaceSettings, "brand" | "company" | "targeting" | "scoring">;
export type SettingsSectionKey = keyof EditableSettings;

// ── Connections (M38): API keys and the mailbox, saved in Settings ────────────
// Values never come back from the server: only whether each field is set and a preview
// (the last four characters of a secret, or the value of a non-secret field like a host).

export interface ConnectionField {
  name: string;
  label: string;
  secret: boolean;
  kind: string;
  optional: boolean;
  /** "saved" in Settings, "server" from an env var, or "none". */
  source: string;
  preview: string;
}

export interface Connection {
  key: string;
  label: string;
  group: string;
  purpose: string;
  required: boolean;
  testable: boolean;
  configured: boolean;
  fields: ConnectionField[];
}

export interface ConnectionTest {
  ok: boolean;
  message: string;
}

// ── Content assistant (M44) ──────────────────────────────────────────────────

/** One reason → act → observe step the agent took on its way to a reply. */
export interface AgentStep {
  thought: string;
  /** Tool name, e.g. "draft_post". */
  tool: string;
  input: Record<string, unknown>;
  /** What the tool returned, in short. */
  observation: string;
}

/** Things a reply created or changed, so the page can open them. */
export interface ChatRefs {
  posts: number[];
  topics: number[];
  slots: number[];
  social: number[];
  media: number[];
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  text: string;
  steps: AgentStep[];
  refs: ChatRefs;
  created_at: string;
}

export interface ChatSummary {
  id: number;
  title: string;
  updated_at: string;
}

export interface Chat extends ChatSummary {
  messages: ChatMessage[];
}

// ── Buying signals (M49) ─────────────────────────────────────────────────────

/** One buying event at a company: a job posting, funding round, new technology, new leader or news. */
export interface CompanySignal {
  id: number;
  company_name: string;
  company_domain: string | null;
  /** job_posting | funding | tech_adoption | leadership_hire | company_news (more may come). */
  kind: string;
  headline: string;
  summary: string;
  /** Where it came from, e.g. "sec_edgar", "serpapi_news", "theirstack". */
  source: string;
  url: string | null;
  occurred_at: string;
  /** Weight when it happened, 0-100. */
  strength: number;
  /** Weight today after the half-life, 0-100. */
  weight_now: number;
  lead_id: number | null;
  /** new (in the feed), in_pipeline (has a lead) or dismissed. */
  status: string;
  /** Warmth of the whole company today, from all its signals. */
  company_warmth: number;
  /** Post engagement only (M51): the person who engaged. */
  person_name?: string | null;
  person_title?: string | null;
  person_url?: string | null;
}

/** What an imported list of post engagers became (M51). */
export interface EngagerImportResult {
  rows: number;
  added: number;
  duplicates: number;
  skipped: number;
  /** Why rows were skipped, e.g. "row 4: no company". At most 20. */
  skipped_reasons: string[];
}

/** The workspace's engager webhook (M51), for Trigify or a similar service. */
export interface EngagerWebhook {
  enabled: boolean;
  /** Last four characters of the secret. */
  hint: string | null;
  created_at: string | null;
  last_used_at: string | null;
  /** The full link, only in the answer that made it. */
  url: string | null;
}

/** A LinkedIn message drafted for a lead's contact, sent by hand (M51). */
export interface LinkedInDm {
  id: number;
  lead_id: number;
  text: string;
  /** The contact's profile, when the lead came from someone who engaged with a post. */
  profile_url: string | null;
  /** draft, or sent once a person marks it sent. */
  status: "draft" | "sent";
  max_chars: number;
  warnings: string[];
  created_at: string;
  sent_at: string | null;
}

export interface SignalRefreshResult {
  found: number;
  new: number;
  leads_created: number;
  skipped_sources: string[];
}
