"use client";

import { useState } from "react";
import { Check, Zap, Mail, Bot, Search, Plus, X } from "lucide-react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AppleButton } from "@/components/ui/apple-button";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";
import { LastRunSection, SettingsSection, SourcesSection } from "@/components/settings/sections";

function Toggle({ label, description, value, onChange }: {
  label: string; description: string; value: boolean; onChange: (v: boolean) => void;
}) {
  return (
    <div className="flex items-start justify-between gap-4">
      <div>
        <p className="text-sm font-medium text-apple-ink">{label}</p>
        <p className="text-xs text-apple-subtext mt-0.5">{description}</p>
      </div>
      <button
        onClick={() => onChange(!value)}
        className={cn(
          "relative inline-flex h-6 w-11 flex-shrink-0 rounded-full border-2 border-transparent transition-colors duration-200 ease-apple focus:outline-none",
          value ? "bg-apple-blue" : "bg-apple-divider"
        )}
      >
        <span className={cn(
          "pointer-events-none inline-block h-5 w-5 rounded-full bg-white shadow-sm transform transition-transform duration-200 ease-apple",
          value ? "translate-x-5" : "translate-x-0"
        )} />
      </button>
    </div>
  );
}

function SearchQueriesSection() {
  const qc = useQueryClient();
  const [newQuery, setNewQuery] = useState("");
  const [savedFlash, setSavedFlash] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ["scraper", "queries"],
    queryFn: api.scraper.getQueries,
  });

  const queries: string[] = data?.queries ?? [];

  const saveMutation = useMutation({
    mutationFn: (updated: string[]) => api.scraper.setQueries(updated),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["scraper", "queries"] });
      setSavedFlash(true);
      setTimeout(() => setSavedFlash(false), 2000);
    },
  });

  function removeQuery(index: number) {
    const updated = queries.filter((_, i) => i !== index);
    saveMutation.mutate(updated);
  }

  function addQuery() {
    const trimmed = newQuery.trim();
    if (!trimmed || queries.includes(trimmed)) return;
    saveMutation.mutate([...queries, trimmed]);
    setNewQuery("");
  }

  return (
    <SettingsSection icon={Search} title="Job Search Queries" color="text-apple-blue">
      <p className="text-xs text-apple-subtext -mt-1">
        Queries run across every configured job source on each automated cycle. Changes take effect on the next run.
      </p>

      {isLoading ? (
        <p className="text-xs text-apple-subtext">Loading queries…</p>
      ) : (
        <div className="space-y-2">
          {queries.map((q, i) => (
            <div
              key={i}
              className="flex items-center justify-between gap-2 px-3 py-2 rounded-apple-input bg-apple-bg border border-apple-divider"
            >
              <span className="text-sm text-apple-ink flex-1 min-w-0 truncate">{q}</span>
              <button
                onClick={() => removeQuery(i)}
                disabled={saveMutation.isPending || queries.length <= 1}
                className="flex-shrink-0 text-apple-subtext hover:text-apple-red transition-apple disabled:opacity-30"
                title="Remove query"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="flex gap-2 pt-1">
        <input
          value={newQuery}
          onChange={(e) => setNewQuery(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && addQuery()}
          placeholder="e.g. supply chain analyst"
          className="flex-1 px-3 py-2 rounded-apple-input bg-apple-bg border border-apple-divider text-sm text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue transition-apple"
        />
        <button
          onClick={addQuery}
          disabled={!newQuery.trim() || saveMutation.isPending}
          className="flex items-center gap-1.5 px-4 py-2 bg-apple-blue text-white text-sm font-medium rounded-apple-input shadow-apple-button hover:bg-blue-600 transition-colors disabled:opacity-50"
        >
          <Plus className="h-3.5 w-3.5" />
          Add
        </button>
      </div>

      {savedFlash && (
        <p className="text-xs text-apple-green flex items-center gap-1">
          <Check className="h-3 w-3" /> Saved
        </p>
      )}
      {saveMutation.isError && (
        <p className="text-xs text-apple-red">Failed to save — is the backend running?</p>
      )}
    </SettingsSection>
  );
}

export default function SettingsPage() {
  const [saved, setSaved] = useState(false);
  const [ctaType, setCtaType] = useState<"demo" | "sync">("demo");
  const [autoFilter, setAutoFilter] = useState(true);

  const handleSave = () => {
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-end justify-between">
        <div>
          <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">System</p>
          <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">Settings</h1>
          <p className="mt-1 text-sm text-apple-subtext">Job sources, search queries and pitch preferences.</p>
        </div>
        <AppleButton variant="primary" onClick={handleSave}>
          {saved ? <><Check className="h-4 w-4" /> Saved!</> : "Save Settings"}
        </AppleButton>
      </div>

      <div className="space-y-5">
        {/* API keys live on the server only */}
        <SettingsSection icon={Zap} title="API Keys" color="text-apple-blue">
          <p className="text-xs text-apple-subtext -mt-1">
            API keys are set as environment variables on the backend (see <code>.env.example</code>) and are never
            sent to the browser. Restart the backend after changing them.
          </p>
        </SettingsSection>

        {/* Job sources (from config and the server's keys) */}
        <SourcesSection />
        <LastRunSection />

        {/* Noise gate */}
        <SettingsSection icon={Mail} title="Noise Gate" color="text-apple-red">
          <Toggle
            label="Auto-run Noise Gate"
            description="Automatically apply the recruiter and agency filter to all new leads."
            value={autoFilter}
            onChange={setAutoFilter}
          />
        </SettingsSection>

        {/* Pitch Engine */}
        <SettingsSection icon={Bot} title="Pitch Engine" color="text-violet-500">
          <div>
            <label className="text-xs font-medium text-apple-subtext mb-2 block">Default CTA Type</label>
            <div className="flex gap-2">
              {[
                { value: "demo", label: "Dashboard Demo", desc: "Offer a live demo of a relevant dashboard" },
                { value: "sync", label: "15-min Strategy Sync", desc: "Offer a short strategy call" },
              ].map(({ value, label, desc }) => (
                <button
                  key={value}
                  onClick={() => setCtaType(value as "demo" | "sync")}
                  className={cn(
                    "flex-1 p-3 rounded-xl border text-left transition-apple",
                    ctaType === value
                      ? "border-apple-blue bg-apple-blue/5 ring-1 ring-apple-blue"
                      : "border-apple-divider bg-apple-bg hover:border-apple-subtext/30"
                  )}
                >
                  <p className="text-sm font-medium text-apple-ink">{label}</p>
                  <p className="text-xs text-apple-subtext mt-0.5">{desc}</p>
                </button>
              ))}
            </div>
          </div>
        </SettingsSection>

        {/* Search Queries */}
        <SearchQueriesSection />
      </div>
    </div>
  );
}
