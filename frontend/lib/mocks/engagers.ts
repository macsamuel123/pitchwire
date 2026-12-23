/** A small CSV reader for the mock engager import (M51). The backend's rules, simplified. */
import type { EngagerImportResult } from "../types";

export interface Engager {
  name: string;
  title: string;
  company: string;
  profileUrl: string;
  action: string;
}

function cells(line: string): string[] {
  const out: string[] = [];
  let cur = "";
  let quoted = false;
  for (const ch of line) {
    if (ch === '"') quoted = !quoted;
    else if (ch === "," && !quoted) {
      out.push(cur.trim());
      cur = "";
    } else cur += ch;
  }
  out.push(cur.trim());
  return out;
}

const COLUMNS: Record<keyof Engager, string[]> = {
  name: ["name", "full name", "full_name"],
  title: ["headline", "title", "job title", "job_title"],
  company: ["company", "company name", "company_name", "organization"],
  profileUrl: ["profile url", "profile_url", "linkedin url", "linkedin", "url"],
  action: ["engagement", "engagement type", "reaction", "action", "type"],
};

export function parseEngagers(text: string): { engagers: Engager[]; result: EngagerImportResult } {
  const lines = text.split(/\r?\n/).filter((l) => l.trim());
  const header = cells(lines[0] ?? "").map((h) => h.toLowerCase());
  const index = (key: keyof Engager) => header.findIndex((h) => COLUMNS[key].includes(h));
  const engagers: Engager[] = [];
  const skipped: string[] = [];
  lines.slice(1).forEach((line, i) => {
    const row = cells(line);
    const get = (key: keyof Engager) => (index(key) >= 0 ? row[index(key)] ?? "" : "");
    const engager = { name: get("name"), title: get("title"), company: get("company"), profileUrl: get("profileUrl"), action: get("action") };
    if (!engager.name) skipped.push(`row ${i + 2}: no name`);
    else if (!engager.company) skipped.push(`row ${i + 2}: no company`);
    else engagers.push(engager);
  });
  return {
    engagers,
    result: { rows: lines.length - 1, added: engagers.length, duplicates: 0, skipped: skipped.length, skipped_reasons: skipped.slice(0, 20) },
  };
}
