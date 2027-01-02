"use client";

import { RotateCw } from "lucide-react";
import type { LeadStage, StageStatus } from "@/lib/types";

const STAGE_LABELS: Record<string, string> = {
  search: "Search",
  noise_gate: "Noise gate",
  scoring: "Score",
  contact: "Contact",
  research: "Research",
  pitch: "Pitch + deck",
};

const STATUS_STYLE: Record<StageStatus, string> = {
  done: "bg-apple-green/10 text-apple-green",
  pending: "bg-apple-bg text-apple-subtext",
  skipped: "bg-apple-bg text-apple-subtext",
  failed: "bg-apple-red/10 text-apple-red",
  waiting_review: "bg-apple-orange/10 text-apple-orange",
};

/** The lead's pipeline stages in order, with Retry on failed ones (M14-C1). */
export function StageList({
  stages,
  onRetry,
  retrying,
}: {
  stages: LeadStage[];
  onRetry: (stage: string) => void;
  retrying: string | null;
}) {
  const done = stages.filter(s => s.status === "done").length;
  return (
    <div className="apple-card p-5" data-testid="stage-list">
      <h3 className="text-sm font-semibold text-apple-ink mb-3">Pipeline <span className="float-right font-normal text-apple-subtext">{done} of {stages.length} complete</span></h3>
      <div className="mb-4 flex gap-1" aria-hidden="true">
        {stages.map(s => <span key={s.stage} className={"pw-stage " + s.status}/>)}
      </div>
      <ol className="space-y-2">
        {stages.map((s) => (
          <li
            key={s.stage}
            className="flex items-center justify-between gap-3"
            data-testid={`stage-${s.stage}`}
          >
            <div className="min-w-0">
              <p className="text-xs font-medium text-apple-ink">{STAGE_LABELS[s.stage] ?? s.stage}</p>
              {s.error && (
                <p className="text-[11px] text-apple-subtext truncate" title={s.error}>
                  {s.error}
                </p>
              )}
            </div>
            <div className="flex items-center gap-2 flex-shrink-0">
              <span
                className={`text-[10px] font-medium uppercase tracking-wide rounded-full px-2 py-0.5 ${STATUS_STYLE[s.status]}`}
                data-testid="stage-status"
              >
                {s.status === "waiting_review" ? "needs review" : s.status}
              </span>
              {s.status === "failed" && s.retryable && (
                <button
                  type="button"
                  onClick={() => onRetry(s.stage)}
                  disabled={retrying !== null}
                  className="flex items-center gap-1 text-[11px] font-medium text-apple-blue min-h-[32px] px-2 rounded-lg hover:bg-apple-blue/10 disabled:opacity-50"
                >
                  <RotateCw className={`h-3 w-3 ${retrying === s.stage ? "animate-spin" : ""}`} />
                  Retry
                </button>
              )}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
