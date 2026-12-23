"use client";

/** The newest buying signals across all companies, for the Overview (M49). */
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Radar, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { daysAgo, kindInfo } from "@/components/signals/signal-kind";

export function FreshSignals() {
  const qc = useQueryClient();
  const { data: signals = [] } = useQuery({ queryKey: queryKeys.signals, queryFn: () => api.signals.recent(8) });
  const refresh = useMutation({
    mutationFn: api.signals.refresh,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.signals });
      qc.invalidateQueries({ queryKey: ["leads"] });
    },
  });

  return (
    <div className="apple-card p-5" data-testid="fresh-signals">
      <div className="mb-3 flex items-center gap-2">
        <Radar className="h-4 w-4 text-apple-blue" />
        <h3 className="text-sm font-semibold text-apple-ink">Fresh signals</h3>
        <Link href="/signals" className="text-xs font-medium text-apple-blue" data-testid="fresh-signals-feed">
          Open feed
        </Link>
        <button
          type="button"
          onClick={() => refresh.mutate()}
          disabled={refresh.isPending}
          data-testid="signals-refresh"
          className="ml-auto flex items-center gap-1 rounded-apple-input px-2 py-1 text-xs font-medium text-apple-blue hover:bg-apple-bg disabled:opacity-50"
        >
          <RefreshCw className={refresh.isPending ? "h-3 w-3 animate-spin" : "h-3 w-3"} /> Check now
        </button>
      </div>
      {refresh.data && (
        <p className="mb-2 text-xs text-apple-subtext" data-testid="signals-refresh-result">
          Found {refresh.data.found}, {refresh.data.new} new, {refresh.data.leads_created} new{" "}
          {refresh.data.leads_created === 1 ? "lead" : "leads"}.
          {refresh.data.skipped_sources.length > 0 && ` Skipped (no key): ${refresh.data.skipped_sources.join(", ")}.`}
        </p>
      )}
      {signals.length === 0 ? (
        <p className="text-xs text-apple-subtext">No signals yet. They appear here as funding, new leaders, new tech and news come in.</p>
      ) : (
        <ul className="space-y-2.5">
          {signals.map((s) => {
            const { label, icon: Icon } = kindInfo(s.kind);
            const body = (
              <>
                <Icon className="mt-0.5 h-3.5 w-3.5 flex-shrink-0 text-apple-blue" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm text-apple-ink">
                    <span className="font-medium">{s.company_name}</span>: {s.headline}
                  </span>
                  <span className="text-[11px] text-apple-subtext">
                    {label} · {daysAgo(s.occurred_at)}
                  </span>
                </span>
              </>
            );
            return (
              <li key={s.id} data-testid="fresh-signal">
                {s.lead_id ? (
                  <Link href={`/leads/${s.lead_id}`} className="flex gap-2 rounded-apple-input hover:bg-apple-bg">
                    {body}
                  </Link>
                ) : (
                  <div className="flex gap-2">{body}</div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
