import { cn } from "@/lib/utils";
import type { SignalCategory } from "@/lib/types";

const signalConfig: Record<SignalCategory, { label: string; style: string }> = {
  FABRIC_TRANSITION: {
    label: "Fabric Transition",
    style: "bg-violet-50 text-violet-700 ring-1 ring-inset ring-violet-600/20",
  },
  IOT_EDGE: {
    label: "IoT Edge",
    style: "bg-cyan-50 text-cyan-700 ring-1 ring-inset ring-cyan-600/20",
  },
  GOVERNANCE_GAP: {
    label: "Governance Gap",
    style: "bg-amber-50 text-amber-700 ring-1 ring-inset ring-amber-600/20",
  },
  GENERAL_MSFT: {
    label: "Microsoft Stack",
    style: "bg-blue-50 text-blue-700 ring-1 ring-inset ring-blue-600/20",
  },
};

export function SignalBadge({ category }: { category: SignalCategory }) {
  const { label, style } = signalConfig[category];
  return (
    <span className={cn("inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium", style)}>
      {label}
    </span>
  );
}
