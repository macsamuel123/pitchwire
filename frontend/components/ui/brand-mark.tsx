"use client";

import { accentHex } from "@/lib/signal-colors";
import { cn } from "@/lib/utils";

/** The brand's logo, or its initial on the accent colour when there is no logo (M32, M34). */
export function BrandMark({ appName, logoUrl, accent, size = "md", className }: {
  appName: string; logoUrl: string; accent: string; size?: "sm" | "md" | "lg"; className?: string;
}) {
  const box = { sm: "h-7 w-7 text-xs", md: "h-8 w-8 text-sm", lg: "h-12 w-12 text-lg" }[size];
  if (logoUrl) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={logoUrl} alt="" className={cn(box, "rounded-lg object-contain flex-shrink-0", className)} data-testid="brand-logo" />;
  }
  return (
    <span
      className={cn(box, "flex flex-shrink-0 items-center justify-center rounded-lg font-semibold text-white", className)}
      style={{ backgroundColor: accentHex(accent) }}
      data-testid="brand-initial"
    >
      {(appName.trim()[0] ?? "?").toUpperCase()}
    </span>
  );
}
