/** How warm a company is from its stacked buying signals (M49). */
import { Flame } from "lucide-react";
import { cn } from "@/lib/utils";

export function warmthTier(warmth: number): "hot" | "warm" | "cool" {
  if (warmth >= 70) return "hot";
  if (warmth >= 35) return "warm";
  return "cool";
}

const STYLES = {
  hot: "bg-apple-red/10 text-apple-red ring-apple-red/20",
  warm: "bg-apple-orange/10 text-apple-orange ring-apple-orange/20",
  cool: "bg-apple-bg text-apple-subtext ring-apple-divider",
} as const;

const LABELS = { hot: "Hot", warm: "Warm", cool: "Cool" } as const;

export function WarmthChip({ warmth, signals }: { warmth: number; signals?: number }) {
  const tier = warmthTier(warmth);
  return (
    <span
      className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset", STYLES[tier])}
      title={`Warmth ${warmth} of 100 from ${signals ?? "its"} buying signals`}
      data-testid="warmth-chip"
      data-tier={tier}
    >
      <Flame className="h-3 w-3" />
      {LABELS[tier]} {warmth}
      {signals !== undefined && signals > 1 && <span className="text-[10px] opacity-75">· {signals} signals</span>}
    </span>
  );
}
