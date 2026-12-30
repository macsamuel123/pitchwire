/**
 * Mock implementation of `api` for NEXT_PUBLIC_USE_MOCKS=1.
 *
 * Every function resolves from in-memory copies of the fixtures in this folder and never calls
 * `fetch`. Mutations change the in-memory copies so a click-through behaves sensibly; reloading
 * the page resets them.
 */
import type { Api } from "../api";
import { LEADS_PAGE_SIZE } from "../paging";
import type { GuardEvent, EngagerWebhook, LinkedInDm, Chat, CompanySignal, BlacklistEntry, NoiseGateLogEntry, Capability, ContentMedia, ContentPost, ContentTopic, ContentSlot, SocialPost, ComplianceResult, FollowupDraft, Reply, ResearchBrief, ImportResult, Lead, PitchDeck, VerificationStatus, WorkspaceSettings, EditableSettings, SettingsSectionKey, Connection } from "../types";
import {
  MOCK_BLACKLIST,
  MOCK_NOISE_LOG,
  MOCK_NOISE_RULES,
  MOCK_CAPABILITIES,
  MOCK_CONTENT,
  MOCK_CONTENT_TOPICS,
  MOCK_TOPIC_PROPOSALS,
  MOCK_PLAN,
  MOCK_CONFIG,
  MOCK_LEADS,
  MOCK_FOLLOWUPS,
  MOCK_OUTREACH,
  MOCK_REPLIES,
  MOCK_RESEARCH,
  MOCK_SCORE,
  MOCK_SPEND,
  MOCK_GUARD_EVENTS,
  MOCK_SETTINGS,
  MOCK_CONNECTIONS,
  mockSequence,
} from "./data";
import { mockStages } from "./leads";
import { accentHex } from "../signal-colors";
import { emptyRefs, mockAgent } from "./agent";
import { MOCK_SIGNALS, warmthOf } from "./signals";
import { parseEngagers } from "./engagers";
import { MOCK_CONVERSATIONS } from "./conversations";

const MOCK_QUERIES = ["supply chain analyst", "demand planner", "warehouse operations analyst"];

/** Mock leads carry the warmth of their company's signals (M49). */
function withSignals(list: Lead[]): Lead[] {
  return list.map((l) => {
    const own = MOCK_SIGNALS.filter((s) => s.company_name === l.company_name);
    const kinds = [...new Set(own.map((s) => s.kind))];
    return { ...l, warmth: own.length ? warmthOf(l.company_name) : null, signal_kinds: kinds, signal_count: own.length };
  });
}

let leads: Lead[] = withSignals(structuredClone(MOCK_LEADS));
let signals: CompanySignal[] = structuredClone(MOCK_SIGNALS);
let dms: LinkedInDm[] = [];
let guardEvents: GuardEvent[] = structuredClone(MOCK_GUARD_EVENTS);
const NO_WEBHOOK: EngagerWebhook = { enabled: false, hint: null, created_at: null, last_used_at: null, url: null };
let engagerWebhook: EngagerWebhook = { ...NO_WEBHOOK };
let capabilities: Capability[] = structuredClone(MOCK_CAPABILITIES);
let queries: string[] = [...MOCK_QUERIES];
const decks: PitchDeck[] = [];
let followups: FollowupDraft[] = structuredClone(MOCK_FOLLOWUPS);
let replies: Reply[] = structuredClone(MOCK_REPLIES);
let conversations = structuredClone(MOCK_CONVERSATIONS);
let research: Record<number, ResearchBrief> = structuredClone(MOCK_RESEARCH);
let content: ContentPost[] = structuredClone(MOCK_CONTENT);
let chats: Chat[] = [];
let topics: ContentTopic[] = structuredClone(MOCK_TOPIC_PROPOSALS);
let plan: ContentSlot[] = structuredClone(MOCK_PLAN);
let blacklist: BlacklistEntry[] = structuredClone(MOCK_BLACKLIST);
let settings: WorkspaceSettings = structuredClone(MOCK_SETTINGS);
let connections: Connection[] = structuredClone(MOCK_CONNECTIONS);
const noiseLog: NoiseGateLogEntry[] = structuredClone(MOCK_NOISE_LOG);
const stopped = new Map<number, string>();

/** Restore every fixture (used by tests). */
export function resetMocks(): void {
  leads = withSignals(structuredClone(MOCK_LEADS));
  signals = structuredClone(MOCK_SIGNALS);
  dms = [];
  guardEvents = structuredClone(MOCK_GUARD_EVENTS);
  engagerWebhook = { ...NO_WEBHOOK };
  capabilities = structuredClone(MOCK_CAPABILITIES);
  queries = [...MOCK_QUERIES];
  decks.length = 0;
  followups = structuredClone(MOCK_FOLLOWUPS);
  replies = structuredClone(MOCK_REPLIES);
  conversations = structuredClone(MOCK_CONVERSATIONS);
  research = structuredClone(MOCK_RESEARCH);
  content = structuredClone(MOCK_CONTENT);
  chats = [];
  topics = structuredClone(MOCK_TOPIC_PROPOSALS);
  plan = structuredClone(MOCK_PLAN);
  blacklist = structuredClone(MOCK_BLACKLIST);
  settings = structuredClone(MOCK_SETTINGS);
  connections = structuredClone(MOCK_CONNECTIONS);
  stopped.clear();
}

function findReply(id: number): Reply {
  const reply = replies.find((r) => r.id === id);
  if (!reply) throw new Error(`404: Reply ${id} not found`);
  return reply;
}

const HOT = ["interested", "referral"];

/** Interested and referral first, then newest first, as the backend orders them. */
function sortedReplies(): Reply[] {
  return [...replies].sort(
    (a, b) =>
      Number(HOT.includes(b.category)) - Number(HOT.includes(a.category)) ||
      b.received_at.localeCompare(a.received_at),
  );
}

function findFollowup(id: number): FollowupDraft {
  const draft = followups.find((f) => f.id === id);
  if (!draft) throw new Error(`404: Follow-up ${id} not found`);
  return draft;
}

