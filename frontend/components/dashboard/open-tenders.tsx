"use client";

/** Public tenders still open for bids, soonest deadline first (M50). */
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ExternalLink, Landmark } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { closesIn, sourceLabel } from "@/components/signals/signal-kind";

export function OpenTenders() {
  const { data: tenders = [] } = useQuery({ queryKey: [...queryKeys.signals, "tenders"], queryFn: api.signals.tenders });
  if (tenders.length === 0) return null;
  return (
    <div className="apple-card p-5" data-testid="open-tenders">
      <div className="mb-3 flex items-center gap-2">
        <Landmark className="h-4 w-4 text-apple-blue" />
        <h3 className="text-sm font-semibold text-apple-ink">Open tenders</h3>
        <Link href="/signals" className="ml-auto text-xs font-medium text-apple-blue">
          Open feed
        </Link>
      </div>
      <ul className="space-y-3">
        {tenders.slice(0, 5).map((t) => (
          <li key={t.id} data-testid="open-tender">
            <p className="flex items-baseline gap-1.5 text-sm font-medium text-apple-ink">
              <span className="line-clamp-2">{t.headline}</span>
              {t.url && (
                <a href={t.url} target="_blank" rel="noopener noreferrer" aria-label="Open notice" className="text-apple-subtext hover:text-apple-blue">
                  <ExternalLink className="h-3 w-3" />
                </a>
              )}
            </p>
            <p className="mt-0.5 text-[11px] text-apple-subtext">
              {t.company_name} · {sourceLabel(t.source)}
              {t.deadline && (
                <span className="font-medium text-apple-blue"> · {closesIn(t.deadline)}</span>
              )}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}
