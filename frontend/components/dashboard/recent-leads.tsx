import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { StatusDot } from "@/components/ui/status-dot";
import { SignalBadge } from "@/components/leads/signal-badge";
import { formatDate } from "@/lib/utils";
import type { Lead } from "@/lib/types";

export function RecentLeads({ leads }: { leads: Lead[] }) {
  const recent = [...leads].sort(
    (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
  ).slice(0, 4);

  return (
    <div className="apple-card p-6">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold text-apple-ink">Recent Leads</h3>
        <Link
          href="/leads"
          className="text-xs font-medium text-apple-blue hover:text-apple-blue-hover flex items-center gap-1 transition-apple"
        >
          View all <ArrowRight className="h-3 w-3" />
        </Link>
      </div>
      <div className="space-y-3">
        {recent.map((lead) => (
          <Link
            key={lead.id}
            href={`/leads/${lead.id}`}
            className="flex items-start gap-3 p-3 rounded-xl hover:bg-apple-bg transition-apple group"
          >
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 mb-0.5">
                <p className="text-sm font-semibold text-apple-ink truncate">{lead.company_name}</p>
                <SignalBadge category={lead.signal_category} />
              </div>
              <p className="text-xs text-apple-subtext truncate">{lead.job_title}</p>
              <p className="text-xs text-apple-subtext/70 mt-0.5">{formatDate(lead.created_at)}</p>
            </div>
            <div className="flex items-center gap-2 flex-shrink-0">
              <StatusDot status={lead.status} />
              <ArrowRight className="h-3.5 w-3.5 text-apple-subtext opacity-0 group-hover:opacity-100 transition-apple" />
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