/** Sending a follow-up in the mock: it leaves the queue, like the real sender (M21-C4). */
function sendFollowup(id: number): { id: number; status: string } {
  const draft = findFollowup(id);
  const lead = findLead(draft.lead_id);
  if (lead.email_verification?.status !== "valid") {
    throw new Error(`409: ${draft.to_email} has never been verified`);
  }
  followups = followups.filter((f) => f.id !== id);
  return { id, status: "SENT" };
}

const now = () => new Date().toISOString();

const DOMAIN_RE = /^(?!-)[a-z0-9-]+(\.[a-z0-9-]+)+$/i;
const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const IMPORT_MAX_ROWS = 500;

/** A small CSV reader for the mock: comma-separated, optional double quotes, header row. */
function parseCsv(text: string): Record<string, string>[] {
  const lines = text.replace(/\r/g, "").split("\n").filter((l) => l.trim() !== "");
  const cells = (line: string) =>
    (line.match(/("([^"]|"")*"|[^,]*)(,|$)/g) ?? [])
      .slice(0, -1)
      .map((c) => c.replace(/,$/, "").replace(/^"|"$/g, "").replace(/""/g, '"').trim());
  const [header, ...rows] = lines;
  if (!header) return [];
  const keys = cells(header).map((k) => k.toLowerCase());
  return rows.map((row) => {
    const values = cells(row);
    return Object.fromEntries(keys.map((k, i) => [k, values[i] ?? ""]));
  });
}

/** Mirrors the backend's import rules (M20-C1, M20-C2) closely enough for a click-through. */
function importRows(rows: Record<string, string>[]): ImportResult {
  if (rows.length > IMPORT_MAX_ROWS) throw new Error(`422: at most ${IMPORT_MAX_ROWS} rows`);
  const result: ImportResult = { created: 0, skipped_duplicates: 0, rejected: [], run_id: null };
  rows.forEach((row, i) => {
    const line = i + 2; // the header is line 1
    const company = row.company_name ?? "";
    const domain = (row.company_domain ?? "").toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "").replace(/\/.*$/, "");
    if (!company) return result.rejected.push({ row: line, reason: "company_name is required" });
    if (!domain) return result.rejected.push({ row: line, reason: "company_domain is required" });
    if (!DOMAIN_RE.test(domain)) return result.rejected.push({ row: line, reason: `Not a domain: ${row.company_domain}` });
    if (row.contact_email && !EMAIL_RE.test(row.contact_email)) {
      return result.rejected.push({ row: line, reason: `Not an email address: ${row.contact_email}` });
    }
    if (leads.some((l) => l.company_domain === domain)) {
      result.skipped_duplicates += 1;
      return;
    }
    leads.unshift({
      ...structuredClone(leads[0]),
      id: Math.max(0, ...leads.map((l) => l.id)) + 1,
      company_name: company,
      job_title: "Imported lead",
      job_url: null,
      source: "import",
      company_domain: domain,
      contact_name: row.contact_name || null,
      contact_email: row.contact_email || null,
      contact_title: row.contact_title || null,
      pain_point_summary: row.notes || null,
      draft_pitch_text: null,
      status: "DRAFT",
      score: null,
      stages: undefined,
      email_verification: null,
      created_at: now(),
    });
    result.created += 1;
  });
  if (result.created) result.run_id = 900 + result.created;
  return result;
}

/** File.text() where the runtime has it (browsers), FileReader otherwise (jsdom in unit tests). */
function readText(file: File): Promise<string> {
  if (typeof file.text === "function") return file.text();
  return new Promise((ok, fail) => {
    const reader = new FileReader();
    reader.onload = () => ok(String(reader.result));
    reader.onerror = () => fail(reader.error);
    reader.readAsText(file);
  });
}

/** Deterministic mock verification: an address containing "bounce" is invalid. */
function mockVerify(email: string): VerificationStatus {
  return email.toLowerCase().includes("bounce") ? "invalid" : "valid";
}

function resolve<T>(value: T): Promise<T> {
  return Promise.resolve(structuredClone(value));
}

function findLead(id: number): Lead {
  const lead = leads.find((l) => l.id === id);
  if (!lead) throw new Error(`404: lead ${id} not found`);
  return lead;
}

function setStatus(id: number, status: Lead["status"]) {
  const lead = findLead(id);
  lead.status = status;
  return { id, status, message: `Lead ${status.toLowerCase()}` };
}

