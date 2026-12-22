"use client";

import { signalColor } from "@/lib/signal-colors";
import type { OverviewData } from "@/lib/types";

/** Leads per configured signal category, counted by the backend (M30). */
export function SignalBreakdown({ signals }: { signals: OverviewData["signals"] }) {
  const total = signals.reduce((sum, s) => sum + s.count, 0);

  return (
    <div className="apple-card p-6" data-testid="signal-breakdown">
      <h3 className="text-sm font-semibold text-apple-ink mb-4">Signal Detection</h3>
      <div className="space-y-3">
        {signals.map(({ key, label, color, count }) => {
          const pct = total === 0 ? 0 : Math.round((count / total) * 100);
          const classes = signalColor(color);
          return (
            <div key={key}>
              <div className="flex items-center justify-between mb-1">
                <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${classes.badge}`}>{label}</span>
                <span className="text-xs font-semibold text-apple-ink tabular-nums">{count}</span>
              </div>
              <div className="w-full bg-apple-bg rounded-full h-1.5">
                <div className={`${classes.bar} h-1.5 rounded-full transition-all duration-500`} style={{ width: `${pct}%` }} />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
