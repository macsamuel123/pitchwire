"use client";

/**
 * The signal feed (M49): new buying signals as they come in (funding rounds, new leaders, new
 * technology, company news and hiring), so a person can put the good ones into the pipeline.
 * Adding one creates a lead for the company (or links the one it already has); nothing is
 * contacted until its draft is approved, as for every lead.
 */
import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Check, ExternalLink, MessageCircle, Plus, Radar, RefreshCw, X } from "lucide-react";
import { ImportEngagers } from "@/components/signals/import-engagers";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";
import { WarmthChip } from "@/components/signals/warmth-chip";
import { daysAgo, kindInfo, sourceLabel } from "@/components/signals/signal-kind";
import type { CompanySignal } from "@/lib/types";

const KIND_FILTERS = ["", "post_engagement", "funding", "leadership_hire", "tech_adoption", "company_news", "job_posting"];
const STATUS_FILTERS = [
  { value: "new", label: "New" },
  { value: "in_pipeline", label: "In pipeline" },
  { value: "dismissed", label: "Dismissed" },
  { value: "", label: "All" },
];

function FeedItem({ signal }: { signal: CompanySignal }) {
  const qc = useQueryClient();
  const { label, icon: Icon } = kindInfo(signal.kind);
  const refresh = () => {
    qc.invalidateQueries({ queryKey: queryKeys.signals });
    qc.invalidateQueries({ queryKey: ["leads"] });
  };
  const add = useMutation({ mutationFn: () => api.signals.addToPipeline(signal.id), onSuccess: refresh });
  const dismiss = useMutation({ mutationFn: () => api.signals.dismiss(signal.id), onSuccess: refresh });
  const error = (add.error ?? dismiss.error) as Error | null;

  return (
    <li className="apple-card p-4 sm:p-5" data-testid="feed-item" data-kind={signal.kind} data-status={signal.status}>
      <div className="flex gap-3">
        <span className="mt-0.5 flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full bg-apple-blue/10">
          <Icon className="h-4 w-4 text-apple-blue" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[15px] font-semibold text-apple-ink">{signal.company_name}</span>
            <WarmthChip warmth={signal.company_warmth} />
          </div>
          <p className="mt-1 flex items-baseline gap-2 text-sm font-medium text-apple-ink">
            {signal.headline}
            {signal.url && (
              <a href={signal.url} target="_blank" rel="noopener noreferrer" aria-label="Open source" className="text-apple-subtext hover:text-apple-blue">
                <ExternalLink className="h-3 w-3" />
              </a>
            )}
          </p>
          {signal.person_name && (
            <p className="mt-0.5 text-xs text-apple-ink" data-testid="feed-person">
              {signal.person_name}
              {signal.person_title && ` · ${signal.person_title}`}
              {signal.person_url && (
                <a href={signal.person_url} target="_blank" rel="noopener noreferrer" className="ml-1.5 text-apple-blue">
                  Profile
                </a>
              )}
            </p>
          )}
          <p className="mt-0.5 text-sm text-apple-subtext">{signal.summary}</p>
          <p className="mt-1.5 text-[11px] text-apple-subtext">
            {label} · {sourceLabel(signal.source)} · {daysAgo(signal.occurred_at)}
            {signal.company_domain && ` · ${signal.company_domain}`}
          </p>
          {error && <p className="mt-1 text-xs text-apple-red" data-testid="feed-error">{error.message}</p>}
        </div>
        <div className="flex flex-shrink-0 flex-col items-end gap-2">
          {signal.status === "in_pipeline" && signal.lead_id ? (
            <Link
              href={`/leads/${signal.lead_id}`}
              data-testid="feed-open-lead"
              className="flex items-center gap-1 rounded-apple-pill bg-apple-green/10 px-3 py-1.5 text-xs font-medium text-apple-green"
            >
              <Check className="h-3.5 w-3.5" /> In pipeline <ArrowRight className="h-3 w-3" />
            </Link>
          ) : signal.status === "dismissed" ? (
            <span className="text-xs text-apple-subtext">Dismissed</span>
          ) : (
            <>
              <button
                type="button"
                onClick={() => add.mutate()}
                disabled={add.isPending}
                data-testid="feed-add"
                className="flex items-center gap-1 rounded-apple-pill bg-apple-blue px-3 py-1.5 text-xs font-medium text-white shadow-apple-button disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" /> {add.isPending ? "Adding…" : "Add to pipeline"}
              </button>
              <button
                type="button"
                onClick={() => dismiss.mutate()}
                disabled={dismiss.isPending}
                data-testid="feed-dismiss"
                className="flex items-center gap-1 px-2 text-xs text-apple-subtext hover:text-apple-ink"
              >
                <X className="h-3 w-3" /> Dismiss
              </button>
            </>
          )}
        </div>
      </div>
    </li>
  );
}

