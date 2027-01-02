"use client";

/**
 * First-run setup wizard (M32): company → brand → sender → case study → targeting → done.
 * Each Next checks the step and saves that section, so leaving halfway keeps what was done.
 * Compliance isn't a step: its rules come from compliance.yaml and the sender's country.
 */
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Check, Plus } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { useSettings } from "@/lib/use-settings";
import type { EditableSettings, SettingsSectionKey } from "@/lib/types";
import {
  validateBrand,
  validateCompanyProfile,
  validateSender,
  validateTargeting,
} from "@/lib/settings-validation";
import { BrandForm, BrandMark, CompanyForm, SenderForm, TargetingForm } from "@/components/settings/forms";
import { AddCapabilityModal } from "@/components/capabilities/add-capability-modal";
import { ConnectionCard, useConnections } from "@/components/settings/connections";
import { cn } from "@/lib/utils";

const STEPS = [
  { key: "company", title: "Your company", blurb: "Who you are and what you sell. Pitches and posts are written from this." },
  { key: "brand", title: "Your brand", blurb: "Make the dashboard yours: name, logo and colour." },
  { key: "sender", title: "Who sends the emails", blurb: "The name, address and postal address on every email." },
  { key: "mailbox", title: "Connect your mailbox", blurb: "Emails go out from your own address, and replies come back to it. You can do this later in Settings → Connections." },
  { key: "ai", title: "Add your Claude key", blurb: "Claude scores leads and drafts every pitch. Lead sources and other keys can be added later in Settings → Connections." },
  { key: "case_study", title: "Your first case study", blurb: "Pitches cite real results. Add one now, or skip and add them later." },
  { key: "targeting", title: "Who to look for", blurb: "Job titles, places and the categories leads are sorted into." },
  { key: "done", title: "You're set up", blurb: "Everything can be changed later in Settings." },
] as const;

function companyDomain(website: string) {
  try {
    const site = new URL(website.includes("://") ? website : "https://" + website);
    return /^https?:$/.test(site.protocol) && site.hostname.includes(".") ? site.hostname.replace(/^www\./, "") : "";
  } catch { return ""; }
}

