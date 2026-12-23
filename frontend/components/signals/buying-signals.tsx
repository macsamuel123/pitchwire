"use client";

/** Every buying signal on a lead's company, newest first, with today's weight (M49). */
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, Radar } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { WarmthChip } from "./warmth-chip";
import { daysAgo, kindInfo, sourceLabel } from "./signal-kind";

export function BuyingSignals({ leadId, warmth }: { leadId: number; warmth: number | null | undefined }) {
  const { data: signals = [], isLoading } = useQuery({
    queryKey: queryKeys.leadSignals(leadId),
    queryFn: () => api.signals.forLead(leadId),
  });

  return (
    <div className="apple-card p-5" data-testid="buying-signals">
      <div className="mb-3 flex items-center gap-2">
        <Radar className="h-4 w-4 text-apple-blue" />
        <h3 className="text-sm font-semibold text-apple-ink">Buying signals</h3>
        {typeof warmth === "number" && <span className="ml-auto"><WarmthChip warmth={warmth} signals={signals.length} /></span>}
      </div>
      {isLoading ? (
        <p className="text-xs text-apple-subtext">Loading…</p>
      ) : signals.length === 0 ? (
        <p className="text-xs text-apple-subtext">No signals on this company yet.</p>
      ) : (
        <ol className="space-y-3">
          {signals.map((s) => {
            const { label, icon: Icon } = kindInfo(s.kind);
            return (
              <li key={s.id} className="flex gap-3" data-testid="buying-signal" data-kind={s.kind}>
                <span className="mt-0.5 flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-full bg-apple-blue/10">
                  <Icon className="h-3.5 w-3.5 text-apple-blue" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-baseline gap-x-2 text-sm font-medium text-apple-ink">
                    {s.headline}
                    {s.url && (
                      <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-apple-subtext hover:text-apple-blue" aria-label="Open source">
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </p>
                  <p className="mt-0.5 text-xs text-apple-subtext">{s.summary}</p>
                  <p className="mt-1 text-[11px] text-apple-subtext">
                    {label} · {sourceLabel(s.source)} · {daysAgo(s.occurred_at)}
                  </p>
                </div>
                <div className="w-14 flex-shrink-0 pt-1" title={`Weight today ${s.weight_now} (was ${s.strength})`}>
                  <div className="h-1.5 rounded-full bg-apple-bg">
                    <div className="h-1.5 rounded-full bg-apple-blue" style={{ width: `${Math.min(100, s.weight_now)}%` }} />
                  </div>
                  <p className="mt-1 text-right text-[10px] tabular-nums text-apple-subtext">{s.weight_now}</p>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