export const mockApi: Api = {
  leads: {
    list: async ({ status, offset = 0, limit = LEADS_PAGE_SIZE } = {}) => {
      const matching = status ? leads.filter((l) => l.status === status) : leads;
      return resolve({
        items: matching.slice(offset, offset + limit),
        total: matching.length,
        limit,
        offset,
      });
    },
    stats: async () =>
      resolve({
        draft: leads.filter((l) => l.status === "DRAFT").length,
        approved: leads.filter((l) => l.status === "APPROVED").length,
        rejected: leads.filter((l) => l.status === "REJECTED").length,
        sent: leads.filter((l) => l.status === "SENT").length,
        total: leads.length,
        filtered: noiseLog.length,
      }),
    get: async (id) => {
      const lead = findLead(id);
      if (!lead.stages) lead.stages = mockStages(lead);
      return resolve(lead);
    },
    retryStage: async (id, stage) => {
      const lead = findLead(id);
      lead.stages = (lead.stages ?? mockStages(lead)).map((s) =>
        s.stage === stage ? { ...s, status: "done", error: null } : s,
      );
      return resolve(lead);
    },
    create: async (data) => {
      const lead: Lead = {
        ...structuredClone(leads[0]),
        id: Math.max(0, ...leads.map((l) => l.id)) + 1,
        company_name: data.company_name,
        job_title: data.job_title,
        job_url: data.job_url ?? null,
        source: data.source ?? "manual",
        contact_name: data.contact_name ?? null,
        contact_email: data.contact_email ?? null,
        contact_title: data.contact_title ?? null,
        company_domain: data.company_domain ?? null,
        draft_pitch_text: null,
        status: "DRAFT",
        score: null,
      };
      leads.unshift(lead);
      return resolve(lead);
    },
    importCsv: async (file) => resolve(importRows(parseCsv(await readText(file)))),
    research: async (id) => resolve({ brief: research[id] ?? null, available: true, auto_min_warmth: null }),
    runResearch: async (id) => {
      const lead = findLead(id);
      if (lead.status === "SENT" || lead.status === "REJECTED") throw new Error(`409: This lead is ${lead.status.toLowerCase()}; its pitch is final`);
      const site = `https://${(lead.company_domain ?? "company.example").replace(/^https?:\/\//, "")}`;
      research[id] = {
        ...structuredClone(MOCK_RESEARCH[1]),
        id: 400 + id,
        lead_id: id,
        status: "draft",
        summary: `${lead.company_name}: ${lead.job_title}. Their site and recent postings point to growing operations with reporting done by hand.`,
        angle: `Start where ${lead.company_name}'s new hire will feel it first: one trusted view of stock and orders.`,
        claims: [
          { text: `Hiring for ${lead.job_title}.`, source_url: `${site}/careers` },
          { text: "Describes several warehouses on its about page.", source_url: `${site}/about` },
        ],
        steps: [
          { tool: "fetch_company_page", argument: `${site}/about`, result_chars: 1840, refused: false },
          { tool: "company_postings", argument: "", result_chars: 520, refused: false },
          { tool: "fetch_company_page", argument: `${site}/careers`, result_chars: 1610, refused: false },
        ],
        created_at: now(),
        reviewed_at: null,
      };
      return resolve({ brief: research[id], available: true, auto_min_warmth: null });
    },
    approveResearch: async (id, edits) => {
      const brief = research[id];
      if (!brief) throw new Error("404: No research brief for this lead");
      brief.claims = brief.claims.filter((_, i) => !edits.removed_claims.includes(i));
      if (edits.angle !== undefined) brief.angle = edits.angle;
      brief.status = "approved";
      brief.reviewed_at = now();
      return resolve(brief);
    },
    rejectResearch: async (id) => {
      const brief = research[id];
      if (!brief) throw new Error("404: No research brief for this lead");
      brief.status = "rejected";
      brief.reviewed_at = now();
      return resolve(brief);
    },
    rerunResearch: async (id) => {
      const original = MOCK_RESEARCH[id];
      if (original) research[id] = { ...structuredClone(original), id: original.id + 1 };
      return resolve({ brief: research[id] ?? null });
    },
    sequence: async (id) => resolve(mockSequence(id, followups, stopped.get(id) ?? null)),
    stopSequence: async (id) => {
      stopped.set(id, "stopped_by_operator");
      followups = followups.filter((f) => f.lead_id !== id);
      return resolve(mockSequence(id, followups, "stopped_by_operator"));
    },
    verifyEmail: async (id) => {
      const lead = findLead(id);
      if (!lead.contact_email) throw new Error("409: this lead has no contact email");
      lead.email_verification = {
        email: lead.contact_email,
        status: mockVerify(lead.contact_email),
        verified_at: now(),
      };
      return resolve(lead);
    },
    score: async (id) => {
      const lead = findLead(id);
      lead.score = structuredClone(MOCK_SCORE);
      return resolve(lead);
    },
    setEvalLabel: async (id, label) => {
      const lead = findLead(id);
      lead.eval_label = { ...label };
      return resolve(lead);
    },
    approve: async (id) => resolve(setStatus(id, "APPROVED")),
    reject: async (id, reason) => {
      const result = setStatus(id, "REJECTED");
      findLead(id).rejection_reason = reason ?? null;
      return resolve(result);
    },
    delete: async (id) => {
      leads = leads.filter((l) => l.id !== id);
    },
  },

  pitch: {
    generate: async (leadId) => {
      const lead = findLead(leadId);
      lead.draft_pitch_text = `Hi there, I noticed ${lead.company_name} is hiring a ${lead.job_title}. (mock pitch)`;
      return resolve({ lead_id: leadId, draft_pitch_text: lead.draft_pitch_text });
    },
  },

  contacts: {
    get: async (leadId) => {
      const lead = findLead(leadId);
      const [first, ...rest] = (lead.contact_name ?? "").split(" ");
      return resolve({
        id: leadId,
        source: "mock",
        first_name: first || null,
        last_name: rest.join(" ") || null,
        email: lead.contact_email,
        title: lead.contact_title,
        linkedin_url: null,
        seniority: null,
        department: null,
        enriched_at: null,
      });
    },
    enrich: async (leadId) => resolve({ lead_id: leadId, enriched: true }),
  },

  scraper: {
    fetchJob: async (url) =>
      resolve({ created: false, message: `Mock mode: did not fetch ${url}` }),
    run: async () => resolve({ run_id: 1 }),
    getRun: async (runId) =>
      resolve({
        run_id: runId,
        name: "api:scraper_run",
        status: "completed",
        created_at: now(),
        finished_at: now(),
        counts: { created: 0, gated: 0, excluded: 0 },
        sources_run: [],
        sources_skipped: ["adzuna", "theirstack", "serpapi", "jsearch"],
        warnings: ["Mock mode: no job sources run."],
      }),
    status: async () =>
      resolve({
        last_run: { run_id: 1, status: "completed", created_at: "2026-12-14T16:00:00" },
        queries,
        queries_from: queries.join() === MOCK_QUERIES.join() ? "config" : "override",
        sources: [],
      }),
    getQueries: async () =>
      resolve({ queries, source: queries.join() === MOCK_QUERIES.join() ? "config" : "override" }),
    setQueries: async (updated) => {
      queries = updated.length > 0 ? [...updated] : [...MOCK_QUERIES];
      return resolve({ queries, source: updated.length > 0 ? "override" : "config" });
    },
    webLanes: async () =>
      resolve({
        enabled: true,
        configured: false,
        schedule: "sun 20:00 UTC",
        lanes: [
          { key: "just_raised", label: "Just raised", engagement: "outreach" },
          { key: "analytics_contracts", label: "Analytics contracts", engagement: "contract" },
        ],
        last_run: null,
      }),
    runWebLanes: async () => resolve({ run_id: 2 }),
  },

  noiseGate: {
    log: async () => resolve([...noiseLog]),
    rules: async () => resolve(MOCK_NOISE_RULES),
  },

  settings: {
    get: async () => resolve(structuredClone(settings)),
    update: async <K extends SettingsSectionKey>(section: K, value: EditableSettings[K]) => {
      settings = { ...settings, [section]: structuredClone(value) };
      return resolve(structuredClone(settings));
    },
    completeSetup: async () => {
      settings = { ...settings, setup_complete: true };
      return resolve(structuredClone(settings));
    },
  },

  connections: {
    list: async () => resolve(structuredClone(connections)),
    save: async (key: string, values: Record<string, string>) => {
      connections = connections.map((c) => {
        if (c.key !== key) return c;
        const fields = c.fields.map((f) => {
          if (!(f.name in values)) return f;
          const value = values[f.name].trim();
          if (!value) return { ...f, source: "none", preview: "" };
          const preview = f.secret ? (value.length > 8 ? `••••${value.slice(-4)}` : "••••") : value;
          return { ...f, source: "saved", preview };
        });
        const configured = fields.every((f) => f.optional || f.source !== "none");
        return { ...c, fields, configured };
      });
      return resolve(structuredClone(connections));
    },
    remove: async (key: string) => {
      connections = connections.map((c) =>
        c.key === key
          ? { ...c, configured: false, fields: c.fields.map((f) => ({ ...f, source: "none", preview: "" })) }
          : c,
      );
      return resolve(structuredClone(connections));
    },
    test: async (key: string) => {
      const c = connections.find((x) => x.key === key);
      return resolve(
        c?.configured
          ? { ok: true, message: "Connected (demo)." }
          : { ok: false, message: "Add the details first." },
      );
    },
  },

  overview: {
    get: async () => {
      const count = (status: string) => leads.filter((l) => l.status === status).length;
      const known = new Set(MOCK_CONFIG.signals.map((s) => s.key));
      const bySignal: Record<string, number> = {};
      for (const lead of leads) {
        const key = lead.signal_category && known.has(lead.signal_category) ? lead.signal_category : MOCK_CONFIG.fallback_signal;
        bySignal[key] = (bySignal[key] ?? 0) + 1;
      }
      return resolve({
        stats: {
          total: leads.length,
          draft: count("DRAFT"),
          approved: count("APPROVED"),
          rejected: count("REJECTED"),
          sent: count("SENT"),
          filtered: noiseLog.length,
        },
        actions: {
          drafts_to_review: count("DRAFT"),
          followups_due: followups.length,
          unread_replies: replies.filter((r) => HOT.includes(r.category) && !r.read_at).length,
          filtered: noiseLog.length,
        },
        signals: MOCK_CONFIG.signals.map((s) => ({ key: s.key, label: s.label, color: s.color, count: bySignal[s.key] ?? 0 })),
        system: [
          { key: "search", label: "Job search", state: "ok", detail: "Runs every 6 hours; last run done" },
          { key: "noise_gate", label: "Noise gate", state: "ok", detail: "Rules and blacklist, plus the AI check" },
          { key: "writer", label: "Pitch writer", state: "ok", detail: "Ready" },
          { key: "email", label: "Email sending", state: "ok", detail: "Ready" },
          { key: "inbox", label: "Reply inbox", state: "ok", detail: "Checked every 15 minutes" },
        ],
      });
    },
  },

  conversations: {
    list: async () => resolve(conversations),
    get: async (leadId: number) =>
      resolve(conversations.find((c) => c.lead_id === leadId) ?? conversations[0]),
    approveReply: async (leadId: number, body: string) => {
      const convo = conversations.find((c) => c.lead_id === leadId)!;
      convo.thread = [
        ...convo.thread,
        { id: convo.thread.length + 1, direction: "out", author: "Fortune", body, at: now() },
      ];
      convo.draft_reply = null;
      convo.stage = "in_conversation";
      convo.last_message_snippet = body.split("\n")[0];
      convo.last_message_at = now();
      return resolve(convo);
    },
    setStage: async (leadId: number, stage: string) => {
      const convo = conversations.find((c) => c.lead_id === leadId)!;
      convo.stage = stage as typeof convo.stage;
      return resolve(convo);
    },
  },

  outreach: {
    list: async () => resolve(MOCK_OUTREACH),
    replies: async () => resolve(sortedReplies()),
    unreadReplies: async () =>
      resolve({ count: replies.filter((r) => HOT.includes(r.category) && !r.read_at).length }),
    setReplyCategory: async (id, category) => {
      const reply = findReply(id);
      reply.category = category;
      reply.category_source = "operator";
      reply.needs_review = false;
      if (category === "unsubscribe") stopped.set(reply.lead_id, "suppressed");
      return resolve(reply);
    },
    markReplyRead: async (id) => {
      const reply = findReply(id);
      reply.read_at = reply.read_at ?? now();
      return resolve(reply);
    },
    pollInbox: async () => resolve({ fetched: 0, matched: 0, unmatched: 0, configured: true }),
    followups: async () => resolve(followups.filter((f) => !stopped.has(f.lead_id))),
    followupPreview: async () => resolve([]),
    runFollowups: async () => resolve({ drafted: 0, sent: 0, stopped: 0 }),
    updateFollowup: async (id, draftText) => {
      const draft = findFollowup(id);
      draft.draft_text = draftText;
      draft.status = "PENDING";
      return resolve(draft);
    },
    approveFollowup: async (id) => resolve(sendFollowup(id)),
    approveAllFollowups: async () => {
      const result: { sent: number[]; blocked: { id: number; reason: string }[] } = { sent: [], blocked: [] };
      for (const draft of [...followups]) {
        try {
          result.sent.push(sendFollowup(draft.id).id);
        } catch (e) {
          result.blocked.push({ id: draft.id, reason: (e as Error).message });
        }
      }
      return resolve(result);
    },
    complianceCheck: async (leadId, toEmail, subject) => {
      const lead = findLead(leadId);
      const unsubscribe = `https://api.harborline.example/unsubscribe?token=mock-${leadId}`;
      const footer =
        `${MOCK_CONFIG.company.name} · 400-1 Harbour Lane, Vancouver, BC V6C 0A1, Canada.\n` +
        `Unsubscribe: ${unsubscribe} (takes effect within 10 business days)`;
      const deceptive = ["RE:", "FWD:", "Final notice"].find((p) =>
        subject.toLowerCase().includes(p.toLowerCase()),
      );
      const verification = lead.email_verification;
      const verified =
        verification?.email.toLowerCase() === toEmail.trim().toLowerCase() && verification.status === "valid";
      const results: ComplianceResult[] = [
        { rule_id: "ca-sender-identity", region: "CA", passed: true, reason: "Sender name and postal address are in the message" },
        { rule_id: "ca-unsubscribe", region: "CA", passed: true, reason: "The unsubscribe link is in the message" },
        { rule_id: "ca-unsubscribe-timing", region: "CA", passed: true, reason: "Contains “within 10 business days”" },
        { rule_id: "ca-suppression", region: "CA", passed: true, reason: "The recipient is not suppressed" },
        {
          rule_id: "ca-verified-email",
          region: "CA",
          passed: verified,
          reason: verified
            ? `${toEmail} was verified (valid)`
            : verification?.email.toLowerCase() === toEmail.trim().toLowerCase()
              ? `${toEmail} is not verified (${verification?.status}); allowed: valid`
              : `${toEmail} has never been verified`,
        },
        {
          rule_id: "us-no-deceptive-subjects",
          region: "US",
          passed: !deceptive,
          reason: deceptive ? `Forbidden phrase: “${deceptive}”` : "No forbidden phrases",
        },
        { rule_id: "builtin-suppression", region: "ALL", passed: true, reason: "The recipient is not suppressed" },
      ];
      return resolve({
        final_message: {
          to: toEmail,
          subject,
          body: `${(lead.draft_pitch_text ?? "").trimEnd()}\n\n--\n${footer}`,
        },
        results,
        passed: results.every((r) => r.passed),
        recipient_country: "US",
      });
    },
    sendPitch: async (leadId, toEmail) => {
      setStatus(leadId, "SENT");
      return resolve({ lead_id: leadId, status: "SENT", to: toEmail });
    },
  },

  decks: {
    create: async (leadId) => {
      const deck: PitchDeck = {
        id: decks.length + 1,
        lead_id: leadId,
        provider: "claude",
        status: "READY",
        title: `${findLead(leadId).company_name} pitch deck (mock)`,
        slide_count: 6,
        deck_url: null,
        outline: null,
        error_message: null,
        created_at: now(),
        completed_at: now(),
      };
      decks.push(deck);
      return resolve(deck);
    },
    list: async (leadId) => resolve(decks.filter((d) => d.lead_id === leadId)),
    upload: async (leadId, file) => {
      const deck: PitchDeck = {
        id: decks.length + 1,
        lead_id: leadId,
        provider: "upload",
        status: "READY",
        title: file.name,
        slide_count: null,
        deck_url: null,
        outline: null,
        error_message: null,
        created_at: now(),
        completed_at: now(),
      };
      decks.push(deck);
      return resolve(deck);
    },
  },

  config: {
    // The brand and company follow what Settings saved, as the real /config/public does.
    get: async () =>
      resolve({
        ...MOCK_CONFIG,
        brand: { ...settings.brand, accent_hex: accentHex(settings.brand.accent) },
        company: {
          ...MOCK_CONFIG.company,
          name: settings.company.name,
          tagline: settings.company.tagline,
          website: settings.company.website,
          sender_name: settings.company.sender.name,
          sender_email: settings.company.sender.email,
        },
      }),
  },

  spend: {
    get: async () => resolve(MOCK_SPEND),
  },

  guard: {
    list: async (status) => resolve(guardEvents.filter((g) => !status || g.status === status)),
    allow: async (id) => resolve(reviewGuard(id, "allowed")),
    block: async (id) => resolve(reviewGuard(id, "blocked")),
  },

  blacklist: {
    list: async () => resolve([...blacklist]),
    add: async (name, type = "company") => {
      const entry: BlacklistEntry = {
        id: Math.max(0, ...blacklist.map((b) => b.id)) + 1,
        name,
        type: type as BlacklistEntry["type"],
        added_at: now(),
      };
      blacklist.unshift(entry);
      return resolve({ id: entry.id, name, type });
    },
    remove: async (id) => {
      blacklist = blacklist.filter((b) => b.id !== id);
      return resolve(undefined);
    },
  },

  capabilities: {
    list: async () => resolve(capabilities),
    create: async (data) => {
      const capability: Capability = {
        ...data,
        id: Math.max(0, ...capabilities.map((c) => c.id)) + 1,
        created_at: now(),
      };
      capabilities.push(capability);
      return resolve(capability);
    },
    update: async (id, data) => {
      const index = capabilities.findIndex((c) => c.id === id);
      if (index < 0) throw new Error(`404: capability ${id} not found`);
      capabilities[index] = { ...capabilities[index], ...data };
      return resolve(capabilities[index]);
    },
    delete: async (id) => {
      capabilities = capabilities.filter((c) => c.id !== id);
    },
  },
  content: {
    calendar: async () =>
      resolve({
        enabled: true,
        cadence_days: 7,
        topics: [...MOCK_CONTENT_TOPICS, ...topics.filter((t) => t.status === "accepted").map((t) => t.topic)],
        next_due_at: (() => {
          const next = plan.filter((p) => p.status === "approved").sort((a, b) => a.due_on.localeCompare(b.due_on))[0];
          return next ? `${next.due_on}T00:00:00Z` : null;
        })(),
        publish_enabled: true,
        research_enabled: true,
        proposals: topics.filter((t) => t.status === "proposed"),
        plan_approval: true,
        social_enabled: true,
        social_platforms: ["linkedin", "facebook"],
        media_enabled: true,
        plan: plan.filter((p) => p.status !== "rejected").sort((a, b) => a.due_on.localeCompare(b.due_on)),
        posts: [...content].sort((a, b) => b.id - a.id),
      }),
    draft: async (topic) => {
      const chosen = topic || MOCK_CONTENT_TOPICS[2];
      const post: ContentPost = {
        id: Math.max(0, ...content.map((p) => p.id)) + 1,
        kind: "blog",
        status: "draft",
        topic: chosen,
        title: chosen,
        slug: chosen.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, ""),
        summary: "A mock draft written on demand.",
        body_markdown: `A mock draft about: ${chosen}.\n\n## First point\n\nSome detail.`,
        warnings: [],
        created_at: now(),
        updated_at: now(),
        reviewed_at: null,
        live: false,
        published_at: null,
        published_url: null,
        checks: [],
        social: [],
        media: [],
      };
      content.push(post);
      return resolve(post);
    },
    update: async (id, edit) => {
      const post = findPost(id);
      Object.assign(post, edit, { status: "draft", updated_at: now(), reviewed_at: null, checks: null });
      return resolve(post);
    },
    approve: async (id) => {
      const post = findPost(id);
      if (post.status !== "draft") throw new Error(`409: Only a draft can be approved; this one is ${post.status}`);
      if (post.warnings.length) throw new Error("409: Fix the flagged phrases before approving");
      Object.assign(post, { status: "approved", reviewed_at: now() });
      return resolve(post);
    },
    publish: async (id) => {
      const post = findPost(id);
      if (post.status !== "approved") throw new Error(`409: Only an approved post can be published; this one is ${post.status}`);
      Object.assign(post, {
        status: "published",
        live: true,
        published_at: post.published_at ?? now(),
        published_url: `https://harborline.example/blog/${post.slug}`,
        updated_at: now(),
      });
      return resolve(post);
    },
    unpublish: async (id) => {
      const post = findPost(id);
      if (!post.live) throw new Error("409: This post isn't live on the site");
      Object.assign(post, {
        status: post.status === "published" ? "approved" : post.status,
        live: false,
        published_at: null,
        published_url: null,
        updated_at: now(),
      });
      return resolve(post);
    },
    check: async (id) => {
      const post = findPost(id);
      post.checks = [];
      return resolve(post);
    },
    proposeTopics: async () => {
      const fresh: ContentTopic = {
        id: Math.max(0, ...topics.map((t) => t.id)) + 1,
        topic: "Cycle counts that planners actually trust",
        reason: "A mock proposal.",
        source_url: null,
        status: "proposed",
        created_at: now(),
      };
      topics.push(fresh);
      return resolve([fresh]);
    },
    plan: async (count = 4) => {
      const last = plan.filter((p) => p.status !== "rejected").map((p) => p.due_on).sort().pop() ?? "2026-12-21";
      const fresh: ContentSlot[] = Array.from({ length: count }, (_, i) => {
        const d = new Date(`${last}T00:00:00Z`);
        d.setUTCDate(d.getUTCDate() + 7 * (i + 1));
        return {
          id: Math.max(0, ...plan.map((p) => p.id)) + i + 1,
          due_on: d.toISOString().slice(0, 10),
          topic: MOCK_CONTENT_TOPICS[i % MOCK_CONTENT_TOPICS.length],
          headline: `Mock headline ${i + 1}`,
          angle: "A mock angle.",
          status: "proposed",
          post_id: null,
        };
      });
      plan.push(...fresh);
      return resolve(fresh);
    },
    editSlot: async (id, edit) => {
      const slot = findSlot(id);
      if (slot.status !== "proposed" && slot.status !== "approved") throw new Error(`409: A ${slot.status} slot can't be edited`);
      Object.assign(slot, edit, { status: "proposed" });
      return resolve(slot);
    },
    approveSlot: async (id) => reviewSlot(id, "approved"),
    rejectSlot: async (id) => reviewSlot(id, "rejected"),
    writeSlot: async (id) => {
      const slot = findSlot(id);
      if (slot.status !== "approved") throw new Error(`409: Only an approved slot can be written; this one is ${slot.status}`);
      const drafted = await mockApi.content.draft(slot.topic);
      const post = findPost(drafted.id);
      Object.assign(post, { title: slot.headline });
      Object.assign(slot, { status: "written", post_id: post.id });
      return resolve(post);
    },
    draftSocial: async (postId) => {
      const post = findPost(postId);
      if (post.status !== "approved" && post.status !== "published") {
        throw new Error("409: Approve the blog post before making social posts from it");
      }
      const row: SocialPost = {
        id: Math.max(0, ...content.flatMap((p) => p.social.map((s) => s.id))) + 1,
        content_post_id: postId,
        text: `A mock social post about: ${post.title}${post.published_url ? `\n\n${post.published_url}` : ""}`,
        platforms: ["linkedin", "facebook"],
        status: "draft",
        warnings: [],
        results: null,
        error: null,
        max_chars: 2000,
        created_at: now(),
        posted_at: null,
      };
      post.social.unshift(row);
      return resolve(row);
    },
    editSocial: async (id, text) => {
      const row = findSocial(id);
      Object.assign(row, { text, status: "draft", error: null, warnings: text.length > row.max_chars ? [`longer than ${row.max_chars} characters`] : [] });
      return resolve(row);
    },
    approveSocial: async (id) => {
      const row = findSocial(id);
      if (row.status !== "draft") throw new Error(`409: Only a draft can be reviewed; this one is ${row.status}`);
      if (row.warnings.length) throw new Error(`409: Fix these before approving: ${row.warnings.join(", ")}`);
      row.status = "approved";
      return resolve(row);
    },
    rejectSocial: async (id) => {
      const row = findSocial(id);
      if (row.status !== "draft") throw new Error(`409: Only a draft can be reviewed; this one is ${row.status}`);
      row.status = "rejected";
      return resolve(row);
    },
    postSocial: async (id) => {
      const row = findSocial(id);
      if (row.status !== "approved" && row.status !== "failed") throw new Error(`409: Only an approved post can go out; this one is ${row.status}`);
      Object.assign(row, {
        status: "posted",
        posted_at: now(),
        error: null,
        results: row.platforms.map((platform) => ({ platform, status: "success", url: `https://social.example/${platform}/mock` })),
      });
      return resolve(row);
    },
    draftNarration: async (postId) => {
      const post = findPost(postId);
      if (post.status !== "approved" && post.status !== "published") {
        throw new Error("409: Approve the blog post before making narration from it");
      }
      const row: ContentMedia = {
        id: Math.max(0, ...content.flatMap((p) => p.media.map((m) => m.id))) + 1,
        content_post_id: postId,
        script: `A mock narration script for: ${post.title}.`,
        status: "draft",
        has_audio: false,
        has_video: false,
        audio_bytes: 0,
        video_bytes: 0,
        error: null,
        created_at: now(),
        updated_at: now(),
      };
      post.media.unshift(row);
      return resolve(row);
    },
    editNarration: async (id, script) => {
      const row = findMedia(id);
      Object.assign(row, { script, status: "draft", has_audio: false, has_video: false, audio_bytes: 0, video_bytes: 0, error: null });
      return resolve(row);
    },
    approveNarration: async (id) => setMediaStatus(id, "draft", "approved"),
    rejectNarration: async (id) => setMediaStatus(id, "draft", "rejected"),
    produceMedia: async (id) => {
      const row = findMedia(id);
      if (row.status !== "approved") throw new Error(`409: Approve the script first; this one is ${row.status}`);
      Object.assign(row, { status: "produced", has_audio: true, has_video: true, audio_bytes: 960000, video_bytes: 1400000 });
      return resolve(row);
    },
    approveVideo: async (id) => setMediaStatus(id, "produced", "final"),
    acceptTopic: async (id) => reviewTopic(id, "accepted"),
    rejectTopic: async (id) => reviewTopic(id, "rejected"),
    reject: async (id) => {
      const post = findPost(id);
      if (post.status !== "draft") throw new Error(`409: Only a draft can be rejected; this one is ${post.status}`);
      Object.assign(post, { status: "rejected", reviewed_at: now() });
      return resolve(post);
    },
  },
  dms: {
    forLead: async (leadId) => resolve(dms.find((d) => d.lead_id === leadId) ?? null),
    draft: async (leadId) => {
      const existing = dms.find((d) => d.lead_id === leadId);
      if (existing?.status === "sent") throw new Error("409: this message was already sent");
      const text = dmText(leadId);
      const dm: LinkedInDm = existing ?? {
        id: Math.max(0, ...dms.map((d) => d.id)) + 1,
        lead_id: leadId,
        text,
        profile_url: engagerFor(leadId)?.person_url ?? null,
        status: "draft",
        max_chars: 300,
        warnings: [],
        created_at: now(),
        sent_at: null,
      };
      Object.assign(dm, { text, warnings: dmWarnings(text) });
      if (!existing) dms.push(dm);
      return resolve(dm);
    },
    edit: async (id, text) => {
      const dm = findDm(id);
      if (dm.status === "sent") throw new Error("409: this message was already sent");
      return resolve(Object.assign(dm, { text, warnings: dmWarnings(text) }));
    },
    markSent: async (id) => {
      const dm = findDm(id);
      if (dm.status === "sent") throw new Error("409: this message was already marked sent");
      return resolve(Object.assign(dm, { status: "sent" as const, sent_at: now() }));
    },
  },

  signals: {
    recent: async (limit = 8) => resolve(newestFirst(signals).slice(0, limit)),
    feed: async ({ kind, status } = {}) =>
      resolve(newestFirst(signals).filter((s) => (!kind || s.kind === kind) && (!status || s.status === status))),
    forLead: async (leadId) => {
      const lead = findLead(leadId);
      return resolve(newestFirst(signals.filter((s) => s.company_name === lead.company_name)));
    },
    addToPipeline: async (id) => {
      const signal = findSignal(id);
      let lead = leads.find((l) => l.company_name === signal.company_name);
      if (!lead) {
        const own = signals.filter((s) => s.company_name === signal.company_name);
        lead = {
          ...structuredClone(leads[0]),
          id: Math.max(...leads.map((l) => l.id)) + 1,
          company_name: signal.company_name,
          company_domain: signal.company_domain,
          job_title: signal.headline,
          job_url: signal.url,
          source: signal.kind,
          tech_stack: [],
          pain_point_summary: signal.summary,
          draft_pitch_text: null,
          status: "DRAFT",
          contact_name: null,
          contact_email: null,
          contact_title: null,
          stages: undefined,
          score: null,
          warmth: signal.company_warmth,
          signal_kinds: [...new Set(own.map((s) => s.kind))],
          signal_count: own.length,
          created_at: now(),
          updated_at: null,
        };
        leads.unshift(lead);
      }
      for (const s of signals) {
        if (s.company_name === signal.company_name && s.status !== "dismissed") {
          Object.assign(s, { lead_id: lead.id, status: "in_pipeline" });
        }
      }
      return resolve(signal);
    },
    dismiss: async (id) => resolve(Object.assign(findSignal(id), { status: "dismissed" })),
    refresh: async () => resolve({ found: signals.length, new: 0, leads_created: 0, skipped_sources: [] }),
    engagerWebhook: async () => resolve({ ...engagerWebhook, url: null }),
    createEngagerWebhook: async () => {
      const secret = Math.random().toString(36).slice(2, 14) + Math.random().toString(36).slice(2, 14);
      engagerWebhook = { enabled: true, hint: secret.slice(-4), created_at: now(), last_used_at: null, url: null };
      return resolve({ ...engagerWebhook, url: `https://api.pitchwire.example/hooks/engagers/${secret}` });
    },
    removeEngagerWebhook: async () => {
      engagerWebhook = { ...NO_WEBHOOK };
      return resolve(engagerWebhook);
    },
    importEngagers: async (text, postUrl) => {
      const { engagers, result } = parseEngagers(text);
      let added = 0;
      for (const e of engagers) {
        if (signals.some((s) => s.kind === "post_engagement" && s.person_name === e.name && s.company_name === e.company)) continue;
        const verb = /comment/i.test(e.action) ? "commented on" : /repost|share/i.test(e.action) ? "reposted" : "liked";
        const lead = leads.find((l) => l.company_name === e.company);
        signals.push({
          id: Math.max(...signals.map((s) => s.id)) + 1,
          company_name: e.company,
          company_domain: null,
          kind: "post_engagement",
          headline: `${e.name} ${verb} your post`,
          summary: e.title ? `${e.title}.` : "",
          source: "engagers",
          url: postUrl || null,
          occurred_at: now(),
          strength: 55,
          weight_now: 55,
          lead_id: lead?.id ?? null,
          status: lead ? "in_pipeline" : "new",
          company_warmth: 55,
          person_name: e.name,
          person_title: e.title || null,
          person_url: e.profileUrl || null,
        });
        added += 1;
      }
      return resolve({ ...result, added, duplicates: engagers.length - added });
    },
  },
  chats: {
    // start comes first so a chat exists for the others (lib/api.test.ts calls them in order)
    start: async (message, postId) => {
      const chat: Chat = {
        id: Math.max(0, ...chats.map((c) => c.id)) + 1,
        title: message.slice(0, 60),
        updated_at: now(),
        messages: [],
      };
      chats.push(chat);
      await mockTurn(chat, message, postId ?? null);
      return resolve(chat);
    },
    send: async (id, message, postId) => {
      const chat = findChat(id);
      await mockTurn(chat, message, postId ?? null);
      return resolve(chat);
    },
    list: async () =>
      resolve(
        [...chats]
          .sort((a, b) => b.updated_at.localeCompare(a.updated_at))
          .map(({ id, title, updated_at }) => ({ id, title, updated_at })),
      ),
    get: async (id) => resolve(findChat(id)),
    remove: async (id) => {
      chats = chats.filter((c) => c.id !== id);
    },
  },
};

