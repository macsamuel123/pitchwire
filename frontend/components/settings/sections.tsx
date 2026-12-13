"use client";

import { Globe, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import { useConfig } from "@/lib/use-config";

export function SettingsSection({ icon: Icon, title, color, children }: {
  icon: LucideIcon; title: string; color: string; children: React.ReactNode;
}) {
  return (
    <div className="apple-card overflow-hidden">
      <div className={`px-6 py-4 border-b border-apple-divider/60 flex items-center gap-2`}>
        <Icon className={`h-4 w-4 ${color}`} />
        <h3 className="text-sm font-semibold text-apple-ink">{title}</h3>
      </div>
      <div className="px-6 py-5 space-y-4">{children}</div>
    </div>
  );
}

export function SourcesSection() {
  const { data: config } = useConfig();
  return (
    <SettingsSection icon={Globe} title="Job Sources" color="text-apple-orange">
      <p className="text-xs text-apple-subtext -mt-1">
        A source runs when its API keys are set on the server. Add keys in the backend environment.
      </p>
      <div className="divide-y divide-apple-divider/50">
        {(config?.sources ?? []).map((source) => (
          <div key={source.key} className="flex items-center justify-between py-2.5" data-testid="source-row">
            <span className="text-sm text-apple-ink">{source.label}</span>
            <span
              className={cn(
                "text-[11px] font-medium px-2 py-0.5 rounded-full",
                source.configured
                  ? "bg-apple-green/10 text-apple-green"
                  : "bg-apple-bg text-apple-subtext border border-apple-divider",
              )}
            >
              {source.configured ? "configured" : "not configured"}
            </span>
          </div>
        ))}
      </div>
    </SettingsSection>
  );
}

