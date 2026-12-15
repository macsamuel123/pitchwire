import type { Lead, LeadScore, PipelineStats } from "../types";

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
    tech_stack: ["WMS", "SQL", "Power BI"],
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
    tech_stack: ["TMS", "Snowflake", "dbt"],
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

export const MOCK_STATS: PipelineStats = {
  new: 0,
  draft: 3,
  approved: 1,
  rejected: 1,
  filtered: 0,
  sent: 0,
  total: 5,
};
