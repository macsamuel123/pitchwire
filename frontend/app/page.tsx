"use client";

import { Activity, Count } from "./insights";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, ListFilter, MessageSquareReply, Send, ShieldAlert } from "lucide-react";
import { StatCard } from "@/components/ui/stat-card";
import { PipelineFunnel } from "@/components/dashboard/pipeline-funnel";
import { SignalBreakdown } from "@/components/dashboard/signal-breakdown";
import { RecentLeads } from "@/components/dashboard/recent-leads";
import { ScoreCard } from "@/components/dashboard/score-card";
import { SystemStatus } from "@/components/dashboard/system-status";
import { FreshSignals } from "@/components/dashboard/fresh-signals";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";

function greeting(): string {
  const hour = new Date().getHours();
  return hour < 12 ? "Good morning." : hour < 18 ? "Good afternoon." : "Good evening.";
}

/** The Overview (M30): every number comes from the backend. */
export default function DashboardPage() {
  const [heading, setHeading] = useState("Overview");
  useEffect(() => setHeading(greeting()), []);
  const { data, isLoading, error } = useQuery({ queryKey: queryKeys.overview, queryFn: api.overview.get });
  const recent = useQuery({
    queryKey: [...queryKeys.leads.all, "recent"],
    queryFn: () => api.leads.list({ limit: 5 }),
  });
  const stats = data?.stats;
  const actions = [
    { href: "/leads", icon: ListFilter, label: "Drafts to review", count: data?.actions.drafts_to_review, color: "text-apple-orange", iconBg: "bg-apple-orange/10", cardHover: "hover:bg-apple-orange/5" },
    { href: "/outreach", icon: Send, label: "Follow-ups to approve", count: data?.actions.followups_due, color: "text-apple-blue", iconBg: "bg-apple-blue/10", cardHover: "hover:bg-apple-blue/5" },
    { href: "/outreach", icon: MessageSquareReply, label: "Replies to read", count: data?.actions.unread_replies, color: "text-apple-green", iconBg: "bg-apple-green/10", cardHover: "hover:bg-apple-green/5" },
    { href: "/noise-gate", icon: ShieldAlert, label: "Postings filtered", count: data?.actions.filtered, color: "text-apple-red", iconBg: "bg-apple-red/10", cardHover: "hover:bg-apple-red/5" },
  ];

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">Overview</p>
        <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">{heading}</h1>
        <p className="text-sm text-apple-subtext mt-1">{data ? data.actions.drafts_to_review + " drafts to review · " + data.actions.unread_replies + " unread replies" : "Your prospecting pipeline"}</p>
      </div>

      {error && (
        <div className="apple-card p-4 text-sm text-apple-red" data-testid="overview-error">
          Couldn&apos;t load the overview: {(error as Error).message}
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="quick-actions">
        {actions.map(({ href, icon: Icon, label, count, color, iconBg, cardHover }) => (
          <Link
            key={label}
            href={href}
            className={`apple-card p-4 flex items-center gap-3 transition-apple hover:shadow-apple-card-hover ${cardHover}`}
          >
            <div className={`h-9 w-9 rounded-xl ${iconBg} flex items-center justify-center flex-shrink-0`}>
              <Icon className={`h-4 w-4 ${color}`} />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-xs text-apple-subtext">{label}</p>
              <p className={`text-xl font-semibold tabular-nums ${color}`}>{isLoading ? "–" : <Count value={count ?? 0}/>}</p>
            </div>
            <ArrowRight className="h-4 w-4 text-apple-subtext/50 flex-shrink-0 hidden sm:block" />
          </Link>
        ))}
      </div>

      {stats && <Activity stats={stats}/>}
      <div className="grid grid-cols-3 sm:grid-cols-3 lg:grid-cols-5 gap-3" data-testid="overview-stats">
        <StatCard label="Total Leads" value={stats?.total ?? 0} />
        <StatCard label="Draft" value={stats?.draft ?? 0} color="orange" />
        <StatCard label="Approved" value={stats?.approved ?? 0} color="green" />
        <StatCard label="Rejected" value={stats?.rejected ?? 0} color="red" />
        <StatCard label="Sent" value={stats?.sent ?? 0} color="blue" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <div className="lg:col-span-3 space-y-4">
          <PipelineFunnel stats={stats} />
          <RecentLeads leads={recent.data?.items ?? []} />
        </div>
        <div className="lg:col-span-2 space-y-4">
          <FreshSignals />
          <SignalBreakdown signals={data?.signals ?? []} />
          <SystemStatus lines={data?.system ?? []} />
          <ScoreCard showTiers />
        </div>
      </div>
    </div>
  );
}
