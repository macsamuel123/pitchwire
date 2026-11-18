import type { Lead, SignalCategory } from "@/lib/types";

const SIGNAL_CONFIG: Record<SignalCategory, { label: string; color: string; bg: string }> = {
  FABRIC_TRANSITION: { label: "Fabric Transition", color: "bg-violet-500", bg: "bg-violet-50 text-violet-700" },
  IOT_EDGE:          { label: "IoT Edge",           color: "bg-cyan-500",   bg: "bg-cyan-50 text-cyan-700"   },
  GOVERNANCE_GAP:    { label: "Governance Gap",      color: "bg-amber-500",  bg: "bg-amber-50 text-amber-700" },
  GENERAL_MSFT:      { label: "Microsoft Stack",     color: "bg-blue-500",   bg: "bg-blue-50 text-blue-700"   },
};

export function SignalBreakdown({ leads }: { leads: Lead[] }) {
  const counts = leads.reduce((acc, l) => {
    acc[l.signal_category] = (acc[l.signal_category] || 0) + 1;
    return acc;
  }, {} as Record<SignalCategory, number>);

  const total = leads.length || 1;

  return (
    <div className="apple-card p-6">
      <h3 className="text-sm font-semibold text-apple-ink mb-4">Signal Detection</h3>
      <div className="space-y-3">
        {(Object.entries(SIGNAL_CONFIG) as [SignalCategory, typeof SIGNAL_CONFIG[SignalCategory]][]).map(
          ([key, { label, color, bg }]) => {
            const count = counts[key] || 0;
            const pct = Math.round((count / total) * 100);
            return (
              <div key={key}>
                <div className="flex items-center justify-between mb-1">
                  <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${bg}`}>{label}</span>
                  <span className="text-xs font-semibold text-apple-ink tabular-nums">{count}</span>
                </div>
                <div className="w-full bg-apple-bg rounded-full h-1.5">
                  <div
                    className={`${color} h-1.5 rounded-full transition-all duration-500`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          }
        )}
      </div>
    </div>
  );
}
