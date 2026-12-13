import type { Lead } from "../types";

const nullContact = {
  contact_name: null,
  contact_email: null,
  contact_title: null,
  company_domain: null,
  company_size: null,
  data_maturity_score: null,
  ai_readiness_score: null,
};

export const MOCK_LEADS: Lead[] = [
  {
    id: 1,
    company_name: "Contoso Logistics",
    job_title: "Head of Data & Analytics",
    job_url: "https://linkedin.com/jobs/view/contoso-logistics-data",
    source: "linkedin",
    tech_stack: ["Microsoft Fabric", "Power BI", "OneLake"],
    signal_category: "FABRIC_TRANSITION",
    is_recruiter: false,
    pain_point_summary:
      "Fragmented reporting across 12 plant sites. No unified KPI visibility. 5-day monthly close cycle.",
    draft_pitch_text:
      "Saw your Head of Data & Analytics posting — the 'unified reporting across sites' requirement stood out. We just finished a similar project for a manufacturing group: 12 sites, same problem, now on a 4-hour close cycle via Microsoft Fabric. Happy to share the architecture if it's useful — or show you the live dashboard in 15 minutes.",
    status: "DRAFT",
    created_at: "2026-04-01T09:00:00",
    updated_at: null,
    ...nullContact,
  },
  {
    id: 2,
    company_name: "Northwind Capital Partners",
    job_title: "VP of Finance Technology",
    job_url: "https://indeed.com/jobs/northwind-capital-vp-fintech",
    source: "indeed",
    tech_stack: ["Azure Synapse", "Power BI Embedded", "Azure Data Factory"],
    signal_category: "GOVERNANCE_GAP",
    is_recruiter: false,
    pain_point_summary:
      "Risk analytics team hitting production databases. Compliance risk. No analytical isolation.",
    draft_pitch_text:
      "Your VP of FinTech JD mentions 'separating analytics from production workloads' — we solved exactly this for a similar-sized financial services firm. Moved their risk analytics to Synapse, achieved SOC 2 compliance, 8x query speed improvement. Worth a 15-minute call?",
    status: "DRAFT",
    created_at: "2026-04-03T14:30:00",
    updated_at: null,
    ...nullContact,
  },
  {
    id: 3,
    company_name: "Tailspin Healthcare",
    job_title: "CTO",
    job_url: "https://linkedin.com/jobs/tailspin-healthcare-cto",
    source: "linkedin",
    tech_stack: ["Azure Synapse", "Microsoft Purview"],
    signal_category: "GOVERNANCE_GAP",
    is_recruiter: false,
    pain_point_summary:
      "No self-serve reporting. IT backlog of 3 weeks for every dashboard request.",
    draft_pitch_text:
      "Your CTO role mentions resolving a reporting backlog — we eliminated a 3-week IT queue for a retail group by building a governed self-serve Power BI model in 8 weeks. 40 business users, zero IT dependency on day-one. Here's the case study if relevant.",
    status: "APPROVED",
    created_at: "2026-04-05T11:15:00",
    updated_at: "2026-04-06T09:00:00",
    ...nullContact,
  },
  {
    id: 4,
    company_name: "Adventure Works Media",
    job_title: "Director of Business Intelligence",
    job_url: "https://news.ycombinator.com/jobs#adventure-works",
    source: "hackernews",
    tech_stack: ["Power BI Premium", "Azure Analysis Services"],
    signal_category: "GENERAL_MSFT",
    is_recruiter: false,
    pain_point_summary:
      "No unified KPI visibility. Multiple BI tools in use. Consolidation required.",
    draft_pitch_text:
      "Saw the Director of BI opening — consolidating fragmented BI tools is usually the hardest part. We ran that playbook for a media group recently: standardised on Power BI Premium, decommissioned three other tools, saved $180k in licensing. Happy to walk through the approach.",
    status: "DRAFT",
    created_at: "2026-04-08T08:45:00",
    updated_at: null,
    ...nullContact,
  },
  {
    id: 5,
    company_name: "Fabrikam Retail",
    job_title: "Head of Digital Transformation",
    job_url: "https://linkedin.com/jobs/fabrikam-retail-digital",
    source: "linkedin",
    tech_stack: ["Microsoft Fabric", "OneLake", "Azure OpenAI"],
    signal_category: "FABRIC_TRANSITION",
    is_recruiter: false,
    pain_point_summary:
      "Legacy DW migration. Unclear ownership of data assets. AI readiness gap.",
    draft_pitch_text: null,
    status: "REJECTED",
    created_at: "2026-04-10T16:00:00",
    updated_at: "2026-04-11T10:00:00",
    ...nullContact,
  },
];

export const MOCK_STATS = {
  new: 0,
  draft: 3,
  approved: 1,
  rejected: 1,
  filtered: 0,
  sent: 0,
  total: 5,
};
