"use client";

import { useState } from "react";
import { ShieldAlert, Plus, Trash2, ToggleLeft, ToggleRight, AlertTriangle } from "lucide-react";
import { MOCK_BLACKLIST, MOCK_RED_FLAG_RULES } from "@/lib/mocks/data";
import { AppleButton } from "@/components/ui/apple-button";
import { cn } from "@/lib/utils";
import type { BlacklistEntry, RedFlagRule } from "@/lib/types";

const CATEGORY_LABELS: Record<RedFlagRule["category"], string> = {
  agency_proxy:   "Agency Proxy",
  staffing_model: "Staffing Model",
  vague_identity: "Vague Identity",
  compensation:   "Compensation",
};

const CATEGORY_COLORS: Record<RedFlagRule["category"], string> = {
  agency_proxy:   "bg-red-50 text-red-700",
  staffing_model: "bg-orange-50 text-orange-700",
  vague_identity: "bg-amber-50 text-amber-700",
  compensation:   "bg-yellow-50 text-yellow-700",
};

export default function NoiseGatePage() {
  const [blacklist, setBlacklist] = useState<BlacklistEntry[]>(MOCK_BLACKLIST);
  const [rules, setRules] = useState<RedFlagRule[]>(MOCK_RED_FLAG_RULES);
  const [newEntry, setNewEntry] = useState("");
  const [newEntryType, setNewEntryType] = useState<"company" | "keyword" | "domain">("company");

  const addToBlacklist = () => {
    if (!newEntry.trim()) return;
    const entry: BlacklistEntry = {
      id: Math.max(0, ...blacklist.map((b) => b.id)) + 1,
      name: newEntry.trim(),
      type: newEntryType,
      added_at: new Date().toISOString(),
    };
    setBlacklist((prev) => [entry, ...prev]);
    setNewEntry("");
  };

  const removeFromBlacklist = (id: number) => {
    setBlacklist((prev) => prev.filter((b) => b.id !== id));
  };

  const toggleRule = (id: number) => {
    setRules((prev) => prev.map((r) => r.id === id ? { ...r, enabled: !r.enabled } : r));
  };

  const activeRules = rules.filter((r) => r.enabled).length;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div>
        <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">Library</p>
        <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">Noise Gate</h1>
        <p className="mt-1 text-sm text-apple-subtext">
          Dual-layer recruiter filter — deterministic blacklist + AI intent analysis.
        </p>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-3 gap-3">
        {[
          { label: "Blacklisted",     value: blacklist.length,      color: "text-apple-red"    },
          { label: "Active Rules",    value: activeRules,           color: "text-apple-orange" },
          { label: "Leads Filtered",  value: 2,                     color: "text-apple-ink"    },
        ].map(({ label, value, color }) => (
          <div key={label} className="apple-card px-5 py-4">
            <p className={`text-2xl font-semibold tabular-nums ${color}`}>{value}</p>
            <p className="text-xs text-apple-subtext font-medium uppercase tracking-wider mt-0.5">{label}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-5">
        {/* Blacklist */}
        <div className="space-y-4">
          <div className="apple-card overflow-hidden">
            <div className="px-5 py-4 border-b border-apple-divider/60 flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-apple-red" />
              <h3 className="text-sm font-semibold text-apple-ink">Recruiter Blacklist</h3>
              <span className="ml-auto text-xs text-apple-subtext">Layer 1 — deterministic</span>
            </div>

            {/* Add new */}
            <div className="px-5 py-3 border-b border-apple-divider/40 flex items-center gap-2">
              <select
                value={newEntryType}
                onChange={(e) => setNewEntryType(e.target.value as "company" | "keyword" | "domain")}
                className="text-xs border border-apple-divider rounded-lg px-2 py-1.5 bg-apple-bg text-apple-ink focus:outline-none focus:ring-2 focus:ring-apple-blue"
              >
                <option value="company">Company</option>
                <option value="keyword">Keyword</option>
                <option value="domain">Domain</option>
              </select>
              <input
                value={newEntry}
                onChange={(e) => setNewEntry(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && addToBlacklist()}
                placeholder="Add company, keyword, or domain…"
                className="flex-1 text-xs border border-apple-divider rounded-lg px-3 py-1.5 bg-apple-bg text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue"
              />
              <button
                onClick={addToBlacklist}
                className="p-1.5 rounded-lg bg-apple-red/10 text-apple-red hover:bg-apple-red/20 transition-apple"
              >
                <Plus className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="divide-y divide-apple-divider/40 max-h-80 overflow-y-auto">
              {blacklist.map((entry) => (
                <div key={entry.id} className="flex items-center gap-3 px-5 py-2.5 hover:bg-apple-bg/50 transition-apple group">
                  <span className={cn(
                    "text-[10px] font-semibold px-1.5 py-0.5 rounded capitalize",
                    entry.type === "company" ? "bg-red-50 text-red-600" :
                    entry.type === "domain"  ? "bg-orange-50 text-orange-600" :
                    "bg-amber-50 text-amber-600"
                  )}>
                    {entry.type}
                  </span>
                  <span className="flex-1 text-sm text-apple-ink">{entry.name}</span>
                  <button
                    onClick={() => removeFromBlacklist(entry.id)}
                    className="opacity-0 group-hover:opacity-100 p-1 rounded-lg hover:bg-apple-red/10 text-apple-subtext hover:text-apple-red transition-apple"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Red flag rules */}
        <div className="space-y-4">
          <div className="apple-card overflow-hidden">
            <div className="px-5 py-4 border-b border-apple-divider/60 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 text-apple-orange" />
              <h3 className="text-sm font-semibold text-apple-ink">Red Flag Rules</h3>
              <span className="ml-auto text-xs text-apple-subtext">Layer 2 — AI intent</span>
            </div>

            <div className="divide-y divide-apple-divider/40">
              {rules.map((rule) => (
                <div key={rule.id} className={cn(
                  "flex items-start gap-3 px-5 py-3.5 transition-apple",
                  !rule.enabled && "opacity-50"
                )}>
                  <button
                    onClick={() => toggleRule(rule.id)}
                    className="mt-0.5 flex-shrink-0"
                    title={rule.enabled ? "Disable rule" : "Enable rule"}
                  >
                    {rule.enabled ? (
                      <ToggleRight className="h-5 w-5 text-apple-blue" />
                    ) : (
                      <ToggleLeft className="h-5 w-5 text-apple-subtext/50" />
                    )}
                  </button>
                  <div className="flex-1">
                    <div className="flex items-center gap-2 mb-0.5">
                      <code className="text-xs font-mono text-apple-ink bg-apple-bg px-1.5 py-0.5 rounded">
                        {rule.pattern}
                      </code>
                      <span className={`text-[10px] font-semibold px-1.5 py-0.5 rounded capitalize ${CATEGORY_COLORS[rule.category]}`}>
                        {CATEGORY_LABELS[rule.category]}
                      </span>
                    </div>
                    <p className="text-xs text-apple-subtext">{rule.description}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* AI Layer info */}
          <div className="apple-card p-4 border-l-4 border-apple-orange bg-apple-orange/5">
            <p className="text-xs font-semibold text-apple-ink mb-1">Layer 2: AI Intent Analysis</p>
            <p className="text-xs text-apple-subtext leading-relaxed">
              In Phase 3, these rules feed an AI prompt that performs deep intent analysis — catching sophisticated agency posts that evade regex filters.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
