/** Sample buying signals for the mock dashboard (M49). Fictional companies and *.example links. */
import type { CompanySignal } from "../types";

const day = 24 * 60 * 60 * 1000;
const ago = (days: number) => new Date(Date.UTC(2026, 11, 23) - days * day).toISOString();

/** Same rule as the backend: weight halves every 30 days. */
export function decayed(strength: number, occurredAt: string, now = Date.UTC(2026, 11, 23)): number {
  const days = Math.max(0, (now - Date.parse(occurredAt)) / day);
  return Math.round(strength * Math.pow(0.5, days / 30));
}

function signal(s: Omit<CompanySignal, "weight_now">): CompanySignal {
  return { ...s, weight_now: decayed(s.strength, s.occurred_at) };
}

export const MOCK_SIGNALS: CompanySignal[] = [
  signal({
    id: 1, company_name: "Riverbend Foods Distribution", company_domain: "riverbendfoods.example",
    kind: "funding", headline: "Raised a $14M Series B",
    summary: "Form D filed for $14,000,000 in equity; the release says the money goes to warehouse automation.",
    source: "sec_edgar", url: "https://sec.example/form-d/riverbend", occurred_at: ago(6), strength: 60, lead_id: 1,
  }),
  signal({
    id: 2, company_name: "Riverbend Foods Distribution", company_domain: "riverbendfoods.example",
    kind: "leadership_hire", headline: "Named a new VP of Operations",
    summary: "Dana Ortiz joins from a national grocer to lead fulfilment across four sites.",
    source: "serpapi_news", url: "https://news.example/riverbend-vp-ops", occurred_at: ago(11), strength: 50, lead_id: 1,
  }),
  signal({
    id: 3, company_name: "Riverbend Foods Distribution", company_domain: "riverbendfoods.example",
    kind: "job_posting", headline: "Hiring: Inventory Planning Analyst",
    summary: "Posting mentions stockouts, a new WMS and weekly demand forecasts.",
    source: "adzuna", url: "https://jobs.example/riverbend-analyst", occurred_at: ago(3), strength: 40, lead_id: 1,
  }),
  signal({
    id: 4, company_name: "Granite Hardware Supply", company_domain: "granitehardware.example",
    kind: "tech_adoption", headline: "Started using a cloud data warehouse",
    summary: "First seen in their job postings 3 weeks ago, alongside a new BI tool.",
    source: "theirstack", url: null, occurred_at: ago(21), strength: 45, lead_id: 2,
  }),
  signal({
    id: 5, company_name: "Granite Hardware Supply", company_domain: "granitehardware.example",
    kind: "job_posting", headline: "Hiring: Supply Chain Data Analyst",
    summary: "Posting asks for forecasting and dashboarding across 30 stores.",
    source: "theirstack", url: "https://jobs.example/granite-analyst", occurred_at: ago(9), strength: 40, lead_id: 2,
  }),
  signal({
    id: 6, company_name: "Pacific Crossdock 3PL", company_domain: "pacificcrossdock.example",
    kind: "company_news", headline: "Opening a second crossdock in Tacoma",
    summary: "Expansion adds 180,000 sq ft and 60 jobs by spring.",
    source: "serpapi_news", url: "https://news.example/pacific-tacoma", occurred_at: ago(2), strength: 35, lead_id: 3,
  }),
  signal({
    id: 7, company_name: "Northwind Cold Chain", company_domain: "northwindcold.example",
    kind: "funding", headline: "Raised a $6M seed round",
    summary: "Form D filed for $6,000,000; no Pitchwire lead yet, so one was created to research.",
    source: "sec_edgar", url: "https://sec.example/form-d/northwind", occurred_at: ago(1), strength: 60, lead_id: null,
  }),
];

/** Warmth of one company: its signals' decayed weights added up, capped at 100. */
export function warmthOf(companyName: string): number {
  const total = MOCK_SIGNALS.filter((s) => s.company_name === companyName).reduce((n, s) => n + s.weight_now, 0);
  return Math.min(100, total);
}
