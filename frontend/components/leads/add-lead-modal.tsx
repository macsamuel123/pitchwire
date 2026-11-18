"use client";

import { useState, useRef, useCallback } from "react";
import { useMutation } from "@tanstack/react-query";
import { Upload, FileText, Check, AlertCircle } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

interface Props {
  onClose: () => void;
  onCreated: () => void;
}

type Tab = "manual" | "csv";

interface ParsedRow {
  company_name: string;
  job_title: string;
  contact_name: string;
  contact_email: string;
  contact_title: string;
  company_domain: string;
}

// Minimal RFC-4180 CSV parser — handles quoted commas and newlines
function parseCSVText(text: string): { headers: string[]; rows: string[][] } {
  const lines: string[] = [];
  let cur = "";
  let inQ = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (ch === '"') {
      if (inQ && text[i + 1] === '"') { cur += '"'; i++; }
      else inQ = !inQ;
    } else if (ch === "\n" && !inQ) {
      lines.push(cur); cur = "";
    } else if (ch === "\r") {
      // skip
    } else {
      cur += ch;
    }
  }
  if (cur) lines.push(cur);

  function splitLine(line: string): string[] {
    const fields: string[] = [];
    let field = ""; let inQQ = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === '"') {
        if (inQQ && line[i + 1] === '"') { field += '"'; i++; }
        else inQQ = !inQQ;
      } else if (ch === "," && !inQQ) {
        fields.push(field.trim()); field = "";
      } else { field += ch; }
    }
    fields.push(field.trim());
    return fields;
  }

  if (!lines.length) return { headers: [], rows: [] };
  const headers = splitLine(lines[0]);
  const rows = lines.slice(1).filter((l) => l.trim()).map(splitLine);
  return { headers, rows };
}

function col(headers: string[], row: string[], ...keys: string[]): string {
  for (const key of keys) {
    const i = headers.findIndex((h) => h.toLowerCase().includes(key.toLowerCase()));
    if (i >= 0 && row[i]) return row[i].trim();
  }
  return "";
}

function extractDomain(website: string): string {
  if (!website) return "";
  try {
    const url = website.startsWith("http") ? website : `https://${website}`;
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return website.replace(/^https?:\/\/(www\.)?/, "").split("/")[0];
  }
}

function mapRow(headers: string[], row: string[]): ParsedRow {
  const title = col(headers, row, "title");
  return {
    company_name: col(headers, row, "company name for emails", "company"),
    job_title: title || "Contact",
    contact_title: title,
    contact_name: [col(headers, row, "first name"), col(headers, row, "last name")].filter(Boolean).join(" "),
    contact_email: col(headers, row, "email"),
    company_domain: extractDomain(col(headers, row, "website")),
  };
}

// ── Manual form ───────────────────────────────────────────────────────────────

function ManualForm({ onCreated }: { onCreated: () => void }) {
  const [company, setCompany] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [jobUrl, setJobUrl] = useState("");
  const [domain, setDomain] = useState("");
  const [jd, setJd] = useState("");

  const mutation = useMutation({
    mutationFn: () =>
      api.leads.create({
        company_name: company,
        job_title: jobTitle,
        job_url: jobUrl || undefined,
        company_domain: domain || undefined,
        raw_jd: jd || undefined,
        source: "manual",
      }),
    onSuccess: onCreated,
  });

  const inp = "w-full border border-gray-200 rounded-apple-input px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-apple-blue";

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div>
          <label className="text-xs font-medium text-apple-subtext mb-1 block">Company Name *</label>
          <input value={company} onChange={(e) => setCompany(e.target.value)} placeholder="Acme Corp" className={inp} />
        </div>
        <div>
          <label className="text-xs font-medium text-apple-subtext mb-1 block">Company Domain</label>
          <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="acme.com" className={inp} />
        </div>
      </div>
      <div>
        <label className="text-xs font-medium text-apple-subtext mb-1 block">Job Title *</label>
        <input value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} placeholder="Azure Data Engineer" className={inp} />
      </div>
      <div>
        <label className="text-xs font-medium text-apple-subtext mb-1 block">Job URL</label>
        <input value={jobUrl} onChange={(e) => setJobUrl(e.target.value)} placeholder="https://..." className={inp} />
      </div>
      <div>
        <label className="text-xs font-medium text-apple-subtext mb-1 block">Job Description</label>
        <textarea value={jd} onChange={(e) => setJd(e.target.value)} rows={5} placeholder="Paste the full job description here for best AI scoring..." className={`${inp} resize-none`} />
      </div>
      <button
        onClick={() => mutation.mutate()}
        disabled={!company || !jobTitle || mutation.isPending}
        className="w-full py-3 bg-apple-blue text-white text-sm font-medium rounded-apple-input disabled:opacity-50 hover:bg-blue-600 transition-colors min-h-[44px]"
      >
        {mutation.isPending ? "Creating..." : "Create Lead"}
      </button>
      {mutation.isError && (
        <p className="text-xs text-red-500">{(mutation.error as Error)?.message ?? "Failed to create lead."}</p>
      )}
    </div>
  );
}

