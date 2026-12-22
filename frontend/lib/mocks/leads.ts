import type { Lead, LeadScore, LeadStage, PipelineStats, StageStatus } from "../types";

// Fictional leads for the Harborline demo config (config.demo). Signal keys match signals.yaml.

const nullContact = {
  contact_name: null,
  contact_email: null,
  contact_title: null,
  company_domain: null,
  company_size: null,
};

// What the fake scorer returns for the demo pack (config.demo/scoring.yaml): scores 1-5 in order.
export const MOCK_SCORE: LeadScore = {
  pack_id: "operations_maturity",
  pack_name: "Operations analytics maturity",
  dimensions: [
    { key: "data_integration", label: "Data integration", score: 1 },
    { key: "reporting_automation", label: "Reporting automation", score: 2 },
    { key: "forecasting_capability", label: "Forecasting capability", score: 3 },
    { key: "inventory_control", label: "Inventory control", score: 4 },
    { key: "analytics_team", label: "Analytics team", score: 5 },
  ],
  total: 45,
  tier: "Developing",
  gaps: [
    {
      key: "data_integration",
      recommendation: "Start with one integrated model of warehouse and order data.",
    },
  ],
};

export const MOCK_LEADS: Lead[] = [
  {
    id: 1,
    company_name: "Riverbend Foods Distribution",
    job_title: "Warehouse Operations Analyst",
    job_url: "https://jobs.example/riverbend-warehouse-analyst",
    source: "adzuna",
    tech_stack: ["WMS", "SQL", "Tableau"],
    signal_category: "WAREHOUSE_ANALYTICS",
    is_recruiter: false,
    pain_point_summary:
      "Pick errors are found days late across three sites. No shared view of accuracy by shift or SKU family.",
    draft_pitch_text:
      "Saw your Warehouse Operations Analyst posting: the line about tracking pick accuracy across three sites stood out. We helped a regional food distributor cut mis-picks by 38% with one daily view by site, shift and SKU family. Happy to share how it was set up, or walk you through it in 15 minutes.",
    status: "DRAFT",
    created_at: "2026-12-01T09:00:00",
    updated_at: null,
    ...nullContact,
    score: MOCK_SCORE,
  },
  {
    id: 2,
    company_name: "Granite Hardware Supply",
    job_title: "Demand Planner",
    job_url: "https://jobs.example/granite-demand-planner",
    source: "serpapi",
    tech_stack: ["ERP", "Excel", "Python"],
    signal_category: "DEMAND_FORECASTING",
    is_recruiter: false,
    pain_point_summary:
      "Buyers forecast from last year's sales in spreadsheets. Spring stockouts and autumn overstock.",
    draft_pitch_text: null,
    status: "DRAFT",
    created_at: "2026-12-02T10:30:00",
    updated_at: null,
    ...nullContact,
  },
  {
    id: 3,
    company_name: "Pacific Crossdock 3PL",
    job_title: "Logistics Data Analyst",
    job_url: "https://jobs.example/pacific-crossdock-logistics-analyst",
    source: "theirstack",
    tech_stack: ["TMS", "Looker", "dbt"],
    signal_category: "TRANSPORT_VISIBILITY",
    is_recruiter: false,
    pain_point_summary: "Carrier data arrives in different formats, so on-time performance is argued from anecdotes.",
    draft_pitch_text:
      "Your Logistics Data Analyst role mentions reconciling carrier feeds. We built lane-level carrier scorecards for a cross-border 3PL and they renegotiated three lanes, saving 9% on freight. Worth a short call?",
    status: "APPROVED",
    created_at: "2026-12-03T08:15:00",
    updated_at: null,
    ...nullContact,
    contact_name: "Dana Whitfield",
    contact_email: "dana.whitfield@pacific-crossdock.example",
    contact_title: "Director of Operations",
    company_domain: "pacific-crossdock.example",
    company_size: "200-500",
    email_verification: {
      email: "dana.whitfield@pacific-crossdock.example",
      status: "valid",
      verified_at: "2026-12-03T08:20:00",
    },
  },
  {
    id: 4,
    company_name: "Alder Medical Supply",
    job_title: "Inventory Analyst",
    job_url: "https://jobs.example/alder-inventory-analyst",
    source: "jsearch",
    tech_stack: ["ERP", "SQL"],
    signal_category: "INVENTORY_OPTIMIZATION",
    is_recruiter: false,
    pain_point_summary: "Blanket safety-stock rules over-stock slow movers and still run short on critical items.",
    draft_pitch_text: null,
    status: "DRAFT",
    created_at: "2026-12-04T11:00:00",
    updated_at: null,
    ...nullContact,
    contact_name: "Morgan Reyes",
    contact_email: "morgan.reyes@alder-medical.example",
    contact_title: "VP Supply Chain",
    company_domain: "alder-medical.example",
    email_verification: null,
  },
  {
    id: 5,
    company_name: "Example Talent Partners",
    job_title: "Supply Chain Analyst (contract)",
    job_url: "https://jobs.example/talent-partners-contract",
    source: "adzuna",
    tech_stack: ["Excel"],
    signal_category: "GENERAL_OPERATIONS",
    is_recruiter: true,
    pain_point_summary: null,
    draft_pitch_text: null,
    status: "REJECTED",
    rejection_reason: "Staffing agency posting on behalf of a client.",
    created_at: "2026-12-05T13:00:00",
    updated_at: null,
    ...nullContact,
  },
];