function reviewGuard(id: number, status: "allowed" | "blocked"): GuardEvent {
  const event = guardEvents.find((g) => g.id === id);
  if (!event) throw new Error(`404: item ${id} not found`);
  if (event.status !== "held") throw new Error("409: this item was already reviewed");
  return Object.assign(event, { status, reviewed_at: now() });
}

function engagerFor(leadId: number): CompanySignal | undefined {
  const lead = findLead(leadId);
  return newestFirst(signals).find((s) => s.kind === "post_engagement" && s.company_name === lead.company_name);
}

function dmText(leadId: number): string {
  const lead = findLead(leadId);
  const person = engagerFor(leadId);
  const first = (person?.person_name ?? lead.contact_name ?? "there").split(" ")[0];
  const hook = person
    ? "Thanks for the comment on my forecasting post."
    : `Saw ${lead.company_name} is growing its operations team.`;
  return `Hi ${first}, ${hook} We help distributors cut stock-outs with demand forecasting. Open to a quick chat next week?`;
}

function dmWarnings(text: string): string[] {
  return text.length > 300 ? [`${text.length} characters; a connection note allows 300`] : [];
}

function findDm(id: number): LinkedInDm {
  const dm = dms.find((d) => d.id === id);
  if (!dm) throw new Error(`404: message ${id} not found`);
  return dm;
}

