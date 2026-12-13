import Link from "next/link";
import { ArrowRight, ListFilter, Send, ShieldAlert } from "lucide-react";
import { StatCard } from "@/components/ui/stat-card";
import { PipelineFunnel } from "@/components/dashboard/pipeline-funnel";
import { SignalBreakdown } from "@/components/dashboard/signal-breakdown";
import { RecentLeads } from "@/components/dashboard/recent-leads";
import { MOCK_LEADS, MOCK_STATS } from "@/lib/mocks/data";

const QUICK_ACTIONS = [
  {
    href: "/leads",
    icon: ListFilter,
    label: "Review Draft Pitches",
    count: 3,
    color: "text-apple-orange",
    iconBg: "bg-apple-orange/10",
    cardHover: "hover:bg-apple-orange/5",
  },
  {
    href: "/outreach",
    icon: Send,
    label: "Outreach Pending",
    count: 1,
    color: "text-apple-blue",
    iconBg: "bg-apple-blue/10",
    cardHover: "hover:bg-apple-blue/5",
  },
  {
    href: "/noise-gate",
    icon: ShieldAlert,
    label: "Leads Filtered",
    count: 2,
    color: "text-apple-red",
    iconBg: "bg-apple-red/10",
    cardHover: "hover:bg-apple-red/5",
  },
];

export default function DashboardPage() {
  return (
    <div className="space-y-8">
      {/* Page header */}
      <div>
        <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">Overview</p>
        <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">Good morning.</h1>
        <p className="text-sm text-apple-subtext mt-1">
          Here&apos;s the state of your Microsoft Data prospecting pipeline.
        </p>
      </div>

      {/* Quick actions */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        {QUICK_ACTIONS.map(({ href, icon: Icon, label, count, color, iconBg, cardHover }) => (
          <Link
            key={href}
            href={href}
            className={`apple-card p-4 flex items-center gap-3 transition-apple hover:shadow-apple-card-hover ${cardHover}`}
          >
            <div className={`h-9 w-9 rounded-xl ${iconBg} flex items-center justify-center flex-shrink-0`}>
              <Icon className={`h-4 w-4 ${color}`} />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-xs text-apple-subtext">{label}</p>
              <p className={`text-xl font-semibold tabular-nums ${color}`}>{count}</p>
            </div>
            <ArrowRight className="h-4 w-4 text-apple-subtext/50 flex-shrink-0" />
          </Link>
        ))}
      </div>

      {/* Stats row */}
      <div className="grid grid-cols-3 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <StatCard label="Total Leads" value={MOCK_STATS.total} />
        <StatCard label="Draft" value={MOCK_STATS.draft} color="orange" />
        <StatCard label="Approved" value={MOCK_STATS.approved} color="green" />
        <StatCard label="Rejected" value={MOCK_STATS.rejected} color="red" />
        <StatCard label="Filtered" value={MOCK_STATS.filtered} />
        <StatCard label="Sent" value={MOCK_STATS.sent} color="blue" />
      </div>

      {/* Main content grid */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <div className="lg:col-span-3 space-y-4">
          <PipelineFunnel stats={MOCK_STATS} />
          <RecentLeads leads={MOCK_LEADS} />
        </div>
        <div className="lg:col-span-2 space-y-4">
          <SignalBreakdown leads={MOCK_LEADS} />

          {/* System status */}
          <div className="apple-card p-5 space-y-3">
            <h3 className="text-sm font-semibold text-apple-ink">System Status</h3>
            {[
              { label: "Scraper",      status: "Idle",     dot: "bg-apple-subtext/40" },
              { label: "Noise Gate",   status: "Active",   dot: "bg-apple-green animate-pulse" },
              { label: "Pitch Engine", status: "Stubbed",  dot: "bg-apple-orange" },
              { label: "Outreach API", status: "Not configured", dot: "bg-apple-red/60" },
            ].map(({ label, status, dot }) => (
              <div key={label} className="flex items-center justify-between">
                <span className="text-xs text-apple-subtext">{label}</span>
                <div className="flex items-center gap-1.5">
                  <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
                  <span className="text-xs font-medium text-apple-ink">{status}</span>
                </div>
              </div>
            ))}
          </div>

          {/* Phase roadmap */}
          <div className="apple-card p-5">
            <h3 className="text-sm font-semibold text-apple-ink mb-3">Build Roadmap</h3>
            <div className="space-y-2">
              {[
                { phase: "1", label: "UI Shell",    done: true  },
                { phase: "2", label: "Scraper",     done: false },
                { phase: "3", label: "Noise Gate",  done: false },
                { phase: "4", label: "Pitch Gen",   done: false },
                { phase: "5", label: "Send Pitch",  done: false },
              ].map(({ phase, label, done }) => (
                <div key={phase} className="flex items-center gap-2.5">
                  <div className={`h-5 w-5 rounded-full flex items-center justify-center text-[10px] font-bold flex-shrink-0 ${done ? "bg-apple-green text-white" : "bg-apple-bg text-apple-subtext border border-apple-divider"}`}>
                    {done ? "✓" : phase}
                  </div>
                  <span className={`text-xs ${done ? "text-apple-ink font-medium" : "text-apple-subtext"}`}>
                    Phase {phase}: {label}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