const FILLER_SIGNALS = [
  "DEMAND_FORECASTING",
  "WAREHOUSE_ANALYTICS",
  "INVENTORY_OPTIMIZATION",
  "REPORTING_MODERNIZATION",
  "TRANSPORT_VISIBILITY",
  "DEMAND_FORECASTING",
  "GENERAL_OPERATIONS",
];

// Filler leads so the list has a second page (M14-C7). Fictional `.example` companies only.
const FILLER_LEADS: Lead[] = Array.from({ length: 20 }, (_, i) => ({
  ...structuredClone(MOCK_LEADS[1]),
  id: 6 + i,
  company_name: `Example Distributor ${i + 1}`,
  job_url: `https://jobs.example/postings/filler-${i + 1}`,
  company_domain: `distributor${i + 1}.example`,
  score: null,
  draft_pitch_text: null,
  created_at: `2026-11-${String(28 - i).padStart(2, "0")}T09:00:00`,
  // Spread across the demo's signal categories so the Overview looks like a real mix.
  signal_category: FILLER_SIGNALS[i % FILLER_SIGNALS.length],
}));
// Two filler leads were sent a pitch, so the follow-up queue has something in it (M21).
for (const lead of FILLER_LEADS.slice(0, 2)) {
  lead.status = "SENT";
  lead.contact_name = "Riley Chen";
  lead.contact_email = `ops@${lead.company_domain}`;
  lead.contact_title = "Operations Manager";
  lead.email_verification = { email: `ops@${lead.company_domain}`, status: "valid", verified_at: "2026-12-08T09:00:00" };
}
MOCK_LEADS.push(...FILLER_LEADS);

function count(status: Lead["status"]): number {
  return MOCK_LEADS.filter((l) => l.status === status).length;
}

export const MOCK_STATS: PipelineStats = {
  draft: count("DRAFT"),
  approved: count("APPROVED"),
  rejected: count("REJECTED"),
  sent: count("SENT"),
  total: MOCK_LEADS.length,
  filtered: 7,
};

const STAGE_KEYS = ["search", "noise_gate", "scoring", "contact", "research", "pitch"] as const;

/** Stage rows as the backend returns them: lead 1 fully done, lead 2 with a failed contact. */
export function mockStages(lead: Lead): LeadStage[] {
  return STAGE_KEYS.map((stage) => {
    let status: StageStatus = "done";
    let error: string | null = null;
    if (stage === "scoring" && !lead.score) status = "pending";
    if (stage === "pitch" && !lead.draft_pitch_text) status = "pending";
    if (stage === "research" && lead.id !== 1) {
      status = "skipped";
      error = "Research is off for this lead";
    }
    if (stage === "contact" && !lead.contact_email) {
      status = lead.id === 2 ? "failed" : "skipped";
      error = lead.id === 2 ? "Apollo returned HTTP 429" : "No enrichment provider keys are set";
    }
    return {
      stage,
      status,
      error,
      updated_at: lead.created_at,
      retryable: stage === "scoring" || stage === "contact" || stage === "research" || stage === "pitch",
    };
  });
}