function newestFirst(list: CompanySignal[]): CompanySignal[] {
  return [...list].sort((a, b) => b.occurred_at.localeCompare(a.occurred_at));
}

function findSignal(id: number): CompanySignal {
  const signal = signals.find((s) => s.id === id);
  if (!signal) throw new Error(`404: signal ${id} not found`);
  return signal;
}

function findChat(id: number): Chat {
  const chat = chats.find((c) => c.id === id);
  if (!chat) throw new Error(`404: chat ${id} not found`);
  return chat;
}

async function mockTurn(chat: Chat, message: string, postId: number | null): Promise<void> {
  const nextId = () => Math.max(0, ...chats.flatMap((c) => c.messages.map((m) => m.id))) + 1;
  chat.messages.push({ id: nextId(), role: "user", text: message, steps: [], refs: emptyRefs(), created_at: now() });
  const reply = await mockAgent(message, postId, {
    latestPost: () => [...content].sort((a, b) => b.id - a.id)[0],
    post: (id) => content.find((p) => p.id === id),
    draft: (topic) => mockApi.content.draft(topic),
    rewrite: (id, instructions) => {
      const post = findPost(id);
      const shorter = /shorter|cut|trim/i.test(instructions);
      const body = shorter
        ? post.body_markdown.split("\n\n").slice(0, 3).join("\n\n")
        : `${post.body_markdown}\n\n_Edited by the assistant: ${instructions}_`;
      return mockApi.content.update(id, { title: post.title, summary: post.summary, body_markdown: body });
    },
    proposeTopics: () => mockApi.content.proposeTopics(),
    plan: (count) => mockApi.content.plan(count),
    social: (id) => mockApi.content.draftSocial(id),
    script: (id) => mockApi.content.draftNarration(id),
  });
  chat.messages.push({ id: nextId(), role: "assistant", created_at: now(), ...reply });
  chat.updated_at = now();
}