export default function SignalsPage() {
  const qc = useQueryClient();
  const [kind, setKind] = useState("");
  const [status, setStatus] = useState("new");
  const [importing, setImporting] = useState(false);
  const [query, search] = useState("");
  const [warm, sort] = useState(false);
  const { data: feed = [], isLoading, isError, refetch } = useQuery({
    queryKey: [...queryKeys.signals, "feed", kind, status],
    queryFn: () => api.signals.feed({ kind: kind || undefined, status: status || undefined }),
  });
  const signals = feed.filter(s => [s.company_name, s.headline, s.person_name, s.summary].some(value =>
    value?.toLowerCase().includes(query.trim().toLowerCase())));
  if (warm) signals.sort((a,b) => (b.company_warmth ?? 0) - (a.company_warmth ?? 0));
  const check = useMutation({
    mutationKey: ["activity", "Checking signals"],
    mutationFn: api.signals.refresh,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.signals });
      qc.invalidateQueries({ queryKey: ["leads"] });
    },
  });

  return (
    <div className="space-y-6" data-testid="signals-page">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="min-w-0 sm:flex-1">
          <p className="text-xs font-semibold uppercase tracking-widest text-apple-subtext">Signals</p>
          <h1 className="text-2xl font-semibold tracking-tight text-apple-ink sm:text-3xl">Signal feed</h1>
          <p className="mt-1 text-sm text-apple-subtext">
            Companies that just raised, hired a new leader, adopted new technology, made news or posted a relevant
            job, and people who engaged with your posts. Add the good ones to the pipeline.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setImporting(true)}
          data-testid="engagers-open"
          className="flex shrink-0 items-center gap-1.5 self-start whitespace-nowrap rounded-apple-pill border border-apple-divider bg-white px-3.5 py-2 text-sm font-medium text-apple-ink hover:bg-apple-bg sm:self-auto"
        >
          <MessageCircle className="h-3.5 w-3.5" /> Import post engagers
        </button>
        <button
          type="button"
          onClick={() => check.mutate()}
          disabled={check.isPending}
          data-testid="feed-check"
          className="flex shrink-0 items-center gap-1.5 self-start whitespace-nowrap rounded-apple-pill border border-apple-divider bg-white px-3.5 py-2 text-sm font-medium text-apple-blue hover:bg-apple-bg disabled:opacity-50 sm:self-auto"
        >
          <RefreshCw className={cn("h-3.5 w-3.5", check.isPending && "animate-spin")} /> Check for new signals
        </button>
      </div>

      {importing && <ImportEngagers onClose={() => setImporting(false)} />}

      {check.data && (
        <p className="text-sm text-apple-subtext" data-testid="feed-check-result">
          Found {check.data.found}, {check.data.new} new.
          {check.data.skipped_sources.length > 0 && ` Skipped (add their keys in Settings → Connections): ${check.data.skipped_sources.join(", ")}.`}
        </p>
      )}

      <div className="flex gap-3 items-center">
        <input className="pw-find min-w-0 flex-1" aria-label="Search signals" placeholder="Search companies, people or news" type="search" value={query} onChange={e => search(e.target.value)}/>
        <button className="text-sm rounded-full bg-apple-bg py-2 px-4 aria-pressed:text-white aria-pressed:bg-apple-blue" aria-pressed={warm} onClick={() => sort(!warm)}>Warmest first</button>
      </div>
      <div className="flex flex-wrap items-center gap-2" data-testid="feed-filters">
        {KIND_FILTERS.map((k) => (
          <button
            key={k || "all"}
            type="button"
            onClick={() => setKind(k)}
            data-testid="feed-kind"
            className={cn(
              "rounded-full px-3 py-1.5 text-xs font-medium ring-1 ring-inset",
              kind === k ? "bg-apple-blue text-white ring-apple-blue" : "bg-white text-apple-ink ring-apple-divider hover:bg-apple-bg",
            )}
          >
            {k ? kindInfo(k).label : "All kinds"}
          </button>
        ))}
        <select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          data-testid="feed-status"
          className="ml-auto rounded-apple-input border border-apple-divider bg-white px-3 py-1.5 text-xs"
        >
          {STATUS_FILTERS.map((s) => (
            <option key={s.value || "all"} value={s.value}>{s.label}</option>
          ))}
        </select>
      </div>

      {isLoading ? (
        <p className="text-sm text-apple-subtext">Loading…</p>
      ) : isError ? (
        <button className="text-sm text-apple-blue" onClick={() => refetch()}>Couldn’t load signals. Retry</button>
      ) : !signals.length && query ? (
        <button className="text-sm text-apple-blue" onClick={() => search("")}>No matches. Clear search</button>
      ) : signals.length === 0 ? (
        <div className="apple-card flex flex-col items-center gap-2 p-10 text-center" data-testid="feed-empty">
          <Radar className="h-6 w-6 text-apple-subtext" />
          <p className="text-sm text-apple-ink">Nothing here yet.</p>
          <p className="text-xs text-apple-subtext">Check for new signals, or change the filters.</p>
        </div>
      ) : (
        <ul className="space-y-3">
          {signals.map((s) => (
            <FeedItem key={s.id} signal={s} />
          ))}
        </ul>
      )}
    </div>
  );
}
