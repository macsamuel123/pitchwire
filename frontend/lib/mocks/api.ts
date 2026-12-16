/**
 * Mock implementation of `api` for NEXT_PUBLIC_USE_MOCKS=1.
 *
 * Every function resolves from in-memory copies of the fixtures in this folder and never calls
 * `fetch`. Mutations change the in-memory copies so a click-through behaves sensibly; reloading
 * the page resets them.
 */
import type { Api } from "../api";
import { LEADS_PAGE_SIZE } from "../paging";
import type { Capability, ComplianceResult, Lead, PitchDeck } from "../types";
import {
  MOCK_CAPABILITIES,
  MOCK_CONFIG,
  MOCK_LEADS,
  MOCK_OUTREACH,
  MOCK_SCORE,
  MOCK_SPEND,
} from "./data";
import { mockStages } from "./leads";

const MOCK_QUERIES = ["supply chain analyst", "demand planner", "warehouse operations analyst"];

let leads: Lead[] = structuredClone(MOCK_LEADS);
let capabilities: Capability[] = structuredClone(MOCK_CAPABILITIES);
let queries: string[] = [...MOCK_QUERIES];
const decks: PitchDeck[] = [];

/** Restore every fixture (used by tests). */
export function resetMocks(): void {
  leads = structuredClone(MOCK_LEADS);
  capabilities = structuredClone(MOCK_CAPABILITIES);
  queries = [...MOCK_QUERIES];
  decks.length = 0;
}

const now = () => new Date().toISOString();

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
    score: async (id) => {
      const lead = findLead(id);
      lead.score = structuredClone(MOCK_SCORE);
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
  },

  noiseGate: {
    log: async () => resolve([]),
  },

  outreach: {
    list: async () => resolve(MOCK_OUTREACH),
    complianceCheck: async (leadId, toEmail, subject) => {
      const lead = findLead(leadId);
      const unsubscribe = `https://api.harborline.example/unsubscribe?token=mock-${leadId}`;
      const footer =
        `${MOCK_CONFIG.company.name} · 400-1 Harbour Lane, Vancouver, BC V6C 0A1, Canada.\n` +
        `Unsubscribe: ${unsubscribe} (takes effect within 10 business days)`;
      const deceptive = ["RE:", "FWD:", "Final notice"].find((p) =>
        subject.toLowerCase().includes(p.toLowerCase()),
      );
      const results: ComplianceResult[] = [
        { rule_id: "ca-sender-identity", region: "CA", passed: true, reason: "Sender name and postal address are in the message" },
        { rule_id: "ca-unsubscribe", region: "CA", passed: true, reason: "The unsubscribe link is in the message" },
        { rule_id: "ca-unsubscribe-timing", region: "CA", passed: true, reason: "Contains “within 10 business days”" },
        { rule_id: "ca-suppression", region: "CA", passed: true, reason: "The recipient is not suppressed" },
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
    get: async () => resolve(MOCK_CONFIG),
  },

  spend: {
    get: async () => resolve(MOCK_SPEND),
  },

  blacklist: {
    add: async (name, type = "company") => resolve({ id: Date.now(), name, type }),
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
};
