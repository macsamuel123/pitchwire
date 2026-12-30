import type {
  Lead,
  EvalLabel,
  PipelineStats,
  Capability,
  PitchDeck,
  OutreachWithLead,
  PublicConfig,
  SpendSummary,
  ScraperRun,
  ScraperStatus,
  Conversation,
  SearchQueries,
  WebLanes,
  NoiseGateLogEntry,
  LeadPage,
  ComplianceCheck,
  ImportResult,
  FollowupDraft,
  FollowupPreviewItem,
  FollowupRunResult,
  ApproveAllResult,
  SequenceTimeline,
  Reply,
  ReplyCategory,
  InboxPollResult,
  ResearchBrief,
  ContentCalendar,
  ContentEdit,
  ContentPost,
  ContentTopic,
  OverviewData,
  NoiseGateRules,
  BlacklistEntry,
  ContentSlot,
  SlotEdit,
  SocialPost,
  ContentMedia,
  ResearchApproval,
  WorkspaceSettings,
  Connection,
  ConnectionTest,
  EditableSettings,
  SettingsSectionKey,
  Chat,
  ChatSummary,
  CompanySignal,
  SignalRefreshResult,
  EngagerImportResult,
  EngagerWebhook,
  GuardEvent,
  LeadResearch,
  LinkedInDm,
} from "./types";
import { LEADS_PAGE_SIZE } from "./paging";
import { mockApi } from "./mocks/api";

