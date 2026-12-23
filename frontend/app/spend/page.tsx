"use client";

import { useQuery } from "@tanstack/react-query";
import { StatCard } from "@/components/ui/stat-card";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { formatMicros } from "@/lib/utils";
import { SecurityScreen } from "@/components/spend/security-screen";

export default function SpendPage() {
  const { data, isLoading, isError } = useQuery({
    queryKey: queryKeys.spend,
    queryFn: api.spend.get,
  });

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">Cost control</p>
        <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">Spend</h1>
        <p className="mt-1 text-sm text-apple-subtext">
          LLM spend against your caps, how calls were routed, paid-API calls today, and what the security screen
          held. Days are counted in UTC.
        </p>
      </div>

      {isLoading ? (
        <div className="apple-card px-6 py-10 text-center text-sm text-apple-subtext">Loading…</div>
      ) : isError || !data ? (
        <div className="apple-card px-6 py-10 text-center text-sm text-apple-red">
          Could not load spend.
        </div>
      ) : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="spend-stats">
            <StatCard label="Spent today" value={formatMicros(data.today_micros)} color="blue" />
            <StatCard label="Last 7 days" value={formatMicros(data.week_micros)} />
            <StatCard
              label={`Left today of ${formatMicros(data.caps.per_day_micros)}`}
              value={formatMicros(data.remaining_today_micros)}
              color={data.remaining_today_micros === 0 ? "red" : "green"}
            />
            <StatCard label="Cap per run" value={formatMicros(data.caps.per_run_micros)} color="orange" />
          </div>

          <div className="grid gap-4 lg:grid-cols-3">
            <div className="apple-card overflow-hidden lg:col-span-2">
              <div className="px-6 py-4 border-b border-apple-divider/60">
                <h3 className="text-sm font-semibold text-apple-ink">By feature (last 7 days)</h3>
              </div>
              {data.by_feature.length === 0 ? (
                <div className="px-6 py-10 text-center text-sm text-apple-subtext">No LLM calls yet.</div>
              ) : (
                <div className="divide-y divide-apple-divider/40" data-testid="spend-by-feature">
                  {data.by_feature.map(({ feature, micros }) => (
                    <div key={feature} className="px-6 py-3.5 flex items-center justify-between gap-4">
                      <span className="text-sm text-apple-ink font-medium">{feature}</span>
                      <span className="text-sm text-apple-ink tabular-nums">{formatMicros(micros)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="apple-card overflow-hidden">
              <div className="px-6 py-4 border-b border-apple-divider/60">
                <h3 className="text-sm font-semibold text-apple-ink">Paid-API calls today</h3>
              </div>
              {data.paid_api_calls_today.length === 0 ? (
                <div className="px-6 py-10 text-center text-sm text-apple-subtext">No paid calls today.</div>
              ) : (
                <div className="divide-y divide-apple-divider/40">
                  {data.paid_api_calls_today.map(({ provider, count }) => (
                    <div key={provider} className="px-6 py-3.5 flex items-center justify-between gap-4">
                      <span className="text-sm text-apple-ink font-medium">{provider}</span>
                      <span className="text-sm text-apple-subtext tabular-nums">{count} calls</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {data.by_route && data.by_route.length > 0 && (
            <div className="apple-card overflow-hidden" data-testid="spend-by-route">
              <div className="px-6 py-4 border-b border-apple-divider/60">
                <h3 className="text-sm font-semibold text-apple-ink">How calls were routed (last 7 days)</h3>
              </div>
              <div className="divide-y divide-apple-divider/40">
                {data.by_route.map(({ tier, reason, calls, micros }) => (
                  <div key={`${tier}-${reason}`} className="px-6 py-3.5 flex items-center gap-4">
                    <span className="w-16 rounded-full bg-apple-blue/10 px-2 py-0.5 text-center text-[11px] font-medium text-apple-blue">{tier}</span>
                    <span className="flex-1 text-sm text-apple-ink">{reason}</span>
                    <span className="text-xs text-apple-subtext tabular-nums">{calls} calls</span>
                    <span className="w-16 text-right text-sm text-apple-ink tabular-nums">{formatMicros(micros)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <SecurityScreen />
        </>
      )}
    </div>
  );
}
