"use client";

import { useQuery } from "@tanstack/react-query";
import { Send, Eye, Clock, CheckCircle } from "lucide-react";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { OutreachWithLead } from "@/lib/types";
import { FollowupQueue } from "@/components/outreach/followup-queue";
import { RepliesPanel } from "@/components/outreach/replies-panel";
import { ConversationsInbox } from "@/components/outreach/conversations-inbox";

export default function OutreachPage() {
  const { data: outreach = [], isLoading } = useQuery({
    queryKey: ["outreach"],
    queryFn: api.outreach.list,
  });

  const { data: capabilities = [] } = useQuery({
    queryKey: ["capabilities"],
    queryFn: api.capabilities.list,
  });

  const sent = outreach.filter((o) => o.sent_at);
  const pending = outreach.filter((o) => !o.sent_at);
  const opened = outreach.filter((o) => o.opened);

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">Intelligence</p>
        <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">Outreach</h1>
        <p className="mt-1 text-sm text-apple-subtext">Your live conversations, with a drafted reply waiting on each warm one.</p>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {[
          { label: "Total Drafted", value: outreach.length, icon: Send,        color: "text-apple-ink"    },
          { label: "Sent",          value: sent.length,     icon: CheckCircle,  color: "text-apple-blue"   },
          { label: "Opened",        value: opened.length,   icon: Eye,          color: "text-apple-green"  },
          { label: "Pending Send",  value: pending.length,  icon: Clock,        color: "text-apple-orange" },
        ].map(({ label, value, icon: Icon, color }) => (
          <div key={label} className="apple-card px-4 py-4 flex items-center gap-3">
            <Icon className={`h-5 w-5 ${color} flex-shrink-0`} />
            <div>
              <p className={`text-2xl font-semibold tabular-nums ${color}`}>{value}</p>
              <p className="text-xs text-apple-subtext font-medium">{label}</p>
            </div>
          </div>
        ))}
      </div>

      <ConversationsInbox />

      <RepliesPanel />

      <FollowupQueue />

      <div className="apple-card overflow-hidden">
        <div className="px-6 py-4 border-b border-apple-divider/60">
          <h3 className="text-sm font-semibold text-apple-ink">All Outreach</h3>
        </div>

        {isLoading ? (
          <div className="px-6 py-10 text-center text-sm text-apple-subtext">Loading…</div>
        ) : outreach.length === 0 ? (
          <div className="px-6 py-10 text-center">
            <p className="text-sm text-apple-subtext">No pitches sent yet.</p>
            <p className="text-xs text-apple-subtext/60 mt-1">Approve a lead and send its pitch to see it here.</p>
          </div>
        ) : (
          <div className="divide-y divide-apple-divider/40">
            {outreach.map((item: OutreachWithLead) => {
              const matchedCaps = capabilities.filter((c) =>
                item.matched_capability_ids.includes(c.id)
              );
              return (
                <div key={item.id} className="px-6 py-5 hover:bg-apple-bg/50 transition-apple">
                  <div className="flex items-start justify-between gap-4">
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 mb-1">
                        <p className="text-sm font-semibold text-apple-ink">{item.company_name ?? "—"}</p>
                        {item.opened ? (
                          <span className="flex items-center gap-1 text-[10px] font-semibold text-apple-green bg-apple-green/10 px-2 py-0.5 rounded-full">
                            <Eye className="h-2.5 w-2.5" /> Opened
                          </span>
                        ) : item.sent_at ? (
                          <span className="flex items-center gap-1 text-[10px] font-semibold text-apple-blue bg-apple-blue/10 px-2 py-0.5 rounded-full">
                            <Send className="h-2.5 w-2.5" /> Sent
                          </span>
                        ) : (
                          <span className="flex items-center gap-1 text-[10px] font-semibold text-apple-orange bg-apple-orange/10 px-2 py-0.5 rounded-full">
                            <Clock className="h-2.5 w-2.5" /> Pending
                          </span>
                        )}
                      </div>

                      {item.contact_title && (
                        <p className="text-xs text-apple-subtext mb-2">{item.contact_title}</p>
                      )}

                      <p className="text-xs text-apple-subtext/80 leading-relaxed line-clamp-2 italic border-l-2 border-apple-divider pl-3">
                        &ldquo;{item.draft_text}&rdquo;
                      </p>

                      {matchedCaps.length > 0 && (
                        <div className="flex items-center gap-2 mt-2">
                          <span className="text-[10px] text-apple-subtext">Used:</span>
                          {matchedCaps.map((cap) => (
                            <span key={cap.id} className="text-[10px] bg-apple-blue/10 text-apple-blue px-2 py-0.5 rounded-full font-medium">
                              {cap.asset_name}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-col items-end gap-1 text-right flex-shrink-0">
                      {item.sent_at && (
                        <p className="text-xs text-apple-subtext">Sent {formatDate(item.sent_at)}</p>
                      )}
                      {item.opened_at && (
                        <p className="text-[10px] text-apple-green">Opened {formatDate(item.opened_at)}</p>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {sent.length > 0 && (
        <div className="apple-card p-5 flex items-center justify-between">
          <div>
            <p className="text-sm font-semibold text-apple-ink">Open Rate</p>
            <p className="text-xs text-apple-subtext mt-0.5">Based on {sent.length} sent pitch{sent.length !== 1 ? "es" : ""}</p>
          </div>
          <div className="text-right">
            <p className="text-3xl font-semibold text-apple-green tabular-nums">
              {Math.round((opened.length / sent.length) * 100)}%
            </p>
            <p className="text-xs text-apple-subtext">{opened.length} of {sent.length} opened</p>
          </div>
          <div className="w-32 bg-apple-bg rounded-full h-2">
            <div
              className="bg-apple-green h-2 rounded-full transition-all duration-500"
              style={{ width: `${(opened.length / sent.length) * 100}%` }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
