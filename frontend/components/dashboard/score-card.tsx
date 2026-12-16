"use client";

import { useConfig } from "@/lib/use-config";
import type { LeadScore } from "@/lib/types";

/**
 * The active scoring pack from config. With a `score`, shows the pack name, a bar per dimension,
 * the total, the tier and the gap recommendations; with `score === null`, "Not scored".
 * Without `score` at all (the dashboard), it lists the pack's dimensions.
 */
export function ScoreCard({
  score,
  showTiers = false,
  onScore,
  scoring = false,
}: {
  score?: LeadScore | null;
  showTiers?: boolean;
  onScore?: () => void;
  scoring?: boolean;
}) {
  const { data: config } = useConfig();
  if (!config) return null;
  const { label, name, dimensions, tiers, scale } = config.scoring;
  const span = Math.max(1, scale.max - scale.min);
  const scored = score ?? null;

  return (
    <div className="apple-card p-5" data-testid="score-card">
      <div className="flex items-start justify-between gap-3 mb-3">
        <div className="min-w-0">
          <h3 className="text-sm font-semibold text-apple-ink">{label}</h3>
          <p className="text-[11px] text-apple-subtext truncate" data-testid="score-pack">
            {scored ? scored.pack_name : name}
          </p>
        </div>
        {scored && (
          <div className="text-right flex-shrink-0" data-testid="score-total">
            <p className="text-lg font-semibold text-apple-ink tabular-nums leading-none">
              {scored.total}
              <span className="text-[11px] font-normal text-apple-subtext">/100</span>
            </p>
            <p className="text-[11px] font-medium text-apple-blue mt-1">{scored.tier}</p>
          </div>
        )}
      </div>

      {score === undefined ? (
        <div className="space-y-2">
          {dimensions.map(({ key, label: dimension }) => (
            <div key={key} className="flex items-center justify-between gap-3">
              <span className="text-xs text-apple-subtext">{dimension}</span>
            </div>
          ))}
        </div>
      ) : scored ? (
        <div className="space-y-2.5">
          {scored.dimensions.map((d) => (
            <div key={d.key} data-testid="score-dimension">
              <div className="flex items-center justify-between gap-3 mb-1">
                <span className="text-xs text-apple-subtext">{d.label}</span>
                <span className="text-xs font-medium text-apple-ink tabular-nums">
                  {d.score}/{scale.max}
                </span>
              </div>
              <div className="h-1.5 bg-apple-divider/70 rounded-full overflow-hidden">
                <div
                  className="h-full bg-apple-blue rounded-full"
                  style={{ width: `${((d.score - scale.min) / span) * 100}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      ) : (
        <p className="text-xs text-apple-subtext">Not scored</p>
      )}

      {scored && scored.gaps.length > 0 && (
        <div className="mt-4 pt-3 border-t border-apple-divider/60" data-testid="score-gaps">
          <p className="text-[11px] font-semibold text-apple-ink mb-1.5">Gaps to raise</p>
          <ul className="space-y-1.5">
            {scored.gaps.map((gap) => (
              <li key={gap.key} className="text-xs text-apple-subtext">
                {gap.recommendation}
              </li>
            ))}
          </ul>
        </div>
      )}

      {onScore && (
        <button
          type="button"
          onClick={onScore}
          disabled={scoring}
          className="mt-4 w-full text-xs font-medium text-apple-blue bg-apple-blue/10 hover:bg-apple-blue/15 rounded-lg py-2 disabled:opacity-60"
        >
          {scoring ? "Scoring…" : scored ? "Score again" : "Score lead"}
        </button>
      )}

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
