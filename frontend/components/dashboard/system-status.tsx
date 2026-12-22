import type { OverviewData } from "@/lib/types";

const DOT = {
  ok: "bg-apple-green",
  warn: "bg-apple-orange",
  off: "bg-apple-subtext/40",
} as const;

/** Whether each part of the pipeline is configured and on (M30); never shows a key. */
export function SystemStatus({ lines }: { lines: OverviewData["system"] }) {
  return (
    <div className="apple-card p-5 space-y-3" data-testid="system-status">
      <h3 className="text-sm font-semibold text-apple-ink">System Status</h3>
      {lines.length === 0 && <p className="text-xs text-apple-subtext">Loading…</p>}
      {lines.map(({ key, label, state, detail }) => (
        <div key={key} className="flex items-start justify-between gap-3" data-testid="system-line" data-state={state}>
          <span className="text-xs text-apple-subtext">{label}</span>
          <div className="flex items-center gap-1.5 text-right">
            <span className={`h-1.5 w-1.5 rounded-full flex-shrink-0 ${DOT[state]}`} />
            <span className="text-xs font-medium text-apple-ink">{detail}</span>
          </div>
        </div>
      ))}
    </div>
  );
}