/** Live mode talks only to the same-origin proxy, which adds the API token on the server. */
export const BASE = "/api/backend";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText);
    throw new Error(`${res.status}: ${text}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

// ── Leads ────────────────────────────────────────────────────────────────────

export const liveApi = {
  leads: {
    list: (params: { status?: string; offset?: number; limit?: number } = {}): Promise<LeadPage> => {
      const query = new URLSearchParams();
      if (params.status) query.set("status", params.status);
      query.set("limit", String(params.limit ?? LEADS_PAGE_SIZE));
      query.set("offset", String(params.offset ?? 0));
      return request(`/leads/?${query.toString()}`);
    },

    retryStage: (id: number, stage: string): Promise<Lead> =>
      request(`/leads/${id}/stages/${stage}/retry`, { method: "POST" }),

    stats: (): Promise<PipelineStats> =>
      request("/leads/stats"),

    get: (id: number): Promise<Lead> =>
      request(`/leads/${id}`),

    create: (data: {
      company_name: string;
      job_title: string;
      job_url?: string;
      source?: string;
      company_domain?: string;
      raw_jd?: string;
      contact_name?: string;
      contact_email?: string;
      contact_title?: string;
    }): Promise<Lead> =>
      request("/leads/", { method: "POST", body: JSON.stringify(data) }),

    importCsv: async (file: File): Promise<ImportResult> => {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch(`${BASE}/leads/import`, { method: "POST", body: form });
      if (!res.ok) { const t = await res.text().catch(() => res.statusText); throw new Error(`${res.status}: ${t}`); }
      return res.json();
    },

    research: (id: number): Promise<LeadResearch> =>
      request(`/leads/${id}/research`),

    /** Research this company now (on tap). The brief waits for review before the pitch uses it. */
    runResearch: (id: number): Promise<LeadResearch> =>
      request(`/leads/${id}/research/run`, { method: "POST" }),

    approveResearch: (id: number, edits: ResearchApproval): Promise<ResearchBrief> =>
      request(`/leads/${id}/research/approve`, { method: "POST", body: JSON.stringify(edits) }),

    rejectResearch: (id: number): Promise<ResearchBrief> =>
      request(`/leads/${id}/research/reject`, { method: "POST" }),

    rerunResearch: (id: number): Promise<{ brief: ResearchBrief | null }> =>
      request(`/leads/${id}/research/rerun`, { method: "POST" }),

    sequence: (id: number): Promise<SequenceTimeline> =>
      request(`/leads/${id}/sequence`),

    stopSequence: (id: number): Promise<SequenceTimeline> =>
      request(`/leads/${id}/sequence/stop`, { method: "POST" }),

    verifyEmail: (id: number): Promise<Lead> =>
      request(`/leads/${id}/verify-email`, { method: "POST" }),

    score: (id: number): Promise<Lead> =>
      request(`/leads/${id}/score`, { method: "POST" }),

    approve: (id: number): Promise<{ id: number; status: string; message: string }> =>
      request(`/leads/${id}/approve`, { method: "POST" }),

    reject: (id: number, reason?: string): Promise<{ id: number; status: string; message: string }> =>
      request(`/leads/${id}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason }),
      }),

    setEvalLabel: (id: number, label: EvalLabel): Promise<Lead> =>
      request(`/leads/${id}/eval-label`, { method: "POST", body: JSON.stringify(label) }),

    delete: (id: number): Promise<void> =>
      request(`/leads/${id}`, { method: "DELETE" }),
  },

  // ── Pitches ────────────────────────────────────────────────────────────────

  pitch: {
    generate: (leadId: number): Promise<{ lead_id: number; draft_pitch_text: string }> =>
      request(`/media/leads/${leadId}/generate-pitch`, { method: "POST" }),
  },

  // ── Contacts ──────────────────────────────────────────────────────────────

  contacts: {
    get: (leadId: number): Promise<{
      id: number; source: string; first_name: string | null; last_name: string | null;
      email: string | null; title: string | null; linkedin_url: string | null;
      seniority: string | null; department: string | null; enriched_at: string | null;
    }> =>
      request(`/contacts/${leadId}`),

    enrich: (leadId: number) =>
      request(`/contacts/${leadId}/enrich`, { method: "POST" }),
  },

  // ── Scraper ───────────────────────────────────────────────────────────────

  scraper: {
    fetchJob: (url: string): Promise<{
      lead?: Lead;
      scraped?: Record<string, unknown>;
      created: boolean;
      message?: string;
    }> =>
      request("/scraper/fetch-job", {
        method: "POST",
        body: JSON.stringify({ url }),
      }),

    run: (keywords?: string): Promise<{ run_id: number }> =>
      request("/scraper/run", {
        method: "POST",
        body: JSON.stringify(keywords ? { keywords } : {}),
      }),

    getRun: (runId: number): Promise<ScraperRun> =>
      request(`/scraper/runs/${runId}`),

    status: (): Promise<ScraperStatus> => request("/scraper/status"),

    getQueries: (): Promise<SearchQueries> =>
      request("/scraper/queries"),

    setQueries: (queries: string[]): Promise<SearchQueries> =>
      request("/scraper/queries", {
        method: "PUT",
        body: JSON.stringify({ queries }),
      }),

    webLanes: (): Promise<WebLanes> => request("/scraper/web-lanes"),

    runWebLanes: (lane?: string): Promise<{ run_id: number }> =>
      request("/scraper/web-lanes/run", {
        method: "POST",
        body: JSON.stringify(lane ? { lane } : {}),
      }),
  },

  noiseGate: {
    log: (): Promise<NoiseGateLogEntry[]> => request("/noise-gate/log"),
    rules: (): Promise<NoiseGateRules> => request("/noise-gate/rules"),
  },

  overview: {
    get: (): Promise<OverviewData> => request("/overview/"),
  },

  // ── Workspace settings (M32 screens; the backend arrives in M33) ─────────────

  settings: {
    get: (): Promise<WorkspaceSettings> => request("/settings/"),
    update: <K extends SettingsSectionKey>(
      section: K,
      value: EditableSettings[K],
    ): Promise<WorkspaceSettings> =>
      request(`/settings/${section}`, { method: "PUT", body: JSON.stringify(value) }),
    completeSetup: (): Promise<WorkspaceSettings> =>
      request("/settings/setup-complete", { method: "POST" }),
  },

  // ── Connections (M38): keys and mailbox; values are write-only ───────────────

  connections: {
    list: (): Promise<Connection[]> => request("/connections/"),
    save: (key: string, values: Record<string, string>): Promise<Connection[]> =>
      request(`/connections/${key}`, { method: "PUT", body: JSON.stringify(values) }),
    remove: (key: string): Promise<Connection[]> => request(`/connections/${key}`, { method: "DELETE" }),
    test: (key: string): Promise<ConnectionTest> => request(`/connections/${key}/test`, { method: "POST" }),
  },

  // ── Outreach ──────────────────────────────────────────────────────────────

  conversations: {
    list: (): Promise<Conversation[]> => request("/outreach/conversations"),

    get: (leadId: number): Promise<Conversation> =>
      request(`/outreach/conversations/${leadId}`),

    approveReply: (leadId: number, body: string): Promise<Conversation> =>
      request(`/outreach/conversations/${leadId}/reply`, {
        method: "POST",
        body: JSON.stringify({ body }),
      }),

    setStage: (leadId: number, stage: string): Promise<Conversation> =>
      request(`/outreach/conversations/${leadId}/stage`, {
        method: "POST",
        body: JSON.stringify({ stage }),
      }),
  },

  outreach: {
    list: (): Promise<OutreachWithLead[]> =>
      request("/outreach/"),

    replies: (): Promise<Reply[]> =>
      request("/outreach/replies"),

    unreadReplies: (): Promise<{ count: number }> =>
      request("/outreach/replies/unread-count"),

    setReplyCategory: (id: number, category: ReplyCategory): Promise<Reply> =>
      request(`/outreach/replies/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ category }),
      }),

    markReplyRead: (id: number): Promise<Reply> =>
      request(`/outreach/replies/${id}/read`, { method: "POST" }),

    pollInbox: (): Promise<InboxPollResult> =>
      request("/outreach/inbox/poll", { method: "POST" }),

    followups: (): Promise<FollowupDraft[]> =>
      request("/outreach/followups"),

    followupPreview: (): Promise<FollowupPreviewItem[]> =>
      request("/outreach/followups/preview"),

    runFollowups: (): Promise<FollowupRunResult> =>
      request("/outreach/followups/run", { method: "POST" }),

    updateFollowup: (id: number, draftText: string): Promise<FollowupDraft> =>
      request(`/outreach/followups/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ draft_text: draftText }),
      }),

    approveFollowup: (id: number): Promise<{ id: number; status: string }> =>
      request(`/outreach/followups/${id}/approve`, { method: "POST" }),

    approveAllFollowups: (): Promise<ApproveAllResult> =>
      request("/outreach/followups/approve-all", { method: "POST" }),

    complianceCheck: (leadId: number, toEmail: string, subject: string): Promise<ComplianceCheck> =>
      request(`/outreach/leads/${leadId}/compliance-check`, {
        method: "POST",
        body: JSON.stringify({ to_email: toEmail, subject }),
      }),

    sendPitch: (leadId: number, toEmail: string, subject: string, bodyText?: string): Promise<{ lead_id: number; status: string; to: string }> =>
      request(`/outreach/leads/${leadId}/send-pitch`, {
        method: "POST",
        body: JSON.stringify({ to_email: toEmail, subject, body_text: bodyText }),
      }),
  },

  // ── Decks ────────────────────────────────────────────────────────────────────

  decks: {
    create: (leadId: number): Promise<PitchDeck> =>
      request(`/media/leads/${leadId}/decks`, { method: "POST", body: JSON.stringify({ provider: "claude" }) }),

    list: (leadId: number): Promise<PitchDeck[]> =>
      request(`/media/leads/${leadId}/decks`),

    upload: async (leadId: number, file: File): Promise<PitchDeck> => {
      const form = new FormData();
      form.append("file", file);
      const res = await fetch(`${BASE}/media/leads/${leadId}/upload-deck`, { method: "POST", body: form });
      if (!res.ok) { const t = await res.text().catch(() => res.statusText); throw new Error(`${res.status}: ${t}`); }
      return res.json();
    },
  },

  // ── Config ────────────────────────────────────────────────────────────────

  config: {
    get: () => request<PublicConfig>("/config/public"),
  },

  // ── Spend ─────────────────────────────────────────────────────────────────

  // ── Security screen (M55) ──────────────────────────────────────────────────

  guard: {
    /** Items the security screen held, newest first; "held" ones wait for a person. */
    list: (status?: string): Promise<GuardEvent[]> => request(`/guard/${status ? `?status=${status}` : ""}`),

    /** Let this exact text through from now on. */
    allow: (id: number): Promise<GuardEvent> => request(`/guard/${id}/allow`, { method: "POST" }),

    /** Keep it out; calls with this text stay blocked. */
    block: (id: number): Promise<GuardEvent> => request(`/guard/${id}/block`, { method: "POST" }),
  },

  spend: {
    get: () => request<SpendSummary>("/spend"),
  },

  // ── Blacklist ─────────────────────────────────────────────────────────────

  blacklist: {
    list: (): Promise<BlacklistEntry[]> => request("/blacklist/"),

    add: (name: string, type = "company"): Promise<{ id: number; name: string; type: string }> =>
      request("/blacklist/", { method: "POST", body: JSON.stringify({ name, type }) }),

    remove: (id: number): Promise<void> => request(`/blacklist/${id}`, { method: "DELETE" }),
  },

  // ── Content (M24) ───────────────────────────────────────────────────────────

  content: {
    calendar: (): Promise<ContentCalendar> =>
      request("/content/"),

    draft: (topic?: string): Promise<ContentPost> =>
      request("/content/draft", { method: "POST", body: JSON.stringify({ topic: topic || null }) }),

    update: (id: number, edit: ContentEdit): Promise<ContentPost> =>
      request(`/content/${id}`, { method: "PUT", body: JSON.stringify(edit) }),

    approve: (id: number): Promise<ContentPost> =>
      request(`/content/${id}/approve`, { method: "POST" }),

    reject: (id: number): Promise<ContentPost> =>
      request(`/content/${id}/reject`, { method: "POST" }),

    publish: (id: number): Promise<ContentPost> =>
      request(`/content/${id}/publish`, { method: "POST" }),

    unpublish: (id: number): Promise<ContentPost> =>
      request(`/content/${id}/unpublish`, { method: "POST" }),

    check: (id: number): Promise<ContentPost> =>
      request(`/content/${id}/check`, { method: "POST" }),

    proposeTopics: (): Promise<ContentTopic[]> =>
      request("/content/topics/propose", { method: "POST" }),

    acceptTopic: (id: number): Promise<ContentTopic> =>
      request(`/content/topics/${id}/accept`, { method: "POST" }),

    rejectTopic: (id: number): Promise<ContentTopic> =>
      request(`/content/topics/${id}/reject`, { method: "POST" }),

    plan: (count = 4): Promise<ContentSlot[]> =>
      request("/content/plan", { method: "POST", body: JSON.stringify({ count }) }),

    editSlot: (id: number, edit: SlotEdit): Promise<ContentSlot> =>
      request(`/content/plan/${id}`, { method: "PUT", body: JSON.stringify(edit) }),

    approveSlot: (id: number): Promise<ContentSlot> =>
      request(`/content/plan/${id}/approve`, { method: "POST" }),

    rejectSlot: (id: number): Promise<ContentSlot> =>
      request(`/content/plan/${id}/reject`, { method: "POST" }),

    writeSlot: (id: number): Promise<ContentPost> =>
      request(`/content/plan/${id}/write`, { method: "POST" }),

    draftSocial: (postId: number): Promise<SocialPost> =>
      request(`/content/${postId}/social`, { method: "POST" }),

    editSocial: (id: number, text: string): Promise<SocialPost> =>
      request(`/content/social/${id}`, { method: "PUT", body: JSON.stringify({ text }) }),

    approveSocial: (id: number): Promise<SocialPost> =>
      request(`/content/social/${id}/approve`, { method: "POST" }),

    rejectSocial: (id: number): Promise<SocialPost> =>
      request(`/content/social/${id}/reject`, { method: "POST" }),

    postSocial: (id: number): Promise<SocialPost> =>
      request(`/content/social/${id}/post`, { method: "POST" }),

    draftNarration: (postId: number): Promise<ContentMedia> =>
      request(`/content/${postId}/media`, { method: "POST" }),

    editNarration: (id: number, script: string): Promise<ContentMedia> =>
      request(`/content/media/${id}`, { method: "PUT", body: JSON.stringify({ script }) }),

    approveNarration: (id: number): Promise<ContentMedia> =>
      request(`/content/media/${id}/approve`, { method: "POST" }),

    rejectNarration: (id: number): Promise<ContentMedia> =>
      request(`/content/media/${id}/reject`, { method: "POST" }),

    produceMedia: (id: number): Promise<ContentMedia> =>
      request(`/content/media/${id}/produce`, { method: "POST" }),

    approveVideo: (id: number): Promise<ContentMedia> =>
      request(`/content/media/${id}/final`, { method: "POST" }),
  },

  // ── Buying signals (M49) ────────────────────────────────────────────────────

  signals: {
    /** The newest signals across all companies, for the Overview. */
    recent: (limit = 8): Promise<CompanySignal[]> => request(`/signals/?limit=${limit}`),

    /** The signal feed: newest first, optionally one kind and one status (new, in_pipeline, dismissed). */
    feed: (params: { kind?: string; status?: string } = {}): Promise<CompanySignal[]> => {
      const query = new URLSearchParams({ limit: "100" });
      if (params.kind) query.set("kind", params.kind);
      if (params.status) query.set("status", params.status);
      return request(`/signals/?${query.toString()}`);
    },

    /** Put a signal's company into the pipeline: creates a lead (or links the existing one). */
    addToPipeline: (id: number): Promise<CompanySignal> => request(`/signals/${id}/lead`, { method: "POST" }),

    dismiss: (id: number): Promise<CompanySignal> => request(`/signals/${id}/dismiss`, { method: "POST" }),

    /** Every signal on a lead's company, newest first. */
    forLead: (leadId: number): Promise<CompanySignal[]> => request(`/signals/lead/${leadId}`),

    /** Check every signal source now. */
    refresh: (): Promise<SignalRefreshResult> => request("/signals/refresh", { method: "POST" }),

    /** Import people who engaged with a post, from a pasted CSV (a Trigify export or any list). */
    importEngagers: (text: string, postUrl?: string): Promise<EngagerImportResult> =>
      request("/signals/engagers", { method: "POST", body: JSON.stringify({ text, post_url: postUrl || null }) }),

    /** Whether the engager webhook is on; never the secret. */
    engagerWebhook: (): Promise<EngagerWebhook> => request("/signals/engagers/webhook"),

    /** Make or replace the engager webhook. The link comes back this once only. */
    createEngagerWebhook: (): Promise<EngagerWebhook> => request("/signals/engagers/webhook", { method: "POST" }),

    removeEngagerWebhook: (): Promise<EngagerWebhook> => request("/signals/engagers/webhook", { method: "DELETE" }),
  },

  // ── LinkedIn messages, sent by hand (M51) ───────────────────────────────────

  dms: {
    /** The lead's LinkedIn message, or null when none has been drafted. */
    forLead: (leadId: number): Promise<LinkedInDm | null> => request(`/dms/lead/${leadId}`),

    /** Draft (or redraft) the lead's LinkedIn message. A sent one can't be redrafted. */
    draft: (leadId: number): Promise<LinkedInDm> => request(`/dms/lead/${leadId}`, { method: "POST" }),

    edit: (id: number, text: string): Promise<LinkedInDm> =>
      request(`/dms/${id}`, { method: "PATCH", body: JSON.stringify({ text }) }),

    /** A person sent it on LinkedIn by hand; this records that. */
    markSent: (id: number): Promise<LinkedInDm> => request(`/dms/${id}/sent`, { method: "POST" }),
  },

  // ── Content assistant (M44) ─────────────────────────────────────────────────

  chats: {
    list: (): Promise<ChatSummary[]> => request("/content/chats/"),

    get: (id: number): Promise<Chat> => request(`/content/chats/${id}`),

    /**
     * Starts a new chat with its first message and returns it with the agent's reply.
     * `postId` is the post open in the editor, so "this post" means that one.
     */
    start: (message: string, postId?: number | null): Promise<Chat> =>
      request("/content/chats/", { method: "POST", body: JSON.stringify({ message, post_id: postId ?? null }) }),

    send: (id: number, message: string, postId?: number | null): Promise<Chat> =>
      request(`/content/chats/${id}/messages`, {
        method: "POST",
        body: JSON.stringify({ message, post_id: postId ?? null }),
      }),

    remove: (id: number): Promise<void> => request(`/content/chats/${id}`, { method: "DELETE" }),
  },

  // ── Capabilities ────────────────────────────────────────────────────────────

  capabilities: {
    list: (): Promise<Capability[]> =>
      request("/capabilities/"),

    create: (data: Omit<Capability, "id" | "created_at">): Promise<Capability> =>
      request("/capabilities/", { method: "POST", body: JSON.stringify(data) }),

    update: (id: number, data: Omit<Capability, "id" | "created_at">): Promise<Capability> =>
      request(`/capabilities/${id}`, { method: "PUT", body: JSON.stringify(data) }),

    delete: (id: number): Promise<void> =>
      request(`/capabilities/${id}`, { method: "DELETE" }),
  },
};

export type Api = typeof liveApi;

/** True when the UI should run on lib/mocks/ instead of the backend (dev and e2e only). */
export const USE_MOCKS = process.env.NEXT_PUBLIC_USE_MOCKS === "1";

/** The only way client code reaches the backend. */
export const api: Api = USE_MOCKS ? mockApi : liveApi;

/** Where the browser plays or downloads a media file (M29); none on mock data. */
export function mediaUrl(id: number, kind: "audio" | "video"): string | null {
  return USE_MOCKS ? null : `${BASE}/content/media/${id}/${kind}`;
}
