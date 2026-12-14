"use client";

import { useConfig } from "@/lib/use-config";

/**
 * The active scoring pack's labels from config. With `scores`, shows each dimension's score;
 * without, shows "Not scored" (lead scores arrive with M11).
 */
export function ScoreCard({
  scores,
  showTiers = false,
}: {
  scores?: Record<string, number | null>;
  showTiers?: boolean;
}) {
  const { data: config } = useConfig();
  if (!config) return null;
  const { label, dimensions, tiers } = config.scoring;

  return (
    <div className="apple-card p-5" data-testid="score-card">
      <h3 className="text-sm font-semibold text-apple-ink">{label}</h3>
      <p className="text-[11px] text-apple-subtext mb-3">Scoring dimensions</p>
      <div className="space-y-2">
        {dimensions.map(({ key, label: dimension }) => {
          const value = scores?.[key];
          return (
            <div key={key} className="flex items-center justify-between gap-3">
              <span className="text-xs text-apple-subtext">{dimension}</span>
              <span className="text-xs font-medium text-apple-ink tabular-nums">
                {value === undefined || value === null ? "Not scored" : value}
              </span>
            </div>
          );
        })}
      </div>
      {showTiers && (
        <div className="mt-4 pt-3 border-t border-apple-divider/60 flex flex-wrap gap-1.5">
          {tiers.map((tier) => (
            <span
              key={tier.label}
              className="text-[10px] font-medium text-apple-subtext bg-apple-bg border border-apple-divider rounded-full px-2 py-0.5"
            >
              {tier.label} · {tier.min_total}+
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
