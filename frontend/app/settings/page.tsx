"use client";

import { useEffect, useState } from "react";
import { Sandbox } from "../studio";
import Link from "next/link";
import { Check, Zap, Search, Plus, X, Palette, Building2, Target, Gauge, ShieldCheck, Settings2, Wand2, BookOpen, Mail, Users, Plug } from "lucide-react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { cn } from "@/lib/utils";
import { api } from "@/lib/api";
import {
  LastRunSection,
  SettingsSection,
  SourcesSection,
  WebLanesSection,
} from "@/components/settings/sections";
import { SaveBar } from "@/components/settings/fields";
import { TeamSection } from "@/components/settings/team-section";
import { ConnectionsSection } from "@/components/settings/connections";
import {
  BrandForm,
  CompanyForm,
  ComplianceSummary,
  ScoringForm,
  SenderForm,
  TargetingForm,
} from "@/components/settings/forms";
import { useSectionDraft, useSettings } from "@/lib/use-settings";
import {
  validateBrand,
  validateCompany,
  validateScoring,
  validateTargeting,
} from "@/lib/settings-validation";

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

const TABS = [
  { key: "general", label: "General", icon: Settings2 },
  { key: "brand", label: "Brand", icon: Palette },
  { key: "company", label: "Company", icon: Building2 },
  { key: "targeting", label: "Targeting", icon: Target },
  { key: "scoring", label: "Scoring", icon: Gauge },
  { key: "connections", label: "Connections", icon: Plug },
  { key: "compliance", label: "Compliance", icon: ShieldCheck },
  { key: "team", label: "Team", icon: Users },
] as const;

type TabKey = (typeof TABS)[number]["key"];

function BrandTab() {
  const s = useSectionDraft("brand", validateBrand);
  const { data } = useSettings();
  if (!s.draft) return null;
  return (
    <SettingsSection icon={Palette} title="Brand" color="text-apple-blue">
      <BrandForm value={s.draft} onChange={s.setDraft} companyName={data?.company.name ?? ""} />
      <SaveBar dirty={s.dirty} saving={s.saving} saved={s.saved} error={s.error} onSave={s.save} onDiscard={s.discard} />
    </SettingsSection>
  );
}

function CompanyTab() {
  const s = useSectionDraft("company", validateCompany);
  if (!s.draft) return null;
  return (
    <div className="space-y-5">
      <SettingsSection icon={Building2} title="Company profile" color="text-apple-blue">
        <CompanyForm value={s.draft} onChange={s.setDraft} />
      </SettingsSection>
      <SettingsSection icon={Mail} title="Sender" color="text-apple-green">
        <SenderForm value={s.draft} onChange={s.setDraft} />
        <SaveBar dirty={s.dirty} saving={s.saving} saved={s.saved} error={s.error} onSave={s.save} onDiscard={s.discard} />
      </SettingsSection>
      <SettingsSection icon={BookOpen} title="Case studies" color="text-violet-500">
        <div className="flex items-center justify-between gap-4">
          <p className="text-xs text-apple-subtext">
            Pitches cite the case study closest to each lead. Add, edit and remove them on the Capabilities page.
          </p>
          <Link href="/capabilities" className="shrink-0 text-sm font-medium text-apple-blue" data-testid="manage-case-studies">
            Manage →
          </Link>
        </div>
      </SettingsSection>
    </div>
  );
}

function TargetingTab() {
  const s = useSectionDraft("targeting", validateTargeting);
  if (!s.draft) return null;
  return (
    <SettingsSection icon={Target} title="Targeting" color="text-apple-orange">
      <TargetingForm value={s.draft} onChange={s.setDraft} />
      <SaveBar dirty={s.dirty} saving={s.saving} saved={s.saved} error={s.error} onSave={s.save} onDiscard={s.discard} />
    </SettingsSection>
  );
}

function ScoringTab() {
  const s = useSectionDraft("scoring", validateScoring);
  if (!s.draft) return null;
  return (
    <SettingsSection icon={Gauge} title="Scoring" color="text-violet-500">
      <ScoringForm value={s.draft} onChange={s.setDraft} />
      <SaveBar dirty={s.dirty} saving={s.saving} saved={s.saved} error={s.error} onSave={s.save} onDiscard={s.discard} />
    </SettingsSection>
  );
}