export default function SetupPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const { data: settings, isError } = useSettings();
  const { data: caseStudies = [] } = useQuery({ queryKey: queryKeys.capabilities.all, queryFn: api.capabilities.list });
  const { data: connections } = useConnections();
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState<EditableSettings | null>(null);
  const domain = companyDomain(draft?.company.website || "");
  const suggestion = domain.split(".")[0].split("-").map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(" ");
  const [error, setError] = useState<string | null>(null);
  const [caseStudyOpen, setCaseStudyOpen] = useState(false);

  useEffect(() => {
    if (settings && !draft) {
      const { brand, company, targeting, scoring } = settings;
      setDraft({ brand, company, targeting, scoring });
    }
  }, [settings, draft]);

  const save = useMutation({
    mutationFn: async (section: SettingsSectionKey) => {
      if (!draft) throw new Error("Settings not loaded");
      return api.settings.update(section, draft[section]);
    },
    onSuccess: (next) => {
      qc.setQueryData(queryKeys.settings, next);
      qc.invalidateQueries({ queryKey: queryKeys.config });
    },
  });

  const addCaseStudy = useMutation({
    mutationFn: api.capabilities.create,
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.capabilities.all }),
  });

  const finish = useMutation({
    mutationFn: api.settings.completeSetup,
    onSuccess: (next) => {
      qc.setQueryData(queryKeys.settings, next);
      router.push("/");
    },
  });

  if (isError) {
    return (
      <Shell>
        <p className="text-sm text-apple-red">Couldn&apos;t load settings. Is the backend running?</p>
      </Shell>
    );
  }
  if (!draft) return <Shell><p className="text-sm text-apple-subtext">Loading…</p></Shell>;

  const current = STEPS[step];
  const stepConnection = connections?.find((c) => c.key === (current.key === "ai" ? "anthropic" : current.key));
  const skippable =
    (current.key === "case_study" && caseStudies.length === 0) ||
    ((current.key === "mailbox" || current.key === "ai") && !stepConnection?.configured);

  async function next() {
    if (!draft) return;
    setError(null);
    const checks: Record<string, [string | null, SettingsSectionKey | null]> = {
      company: [validateCompanyProfile(draft.company), "company"],
      brand: [validateBrand(draft.brand), "brand"],
      sender: [validateSender(draft.company), "company"],
      mailbox: [null, null],
      ai: [null, null],
      case_study: [null, null],
      targeting: [validateTargeting(draft.targeting), "targeting"],
    };
    const [problem, section] = checks[current.key] ?? [null, null];
    if (problem) return setError(problem);
    try {
      if (section) await save.mutateAsync(section);
      setStep((s) => Math.min(s + 1, STEPS.length - 1));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save. Try again.");
    }
  }

  return (
    <Shell>
      <div className="flex items-center gap-3">
        <BrandMark brand={draft.brand} />
        <p className="text-sm font-semibold text-apple-ink">{draft.brand.app_name || "Setup"}</p>
        {/* Leaving is only possible once setup has been finished before (M36). */}
        {settings?.setup_complete && (
          <Link href="/settings" className="ml-auto text-sm text-apple-subtext hover:text-apple-ink" data-testid="setup-exit">
            Exit setup
          </Link>
        )}
      </div>

      <ol className="mt-8 flex gap-1.5" aria-label="Setup progress">
        {STEPS.map((s, i) => (
          <li
            key={s.key}
            aria-current={i === step ? "step" : undefined}
            className={cn("h-1.5 flex-1 rounded-full", i <= step ? "bg-apple-blue" : "bg-apple-divider")}
          />
        ))}
      </ol>

      <div className="mt-8 space-y-1">
        <p className="text-xs font-medium text-apple-subtext">
          Step {step + 1} of {STEPS.length}
        </p>
        <h1 className="text-2xl font-semibold tracking-tight text-apple-ink" data-testid="setup-title">
          {current.title}
        </h1>
        <p className="text-sm text-apple-subtext">{current.blurb}</p>
      </div>

      <div key={current.key} className="mt-6 pw-enter">
        {current.key === "company" && (
          <div className="mb-6 p-5 rounded-2xl bg-apple-bg break-words">
            <p className="text-xs text-apple-subtext mb-2">{domain || "Enter a website below for a name suggestion"}</p>
            <p className="font-semibold text-2xl tracking-tight">{draft.company.name || suggestion || "Your company"}</p>
            <p className="mt-1 text-sm">{draft.company.tagline}</p>
            {domain && suggestion && suggestion !== draft.company.name && <button className="mt-3 text-sm text-apple-blue" onClick={() => setDraft({ ...draft, company: { ...draft.company, name: suggestion } })}>Use “{suggestion}” from the domain</button>}
          </div>
        )}
        {current.key === "company" && (
          <CompanyForm value={draft.company} onChange={(company) => setDraft({ ...draft, company })} />
        )}
        {current.key === "brand" && (
          <BrandForm value={draft.brand} onChange={(brand) => setDraft({ ...draft, brand })} companyName={draft.company.name} />
        )}
        {current.key === "sender" && (
          <SenderForm value={draft.company} onChange={(company) => setDraft({ ...draft, company })} />
        )}
        {(current.key === "mailbox" || current.key === "ai") && (
          <WizardConnection connectionKey={current.key === "mailbox" ? "mailbox" : "anthropic"} />
        )}
        {current.key === "case_study" && (
          <div className="space-y-3">
            {caseStudies.map((c) => (
              <div key={c.id} className="apple-card-flat flex items-center gap-2 px-4 py-3 text-sm text-apple-ink" data-testid="setup-case-study">
                <Check className="h-4 w-4 text-apple-green" /> {c.asset_name}
                <span className="ml-auto text-xs text-apple-subtext">{c.client_industry}</span>
              </div>
            ))}
            <button
              type="button"
              onClick={() => setCaseStudyOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-apple-input border border-dashed border-apple-divider px-4 py-3 text-sm text-apple-ink hover:bg-apple-bg"
              data-testid="setup-add-case-study"
            >
              <Plus className="h-4 w-4" /> Add a case study
            </button>
            <AddCapabilityModal
              open={caseStudyOpen}
              onClose={() => setCaseStudyOpen(false)}
              onSave={(cap) => addCaseStudy.mutate(cap)}
            />
          </div>
        )}
        {current.key === "targeting" && (
          <TargetingForm value={draft.targeting} onChange={(targeting) => setDraft({ ...draft, targeting })} compact />
        )}
        {current.key === "done" && (
          <div className="apple-card-flat space-y-2 p-5 text-sm text-apple-ink" data-testid="setup-summary">
            <p><strong>{draft.company.name}</strong>, sending as {draft.company.sender.name} ({draft.company.sender.email})</p>
            <p>
              Searching for {draft.targeting.job_titles.length} job titles in{" "}
              {draft.targeting.regions.map((r) => r.location).join(", ")}
            </p>
            <p>{draft.targeting.categories.length} signal categories, {caseStudies.length} case studies</p>
            <p className="text-xs text-apple-subtext pt-2">
              Next: add a job source (like Adzuna) in Settings → Connections, then run your first search from the Lead Pipeline.
            </p>
          </div>
        )}
      </div>

      {error && <p className="mt-4 text-sm text-apple-red" data-testid="setup-error">{error}</p>}

      <div className="mt-8 flex items-center justify-between border-t border-apple-divider pt-5">
        <button
          type="button"
          onClick={() => {
            setError(null);
            setStep((s) => Math.max(0, s - 1));
          }}
          disabled={step === 0}
          className="inline-flex items-center gap-1.5 text-sm text-apple-subtext hover:text-apple-ink disabled:invisible"
        >
          <ArrowLeft className="h-4 w-4" /> Back
        </button>
        {current.key === "done" ? (
          <button
            type="button"
            onClick={() => finish.mutate()}
            disabled={finish.isPending}
            data-testid="setup-finish"
            className="inline-flex items-center gap-1.5 rounded-apple-pill bg-apple-blue px-6 py-2 text-sm font-medium text-white shadow-apple-button hover:bg-apple-blue-hover disabled:opacity-50"
          >
            Go to dashboard <ArrowRight className="h-4 w-4" />
          </button>
        ) : (
          <button
            type="button"
            onClick={next}
            disabled={save.isPending}
            data-testid="setup-next"
            className="inline-flex items-center gap-1.5 rounded-apple-pill bg-apple-blue px-6 py-2 text-sm font-medium text-white shadow-apple-button hover:bg-apple-blue-hover disabled:opacity-50"
          >
            {skippable ? "Skip for now" : "Next"} <ArrowRight className="h-4 w-4" />
          </button>
        )}
      </div>
    </Shell>
  );
}

/** A connection card, open, for the mailbox and Claude steps (saved by its own Save button). */
function WizardConnection({ connectionKey }: { connectionKey: string }) {
  const { data, isError } = useConnections();
  if (isError) return <p className="text-sm text-apple-subtext">Connections couldn&apos;t load; add them later in Settings.</p>;
  const connection = data?.find((c) => c.key === connectionKey);
  if (!connection) return <p className="text-sm text-apple-subtext">Loading…</p>;
  return <ConnectionCard connection={connection} open />;
}

/** Full-screen overlay so the wizard hides the app's sidebar and bottom bar. */
function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 overflow-y-auto bg-white" data-testid="setup-wizard">
      <div className="mx-auto max-w-2xl px-5 py-8 md:py-14">{children}</div>
    </div>
  );
}
