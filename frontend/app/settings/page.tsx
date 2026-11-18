"use client";

import { useState } from "react";
import { Eye, EyeOff, Check, Zap, Mail, Globe, Bot, Search, Plus, X } from "lucide-react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AppleButton } from "@/components/ui/apple-button";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";

function MaskedInput({
  label, value, placeholder, onChange, hint,
}: {
  label: string; value: string; placeholder: string;
  onChange: (v: string) => void; hint?: string;
}) {
  const [show, setShow] = useState(false);
  return (
    <div>
      <label className="text-xs font-medium text-apple-subtext mb-1 block">{label}</label>
      <div className="relative">
        <input
          type={show ? "text" : "password"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="w-full pr-10 pl-3 py-2 rounded-apple-input bg-apple-bg border border-apple-divider text-sm text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue transition-apple font-mono"
        />
        <button
          type="button"
          onClick={() => setShow((v) => !v)}
          className="absolute right-3 top-1/2 -translate-y-1/2 text-apple-subtext hover:text-apple-ink transition-apple"
        >
          {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
        </button>
      </div>
      {hint && <p className="text-[11px] text-apple-subtext mt-1">{hint}</p>}
    </div>
  );
}

function SettingsSection({ icon: Icon, title, color, children }: {
  icon: typeof Zap; title: string; color: string; children: React.ReactNode;
}) {
  return (
    <div className="apple-card overflow-hidden">
      <div className={`px-6 py-4 border-b border-apple-divider/60 flex items-center gap-2`}>
        <Icon className={`h-4 w-4 ${color}`} />
        <h3 className="text-sm font-semibold text-apple-ink">{title}</h3>
      </div>
      <div className="px-6 py-5 space-y-4">{children}</div>
    </div>
  );
}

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
        Queries run across all active sources (Adzuna, SerpApi, Indeed, Careerjet) on every automated cycle. Changes take effect on the next run.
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
          placeholder="e.g. Power Platform developer"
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
  const [keys, setKeys] = useState({
    anthropic: "",
    sendgrid: "",
    instantly: "",
    apollo: "",
  });
  const [sources, setSources] = useState({
    linkedin: true,
    indeed: true,
    hackernews: true,
  });
  const [ctaType, setCtaType] = useState<"demo" | "sync">("demo");
  const [notifySlack, setNotifySlack] = useState(false);
  const [slackWebhook, setSlackWebhook] = useState("");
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
          <p className="mt-1 text-sm text-apple-subtext">Configure API keys, scraper sources, and outreach preferences.</p>
        </div>
        <AppleButton variant="primary" onClick={handleSave}>
          {saved ? <><Check className="h-4 w-4" /> Saved!</> : "Save Settings"}
        </AppleButton>
      </div>

      <div className="space-y-5">
        {/* API Keys */}
        <SettingsSection icon={Zap} title="API Keys" color="text-apple-blue">
          <MaskedInput
            label="Anthropic API Key"
            value={keys.anthropic}
            placeholder="sk-ant-api03-..."
            onChange={(v) => setKeys((k) => ({ ...k, anthropic: v }))}
            hint="Used for Noise Gate LLM classifier and Pitch Generator (Phase 3)."
          />
          <MaskedInput
            label="SendGrid API Key"
            value={keys.sendgrid}
            placeholder="SG.xxxxxxxx..."
            onChange={(v) => setKeys((k) => ({ ...k, sendgrid: v }))}
            hint="Used to send approved pitches via email (Phase 4)."
          />
          <MaskedInput
            label="Instantly.ai API Key"
            value={keys.instantly}
            placeholder="inst_..."
            onChange={(v) => setKeys((k) => ({ ...k, instantly: v }))}
            hint="Alternative outreach provider. Leave blank to use SendGrid."
          />
          <MaskedInput
            label="Apollo.io / Hunter API Key"
            value={keys.apollo}
            placeholder="apollo_..."
            onChange={(v) => setKeys((k) => ({ ...k, apollo: v }))}
            hint="Used to identify hiring manager contact details."
          />
        </SettingsSection>

        {/* Scraper Sources */}
        <SettingsSection icon={Globe} title="Scraper Sources" color="text-apple-orange">
          <p className="text-xs text-apple-subtext -mt-1">Active in Phase 2. Toggle which job boards to poll.</p>
          <Toggle
            label="LinkedIn Jobs"
            description="Search for Microsoft Data roles on LinkedIn. Requires auth cookies."
            value={sources.linkedin}
            onChange={(v) => setSources((s) => ({ ...s, linkedin: v }))}
          />
          <Toggle
            label="Indeed"
            description="Scrape Indeed job listings via Crawl4AI/Playwright."
            value={sources.indeed}
            onChange={(v) => setSources((s) => ({ ...s, indeed: v }))}
          />
          <Toggle
            label="Hacker News (Who's Hiring)"
            description="Parse monthly HN 'Who is Hiring' threads for Microsoft stack roles."
            value={sources.hackernews}
            onChange={(v) => setSources((s) => ({ ...s, hackernews: v }))}
          />
          <Toggle
            label="Auto-run Noise Gate"
            description="Automatically apply recruiter filter to all new leads."
            value={autoFilter}
            onChange={setAutoFilter}
          />
        </SettingsSection>

        {/* Pitch Engine */}
        <SettingsSection icon={Bot} title="Pitch Engine" color="text-violet-500">
          <p className="text-xs text-apple-subtext -mt-1">Outreach email generation settings (active in Phase 3).</p>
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
          <div>
            <label className="text-xs font-medium text-apple-subtext mb-1 block">Model</label>
            <select className="w-full rounded-apple-input bg-apple-bg border border-apple-divider px-3 py-2 text-sm text-apple-ink focus:outline-none focus:ring-2 focus:ring-apple-blue">
              <option value="claude-sonnet-4-6">Sonnet (Recommended)</option>
              <option value="claude-opus-4-7">Opus (Higher quality)</option>
              <option value="claude-haiku-4-5">Haiku (Faster)</option>
            </select>
          </div>
        </SettingsSection>

        {/* Search Queries */}
        <SearchQueriesSection />

        {/* Notifications */}
        <SettingsSection icon={Mail} title="Notifications" color="text-apple-green">
          <Toggle
            label="Slack Notifications"
            description="Push new approved leads to Slack as per the 'Fabric Strike' scenario."
            value={notifySlack}
            onChange={setNotifySlack}
          />
          {notifySlack && (
            <div>
              <label className="text-xs font-medium text-apple-subtext mb-1 block">Slack Webhook URL</label>
              <input
                value={slackWebhook}
                onChange={(e) => setSlackWebhook(e.target.value)}
                placeholder="https://hooks.slack.com/services/..."
                className="w-full px-3 py-2 rounded-apple-input bg-apple-bg border border-apple-divider text-sm text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue transition-apple"
              />
            </div>
          )}
        </SettingsSection>
      </div>
    </div>
  );
}
