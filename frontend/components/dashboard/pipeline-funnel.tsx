import type { PipelineStats } from "@/lib/types";

const STAGES = [
  { key: "found",    label: "Found",    color: "bg-slate-200",       text: "text-slate-600" },
  { key: "filtered", label: "Filtered", color: "bg-apple-red/20",    text: "text-apple-red" },
  { key: "leads",    label: "Leads",    color: "bg-apple-orange/30", text: "text-apple-orange" },
  { key: "approved", label: "Approved", color: "bg-apple-green/30",  text: "text-apple-green" },
  { key: "sent",     label: "Sent",     color: "bg-apple-blue/20",   text: "text-apple-blue" },
] as const;

/**
 * Postings found, kept out by the noise gate, turned into leads, approved and sent (M30).
 * Percentages are of everything found, and never NaN: with nothing found they read 0%.
 */
export function PipelineFunnel({ stats }: { stats?: PipelineStats }) {
  const s = stats ?? { total: 0, filtered: 0, draft: 0, approved: 0, rejected: 0, sent: 0 };
  const values: Record<(typeof STAGES)[number]["key"], number> = {
    found: s.total + s.filtered,
    filtered: s.filtered,
    leads: s.total,
    // Sent leads were approved first, so they count towards Approved too.
    approved: s.approved + s.sent,
    sent: s.sent,
  };
  const max = Math.max(values.found, 1);
  return (
    <div className="apple-card p-6" data-testid="pipeline-funnel">
      <h3 className="text-sm font-semibold text-apple-ink mb-4">Pipeline Funnel</h3>
      <div className="space-y-2">
        {STAGES.map(({ key, label, color, text }) => {
          const value = values[key];
          const pct = values.found === 0 ? 0 : Math.round((value / max) * 100);
          return (
            <div key={key} className="flex items-center gap-3">
              <span className="text-xs text-apple-subtext w-16 text-right shrink-0">{label}</span>
              <div className="flex-1 bg-apple-bg rounded-full h-7 overflow-hidden">
                <div
                  className={`${color} h-full rounded-full flex items-center px-3 transition-all duration-500 ease-apple min-w-[2rem]`}
                  style={{ width: `${Math.max(pct, 4)}%` }}
                >
                  <span className={`text-xs font-semibold ${text}`}>{value}</span>
                </div>
              </div>
              <span className="text-xs text-apple-subtext w-10 shrink-0 tabular-nums" data-testid="funnel-pct">{pct}%</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