// ── CSV import ────────────────────────────────────────────────────────────────

function CsvImport({ onCreated }: { onCreated: () => void }) {
  const [rows, setRows] = useState<ParsedRow[] | null>(null);
  const [fileName, setFileName] = useState("");
  const [parseError, setParseError] = useState("");
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const processFile = useCallback((file: File) => {
    setParseError("");
    setRows(null);
    setFileName(file.name);
    const reader = new FileReader();
    reader.onload = (e) => {
      const text = e.target?.result as string;
      const { headers, rows: rawRows } = parseCSVText(text);
      if (!headers.length) { setParseError("Could not parse CSV — make sure it has a header row."); return; }
      const mapped = rawRows.map((r) => mapRow(headers, r)).filter((r) => r.company_name);
      if (!mapped.length) { setParseError("No rows with a Company Name found. Check column headers."); return; }
      setRows(mapped);
    };
    reader.readAsText(file);
  }, []);

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    if (file?.name.endsWith(".csv")) processFile(file);
    else setParseError("Please drop a .csv file.");
  }, [processFile]);

  const importMutation = useMutation({
    mutationFn: async (toImport: ParsedRow[]) => {
      setProgress({ done: 0, total: toImport.length });
      for (let i = 0; i < toImport.length; i++) {
        const r = toImport[i];
        await api.leads.create({
          company_name: r.company_name,
          job_title: r.job_title,
          company_domain: r.company_domain || undefined,
          contact_name: r.contact_name || undefined,
          contact_email: r.contact_email || undefined,
          contact_title: r.contact_title || undefined,
          source: "apollo_import",
        });
        setProgress({ done: i + 1, total: toImport.length });
      }
      return toImport.length;
    },
    onSuccess: onCreated,
  });

  if (importMutation.isSuccess) {
    return (
      <div className="flex flex-col items-center justify-center py-10 gap-3 text-center">
        <div className="h-12 w-12 rounded-full bg-apple-green/10 flex items-center justify-center">
          <Check className="h-6 w-6 text-apple-green" />
        </div>
        <p className="text-sm font-medium text-apple-ink">Import complete</p>
        <p className="text-xs text-apple-subtext">{importMutation.data} leads added to your pipeline.</p>
      </div>
    );
  }

  if (!rows) {
    return (
      <div className="space-y-4">
        <div
          onDrop={handleDrop}
          onDragOver={(e) => e.preventDefault()}
          onClick={() => fileRef.current?.click()}
          className="border-2 border-dashed border-apple-divider rounded-xl p-10 flex flex-col items-center gap-3 cursor-pointer hover:border-apple-blue hover:bg-apple-blue/5 transition-apple"
        >
          <Upload className="h-8 w-8 text-apple-subtext" />
          <div className="text-center">
            <p className="text-sm font-medium text-apple-ink">Drop your CSV here or click to browse</p>
            <p className="text-xs text-apple-subtext mt-1">Supports Apollo, Hunter, and any CSV with a Company column</p>
          </div>
        </div>
        <input ref={fileRef} type="file" accept=".csv" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) processFile(f); }} />
        {parseError && (
          <div className="flex items-center gap-2 text-xs text-red-500">
            <AlertCircle className="h-3.5 w-3.5 flex-shrink-0" />
            {parseError}
          </div>
        )}
        <div className="text-xs text-apple-subtext space-y-1">
          <p className="font-medium text-apple-ink">Apollo columns used:</p>
          <p>Company · Title · First Name · Last Name · Email · Website</p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-xs text-apple-subtext">
          <FileText className="h-3.5 w-3.5" />
          <span>{fileName}</span>
        </div>
        <button onClick={() => { setRows(null); setFileName(""); }} className="text-xs text-apple-subtext hover:text-apple-ink transition-apple">
          Change file
        </button>
      </div>

      {/* Preview table */}
      <div className="border border-apple-divider rounded-xl overflow-hidden">
        <div className="overflow-x-auto max-h-56">
          <table className="w-full text-xs">
            <thead className="bg-apple-surface sticky top-0">
              <tr>
                {["Company", "Title", "Contact", "Email", "Domain"].map((h) => (
                  <th key={h} className="px-3 py-2 text-left font-medium text-apple-subtext whitespace-nowrap">{h}</th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-apple-divider/40">
              {rows.map((r, i) => (
                <tr key={i} className="hover:bg-apple-bg/50">
                  <td className="px-3 py-2 text-apple-ink max-w-[120px] truncate">{r.company_name}</td>
                  <td className="px-3 py-2 text-apple-subtext max-w-[120px] truncate">{r.contact_title || "—"}</td>
                  <td className="px-3 py-2 text-apple-subtext max-w-[120px] truncate">{r.contact_name || "—"}</td>
                  <td className="px-3 py-2 text-apple-blue max-w-[140px] truncate">{r.contact_email || "—"}</td>
                  <td className="px-3 py-2 text-apple-subtext max-w-[100px] truncate">{r.company_domain || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <p className="text-xs text-apple-subtext">{rows.length} lead{rows.length !== 1 ? "s" : ""} ready to import</p>

      {progress && (
        <div className="space-y-1">
          <div className="h-1.5 bg-apple-surface rounded-full overflow-hidden">
            <div
              className="h-full bg-apple-blue rounded-full transition-all duration-300"
              style={{ width: `${(progress.done / progress.total) * 100}%` }}
            />
          </div>
          <p className="text-xs text-apple-subtext">{progress.done} / {progress.total} created</p>
        </div>
      )}

      <button
        onClick={() => importMutation.mutate(rows)}
        disabled={importMutation.isPending}
        className="w-full py-3 bg-apple-blue text-white text-sm font-medium rounded-apple-input disabled:opacity-50 hover:bg-blue-600 transition-colors min-h-[44px]"
      >
        {importMutation.isPending ? `Importing… (${progress?.done ?? 0}/${rows.length})` : `Import ${rows.length} Lead${rows.length !== 1 ? "s" : ""}`}
      </button>

      {importMutation.isError && (
        <p className="text-xs text-red-500">{(importMutation.error as Error)?.message ?? "Import failed."}</p>
      )}
    </div>
  );
}

// ── Modal shell ───────────────────────────────────────────────────────────────

export function AddLeadModal({ onClose, onCreated }: Props) {
  const [tab, setTab] = useState<Tab>("manual");

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/40 backdrop-blur-sm">
      <div className="bg-white rounded-t-2xl sm:rounded-2xl shadow-2xl w-full sm:max-w-lg p-6 space-y-4 max-h-[90dvh] overflow-y-auto">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-apple-ink">Add Lead</h2>
          <button onClick={onClose} className="text-apple-subtext hover:text-apple-ink text-xl leading-none">×</button>
        </div>

        {/* Tab switcher */}
        <div className="flex items-center gap-1 p-1 bg-apple-surface rounded-apple-input w-fit">
          {(["manual", "csv"] as Tab[]).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={cn(
                "px-4 py-1.5 rounded-[10px] text-sm font-medium transition-all duration-150",
                tab === t ? "bg-apple-blue text-white shadow-apple-button" : "text-apple-subtext hover:text-apple-ink"
              )}
            >
              {t === "manual" ? "Manual" : "Import CSV"}
            </button>
          ))}
        </div>

        {tab === "manual" ? <ManualForm onCreated={onCreated} /> : <CsvImport onCreated={onCreated} />}
      </div>
    </div>
  );
}
