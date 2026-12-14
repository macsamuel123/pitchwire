"use client";

import { signalColor } from "@/lib/signal-colors";
import { resolveSignal, useConfig } from "@/lib/use-config";
import type { Lead } from "@/lib/types";

export function SignalBreakdown({ leads }: { leads: Lead[] }) {
  const { data: config } = useConfig();

  // Count by resolved key, so unknown keys add to the fallback category.
  const counts = leads.reduce<Record<string, number>>((acc, l) => {
    const key = resolveSignal(config, l.signal_category).key;
    acc[key] = (acc[key] || 0) + 1;
    return acc;
  }, {});

  const total = leads.length || 1;

  return (
    <div className="apple-card p-6">
      <h3 className="text-sm font-semibold text-apple-ink mb-4">Signal Detection</h3>
      <div className="space-y-3">
        {(config?.signals ?? []).map(({ key, label, color }) => {
          const count = counts[key] || 0;
          const pct = Math.round((count / total) * 100);
          const classes = signalColor(color);
          return (
            <div key={key}>
              <div className="flex items-center justify-between mb-1">
                <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${classes.badge}`}>{label}</span>
                <span className="text-xs font-semibold text-apple-ink tabular-nums">{count}</span>
              </div>
              <div className="w-full bg-apple-bg rounded-full h-1.5">
                <div
                  className={`${classes.bar} h-1.5 rounded-full transition-all duration-500`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
