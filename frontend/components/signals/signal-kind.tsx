/** Labels and icons for buying-signal kinds (M49). Unknown kinds fall back to a generic label. */
import { Briefcase, Building2, Cpu, Landmark, Newspaper, TrendingUp, UserPlus, type LucideIcon } from "lucide-react";

const KINDS: Record<string, { label: string; icon: LucideIcon }> = {
  job_posting: { label: "Hiring", icon: Briefcase },
  funding: { label: "Funding", icon: TrendingUp },
  tech_adoption: { label: "New tech", icon: Cpu },
  leadership_hire: { label: "New leader", icon: UserPlus },
  company_news: { label: "News", icon: Newspaper },
  public_tender: { label: "Tender", icon: Landmark },
};

export function kindInfo(kind: string): { label: string; icon: LucideIcon } {
  return KINDS[kind] ?? { label: kind.replace(/_/g, " "), icon: Building2 };
}

const SOURCES: Record<string, string> = {
  sec_edgar: "SEC filing",
  ted: "TED (EU tenders)",
  canadabuys: "CanadaBuys",
  serpapi_news: "News",
  theirstack: "TheirStack",
  adzuna: "Adzuna",
  serpapi: "Google Jobs",
  jsearch: "JSearch",
};

export function sourceLabel(source: string): string {
  return SOURCES[source] ?? source;
}

/** "closes in 9 days", "closes today", "closed" for a tender deadline. */
export function closesIn(iso: string, now = Date.now()): string {
  const days = Math.ceil((Date.parse(iso) - now) / 86_400_000);
  if (days < 0) return "closed";
  if (days === 0) return "closes today";
  if (days === 1) return "closes tomorrow";
  return `closes in ${days} days`;
}

export function daysAgo(iso: string, now = Date.now()): string {
  const days = Math.floor((now - Date.parse(iso)) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 30) return `${days} days ago`;
  const months = Math.floor(days / 30);
  return months === 1 ? "a month ago" : `${months} months ago`;
}
