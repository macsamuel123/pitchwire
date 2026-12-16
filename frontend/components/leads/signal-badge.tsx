"use client";

import { cn } from "@/lib/utils";
import { signalColor } from "@/lib/signal-colors";
import { resolveSignal, useConfig } from "@/lib/use-config";
import type { SignalCategory } from "@/lib/types";

export function SignalBadge({ category }: { category: SignalCategory | null }) {
  const { data: config } = useConfig();
  const { label, color } = resolveSignal(config, category);
  return (
    <span
      data-testid="signal-badge"
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium",
        signalColor(color).badge,
      )}
    >
      {label}
    </span>
  );
}
