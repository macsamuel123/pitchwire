"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, FileText, ListX, Plus, ShieldAlert, Sparkles, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn, formatDate } from "@/lib/utils";

const REASON_LABELS: Record<string, string> = {
  blacklist: "Blacklist",
  staffing_agency: "Staffing agency",
  recruiter_term: "Recruiter wording",
  domain_pattern: "Domain pattern",
  competitor: "Competitor",
  excluded_company: "Excluded",
  llm_low_confidence: "AI check",
};

/** The noise gate (M30): live blacklist, the config's rules (read-only) and what was filtered. */
export default function NoiseGatePage() {
  const qc = useQueryClient();
  const blacklist = useQuery({ queryKey: queryKeys.blacklist, queryFn: api.blacklist.list });
  const rules = useQuery({ queryKey: queryKeys.noiseGateRules, queryFn: api.noiseGate.rules });
  const log = useQuery({ queryKey: ["noise-gate", "log"], queryFn: api.noiseGate.log });
  const [reason, filter] = useState("");
  const [newEntry, setNewEntry] = useState("");
  const [newEntryType, setNewEntryType] = useState<"company" | "keyword" | "domain">("company");

  const refresh = () => qc.invalidateQueries({ queryKey: queryKeys.blacklist });
  const add = useMutation({
    mutationFn: () => api.blacklist.add(newEntry.trim(), newEntryType),
    onSuccess: () => {
      setNewEntry("");
      refresh();
    },
  });
  const remove = useMutation({ mutationFn: (id: number) => api.blacklist.remove(id), onSuccess: refresh });

  const r = rules.data;
  const configRules = r
    ? [
        ...r.staffing_agencies.map((v) => ({ kind: "Staffing agency", value: v })),
        ...r.recruiter_terms.map((v) => ({ kind: "Recruiter wording", value: v })),
        ...r.domain_patterns.map((v) => ({ kind: "Domain pattern", value: v })),
        ...r.competitors.map((v) => ({ kind: "Competitor", value: v })),
        ...r.excluded_companies.map((v) => ({ kind: "Excluded", value: v })),
      ]
    : [];
  const entries = blacklist.data ?? [];
  const filtered = log.data ?? [];

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">Library</p>
        <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">Noise Gate</h1>
        <p className="mt-1 text-sm text-apple-subtext">
          Keeps recruiters, agencies and competitors out before anything is scored or written.
        </p>
      </div>

      <div className="grid grid-cols-3 gap-3" data-testid="noise-stats">
        {[
          { label: "Blacklisted", value: entries.length, color: "text-apple-red" },
          { label: "Config rules", value: configRules.length, color: "text-apple-orange" },
          { label: "Postings filtered", value: filtered.length, color: "text-apple-ink" },
        ].map(({ label, value, color }) => (
          <div key={label} className="apple-card px-5 py-4">
            <p className={`text-2xl font-semibold tabular-nums ${color}`}>{value}</p>
            <p className="text-xs text-apple-subtext font-medium uppercase tracking-wider mt-0.5">{label}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="apple-card overflow-hidden" data-testid="blacklist">
          <div className="px-5 py-4 border-b border-apple-divider/60 flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-apple-red" />
            <h3 className="text-sm font-semibold text-apple-ink">Blacklist</h3>
            <span className="ml-auto text-xs text-apple-subtext">Your list, checked first</span>
          </div>
          <div className="px-5 py-3 border-b border-apple-divider/40 flex items-center gap-2">
            <select
              value={newEntryType}
              onChange={(e) => setNewEntryType(e.target.value as "company" | "keyword" | "domain")}
              className="text-xs border border-apple-divider rounded-lg px-2 py-1.5 bg-apple-bg text-apple-ink"
            >
              <option value="company">Company</option>
              <option value="keyword">Keyword</option>
              <option value="domain">Domain</option>
            </select>
            <input
              value={newEntry}
              onChange={(e) => setNewEntry(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && newEntry.trim() && add.mutate()}
              placeholder="Add a company, keyword or domain…"
              className="min-w-0 flex-1 text-xs border border-apple-divider rounded-lg px-3 py-1.5 bg-apple-bg text-apple-ink placeholder:text-apple-subtext/50"
              data-testid="blacklist-input"
            />
            <button
              onClick={() => newEntry.trim() && add.mutate()}
              disabled={add.isPending}
              aria-label="Add to blacklist"
              className="p-1.5 rounded-lg bg-apple-red/10 text-apple-red hover:bg-apple-red/20 transition-apple"
              data-testid="blacklist-add"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>
          {(add.error || remove.error) && (
            <p className="px-5 pt-2 text-xs text-apple-red">{((add.error ?? remove.error) as Error).message}</p>
          )}
          <div className="divide-y divide-apple-divider/40 max-h-80 overflow-y-auto">
            {entries.length === 0 && <p className="px-5 py-4 text-sm text-apple-subtext">Nothing blacklisted yet.</p>}
            {entries.map((entry) => (
              <div key={entry.id} className="flex items-center gap-3 px-5 py-2.5 hover:bg-apple-bg/50 transition-apple group" data-testid="blacklist-row">
                <span
                  className={cn(
                    "text-[10px] font-semibold px-1.5 py-0.5 rounded capitalize",
                    entry.type === "company" ? "bg-red-50 text-red-600" : entry.type === "domain" ? "bg-orange-50 text-orange-600" : "bg-amber-50 text-amber-600"
                  )}
                >
                  {entry.type}
                </span>
                <span className="flex-1 text-sm text-apple-ink">{entry.name}</span>
                <button
                  onClick={() => remove.mutate(entry.id)}
                  aria-label={`Remove ${entry.name}`}
                  className="sm:opacity-0 sm:group-hover:opacity-100 p-1 rounded-lg hover:bg-apple-red/10 text-apple-subtext hover:text-apple-red transition-apple"
                  data-testid="blacklist-remove"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-4">
          <div className="apple-card overflow-hidden" data-testid="config-rules">
            <div className="px-5 py-4 border-b border-apple-divider/60 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-apple-orange" />
              <h3 className="text-sm font-semibold text-apple-ink">Rules from your config</h3>
              <span className="ml-auto text-xs text-apple-subtext flex items-center gap-1">
                <FileText className="h-3 w-3" /> signals.yaml
              </span>
            </div>
            <div className="divide-y divide-apple-divider/40 max-h-64 overflow-y-auto">
              {configRules.map(({ kind, value }) => (
                <div key={`${kind}-${value}`} className="flex items-center gap-3 px-5 py-2.5">
                  <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-apple-bg text-apple-subtext">{kind}</span>
                  <code className="text-xs font-mono text-apple-ink">{value}</code>
                </div>
              ))}
            </div>
          </div>
          {r && (
            <div className="apple-card p-4 border-l-4 border-apple-blue bg-apple-blue/5 flex gap-3">
              <Sparkles className="h-4 w-4 text-apple-blue flex-shrink-0 mt-0.5" />
              <p className="text-xs text-apple-subtext leading-relaxed">
                <span className="font-semibold text-apple-ink">AI check {r.llm_layer.enabled ? "on" : "off"}.</span>{" "}
                {r.llm_layer.enabled
                  ? `Postings that pass the rules are read by the model. Unless it's at least ${Math.round(r.llm_layer.min_confidence * 100)}% sure the employer is hiring directly, the posting is kept out.`
                  : "Turn it on in signals.yaml to catch recruiter posts the rules miss."}
              </p>
            </div>
          )}
        </div>
      </div>

      <div className="apple-card overflow-hidden" data-testid="noise-log">
        <div className="px-5 py-4 border-b border-apple-divider/60 flex items-center gap-2">
          <ListX className="h-4 w-4 text-apple-subtext" />
          <h3 className="text-sm font-semibold text-apple-ink">Recently filtered</h3>
          <select aria-label="Filter by reason" className="ml-auto max-w-[45%] rounded-lg bg-apple-bg p-2 text-xs" value={reason} onChange={e => filter(e.target.value)}>
            <option value="">All reasons</option>
            {Array.from(new Set(filtered.map(row => row.reason_code))).map(code =>
              <option key={code} value={code}>{REASON_LABELS[code] ?? code}</option>)}
          </select>
        </div>
        {filtered.length === 0 ? (
          <p className="px-5 py-4 text-sm text-apple-subtext">Nothing filtered yet. Postings show here after a search.</p>
        ) : (
          <div className="divide-y divide-apple-divider/40">
            {filtered.filter(row => !reason || row.reason_code === reason).slice(0, 20).map((row) => (
              <div key={row.id} className="px-5 py-3 flex flex-wrap items-center gap-x-3 gap-y-1" data-testid="noise-log-row">
                <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-apple-red/10 text-apple-red">
                  {REASON_LABELS[row.reason_code] ?? row.reason_code}
                </span>
                <span className="text-sm font-medium text-apple-ink">{row.company_name}</span>
                <span className="text-xs text-apple-subtext">{row.job_title}</span>
                <span className="text-xs text-apple-subtext sm:ml-auto">{row.reason} · {formatDate(row.created_at)}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