function ComplianceTab() {
  const { data } = useSettings();
  if (!data) return null;
  return (
    <SettingsSection icon={ShieldCheck} title="Compliance (view only)" color="text-apple-green">
      <ComplianceSummary value={data.compliance} />
    </SettingsSection>
  );
}

function GeneralTab() {
  return (
    <div className="space-y-5">
      <SettingsSection icon={Zap} title="API Keys" color="text-apple-blue">
        <p className="text-xs text-apple-subtext -mt-1">
          Add and test your keys in{" "}
          <Link href="#connections" className="text-apple-blue font-medium">
            Connections
          </Link>
          . They&apos;re stored encrypted, take effect straight away, and are never shown again after saving.
        </p>
      </SettingsSection>
      <SourcesSection />
      <WebLanesSection />
      <LastRunSection />
      <SearchQueriesSection />
    </div>
  );
}

export default function SettingsPage() {
  const [tab, setTab] = useState<TabKey>("general");
  const { isError } = useSettings();

  useEffect(() => {
    const open = () => {
      const fromHash = window.location.hash.slice(1);
      if (TABS.some((t) => t.key === fromHash)) setTab(fromHash as TabKey);
    };
    open();
    // A link to another tab (like "Settings → Connections") changes only the hash (M57).
    window.addEventListener("hashchange", open);
    return () => window.removeEventListener("hashchange", open);
  }, []);

  function choose(key: TabKey) {
    setTab(key);
    window.history.replaceState(null, "", `#${key}`);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">System</p>
          <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">Settings</h1>
          <p className="mt-1 text-sm text-apple-subtext">Your brand, company, targeting and scoring, and the job sources.</p>
        </div>
        <Link
          href="/setup"
          className="inline-flex items-center gap-1.5 rounded-apple-pill border border-apple-divider bg-white px-4 py-1.5 text-sm text-apple-ink hover:bg-apple-bg"
          data-testid="run-setup"
        >
          <Wand2 className="h-4 w-4" /> Run setup again
        </Link>
      </div>

      <div className="-mx-4 overflow-x-auto px-4 md:mx-0 md:px-0">
        <div className="flex gap-1 border-b border-apple-divider" role="tablist" aria-label="Settings" onKeyDown={e => {
          if (!["ArrowLeft","ArrowRight","Home","End"].includes(e.key)) return;
          e.preventDefault();
          const i = TABS.findIndex(t => t.key === tab);
          const next = e.key === "Home" ? 0 : e.key === "End" ? TABS.length - 1 :
            (i + (e.key === "ArrowRight" ? 1 : -1) + TABS.length) % TABS.length;
          choose(TABS[next].key);
          e.currentTarget.querySelectorAll("button")[next]?.focus();
        }}>
          {TABS.map(({ key, label, icon: Icon }) => (
            <button
              key={key}
              role="tab" tabIndex={tab === key ? 0 : -1}
              aria-selected={tab === key}
              onClick={() => choose(key)}
              data-testid={`tab-${key}`}
              className={cn(
                "inline-flex shrink-0 items-center gap-1.5 border-b-2 px-3 py-2 text-sm transition-apple",
                tab === key ? "border-apple-blue text-apple-ink font-medium" : "border-transparent text-apple-subtext hover:text-apple-ink",
              )}
            >
              <Icon className="h-4 w-4" />
              {label}
            </button>
          ))}
        </div>
      </div>

      {isError && tab !== "general" && tab !== "team" && tab !== "connections" && (
        <p className="text-sm text-apple-red">Couldn&apos;t load settings. Is the backend running?</p>
      )}
      {tab === "general" && <GeneralTab />}
      {tab === "brand" && <BrandTab />}
      {tab === "company" && <CompanyTab />}
      {tab === "targeting" && <TargetingTab />}
      {tab === "scoring" && <ScoringTab />}
      {tab === "connections" && (
        <SettingsSection icon={Plug} title="Connections" color="text-apple-blue">
          <Sandbox />
          <ConnectionsSection />
        </SettingsSection>
      )}
      {tab === "compliance" && <ComplianceTab />}
      {tab === "team" && <TeamSection />}
    </div>
  );
}
