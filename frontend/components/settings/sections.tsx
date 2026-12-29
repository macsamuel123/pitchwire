"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Globe, History, Search, type LucideIcon } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn, formatDate } from "@/lib/utils";
import { useConfig } from "@/lib/use-config";

export function SettingsSection({ icon: Icon, title, color, children }: {
  icon: LucideIcon; title: string; color: string; children: React.ReactNode;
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

export function SourcesSection() {
  const { data: config } = useConfig();
  return (
    <SettingsSection icon={Globe} title="Job Sources" color="text-apple-orange">
      <p className="text-xs text-apple-subtext -mt-1">
        A source runs once its keys are added under Connections.
      </p>
      <div className="divide-y divide-apple-divider/50">
        {(config?.sources ?? []).map((source) => (
          <div key={source.key} className="flex items-center justify-between py-2.5" data-testid="source-row">
            <span className="text-sm text-apple-ink">{source.label}</span>
            <span
              className={cn(
                "text-[11px] font-medium px-2 py-0.5 rounded-full",
                source.configured
                  ? "bg-apple-green/10 text-apple-green"
                  : "bg-apple-bg text-apple-subtext border border-apple-divider",
              )}
            >
              {source.configured ? "configured" : "not configured"}
            </span>
          </div>
        ))}
      </div>
    </SettingsSection>
  );
}



/** Web search lanes (M60): weekly web searches whose results become draft leads. */
export function WebLanesSection() {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: queryKeys.scraper.webLanes, queryFn: api.scraper.webLanes });
  const run = useMutation({
    mutationFn: () => api.scraper.runWebLanes(),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.scraper.webLanes }),
  });
  const blocked = !data?.enabled
    ? "Turned off. Turn them on with web_search.enabled in signals.yaml."
    : !data.configured
      ? "Needs a SerpApi key, added under Connections."
      : null;
  return (
    <SettingsSection icon={Search} title="Web Search Lanes" color="text-apple-blue">
      <p className="text-xs text-apple-subtext -mt-1">
        Weekly web searches ({data?.schedule ?? "weekly"}). The model picks the leads from the results;
        each lands as a draft with its lane&apos;s badge, and nothing is sent.
      </p>
      <div className="divide-y divide-apple-divider/50">
        {(data?.lanes ?? []).map((lane) => (
          <div key={lane.key} className="flex items-center justify-between py-2.5" data-testid="web-lane-row">
            <span className="text-sm text-apple-ink">{lane.label}</span>
            <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-apple-bg text-apple-subtext border border-apple-divider">
              {lane.engagement === "contract" ? "Contract" : "Outreach"}
            </span>
          </div>
        ))}
        {data && data.lanes.length === 0 && (
          <p className="py-2.5 text-xs text-apple-subtext">No lanes set up yet (web_search.lanes).</p>
        )}
      </div>
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => run.mutate()}
          disabled={run.isPending || blocked !== null}
          data-testid="web-lanes-run"
          className="rounded-apple-pill border border-apple-divider bg-white px-4 py-2 text-sm text-apple-ink hover:bg-apple-bg disabled:opacity-40"
        >
          {run.isPending ? "Starting…" : "Run now"}
        </button>
        <span className="text-xs text-apple-subtext" data-testid="web-lanes-note">
          {run.isSuccess
            ? `Started run ${run.data.run_id}. New leads appear in the pipeline as drafts.`
            : run.error
              ? run.error.message
              : blocked ??
                (data?.last_run
                  ? `Last run ${formatDate(data.last_run.created_at)}: ${data.last_run.summary.created ?? 0} new leads.`
                  : "Not run yet.")}
        </span>
      </div>
    </SettingsSection>
  );
}

const RUN_STATUS_STYLE: Record<string, string> = {
  completed: "bg-apple-green/10 text-apple-green",
  running: "bg-apple-blue/10 text-apple-blue",
  queued: "bg-apple-blue/10 text-apple-blue",
  failed: "bg-apple-red/10 text-apple-red",
  budget_exceeded: "bg-apple-orange/10 text-apple-orange",
  interrupted: "bg-apple-orange/10 text-apple-orange",
};

/** The latest search run: its status, when it started and what it produced (M14-C1). */
export function LastRunSection() {
  const { data: status } = useQuery({
    queryKey: queryKeys.scraper.status,
    queryFn: api.scraper.status,
  });
  const lastRun = status?.last_run ?? null;
  const { data: run } = useQuery({
    queryKey: queryKeys.scraper.run(lastRun?.run_id ?? 0),
    queryFn: () => api.scraper.getRun(lastRun!.run_id),
    enabled: lastRun !== null,
  });
  return (
    <SettingsSection icon={History} title="Latest Search Run" color="text-apple-blue">
      {lastRun === null ? (
        <p className="text-xs text-apple-subtext" data-testid="last-run">
          No search has run yet.
        </p>
      ) : (
        <div className="space-y-2" data-testid="last-run">
          <div className="flex items-center justify-between">
            <span className="text-sm text-apple-ink">Run #{lastRun.run_id}</span>
            <span
              className={cn(
                "text-[11px] font-medium px-2 py-0.5 rounded-full",
                RUN_STATUS_STYLE[lastRun.status] ?? "bg-apple-bg text-apple-subtext",
              )}
              data-testid="last-run-status"
            >
              {lastRun.status.replace("_", " ")}
            </span>
          </div>
          <p className="text-xs text-apple-subtext">Started {formatDate(lastRun.created_at)}</p>
          {run && (
            <p className="text-xs text-apple-subtext">
              {run.counts.created ?? 0} new · {run.counts.duplicate ?? 0} duplicates ·{" "}
              {(run.counts.gated ?? 0) + (run.counts.excluded ?? 0)} filtered
            </p>
          )}
        </div>
      )}
    </SettingsSection>
  );
}
