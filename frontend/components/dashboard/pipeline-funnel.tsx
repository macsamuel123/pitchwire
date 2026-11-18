import type { PipelineStats } from "@/lib/types";

const STAGES = [
  { key: "total",    label: "Ingested",  color: "bg-slate-200",       text: "text-slate-600" },
  { key: "filtered", label: "Filtered",  color: "bg-apple-red/20",    text: "text-apple-red" },
  { key: "draft",    label: "Draft",     color: "bg-apple-orange/30", text: "text-apple-orange" },
  { key: "approved", label: "Approved",  color: "bg-apple-green/30",  text: "text-apple-green" },
  { key: "sent",     label: "Sent",      color: "bg-apple-blue/20",   text: "text-apple-blue" },
] as const;

export function PipelineFunnel({ stats }: { stats: PipelineStats }) {
  const max = Math.max(stats.total, 1);
  return (
    <div className="apple-card p-6">
      <h3 className="text-sm font-semibold text-apple-ink mb-4">Pipeline Funnel</h3>
      <div className="space-y-2">
        {STAGES.map(({ key, label, color, text }) => {
          const value = stats[key as keyof PipelineStats] as number;
          const pct = Math.round((value / max) * 100);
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
              <span className="text-xs text-apple-subtext w-8 shrink-0">{pct}%</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