function findMedia(id: number): ContentMedia {
  const row = content.flatMap((p) => p.media).find((m) => m.id === id);
  if (!row) throw new Error(`404: media ${id} not found`);
  return row;
}

function setMediaStatus(id: number, from: ContentMedia["status"], to: ContentMedia["status"]): Promise<ContentMedia> {
  const row = findMedia(id);
  if (row.status !== from) throw new Error(`409: This one is ${row.status}`);
  row.status = to;
  return resolve(row);
}

function findSocial(id: number): SocialPost {
  const row = content.flatMap((p) => p.social).find((s) => s.id === id);
  if (!row) throw new Error(`404: social post ${id} not found`);
  return row;
}

function findSlot(id: number): ContentSlot {
  const slot = plan.find((p) => p.id === id);
  if (!slot) throw new Error(`404: slot ${id} not found`);
  return slot;
}

function reviewSlot(id: number, status: "approved" | "rejected"): Promise<ContentSlot> {
  const slot = findSlot(id);
  if (slot.status !== "proposed") throw new Error(`409: Only a proposed slot can be reviewed; this one is ${slot.status}`);
  slot.status = status;
  return resolve(slot);
}

function reviewTopic(id: number, status: "accepted" | "rejected"): Promise<ContentTopic> {
  const topic = topics.find((t) => t.id === id);
  if (!topic) throw new Error(`404: topic ${id} not found`);
  if (topic.status !== "proposed") throw new Error(`409: This topic was already ${topic.status}`);
  topic.status = status;
  return resolve(topic);
}

function findPost(id: number): ContentPost {
  const post = content.find((p) => p.id === id);
  if (!post) throw new Error(`404: post ${id} not found`);
  return post;
}
