/**
 * Mock implementation of `api` for NEXT_PUBLIC_USE_MOCKS=1.
 *
 * Every function resolves from in-memory copies of the fixtures in this folder and never calls
 * `fetch`. Mutations change the in-memory copies so a click-through behaves sensibly; reloading
 * the page resets them.
 */
import type { Api } from "../api";
import type { Capability, Lead, PitchDeck } from "../types";
import {
  MOCK_CAPABILITIES,
  MOCK_CONFIG,
  MOCK_LEADS,
  MOCK_OUTREACH,
  MOCK_SCORE,
  MOCK_SPEND,
  MOCK_STATS,
} from "./data";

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
    list: async (status) =>
      resolve(status ? leads.filter((l) => l.status === status) : leads),
    stats: async () => resolve(MOCK_STATS),
    get: async (id) => resolve(findLead(id)),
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
        last_run: null,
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
