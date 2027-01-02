"use client";

import { leadSourceLabel } from "@/components/signals/signal-kind";
import { motion } from "framer-motion";
import { Check, X, ExternalLink, ChevronDown, UserSearch, Mail, Briefcase, Send, Ban } from "lucide-react";
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { cn, formatDate } from "@/lib/utils";
import { AppleButton } from "@/components/ui/apple-button";
import { StatusDot } from "@/components/ui/status-dot";
import { SignalBadge } from "@/components/leads/signal-badge";
import { WarmthChip } from "@/components/signals/warmth-chip";
import { api } from "@/lib/api";
import { useConfig } from "@/lib/use-config";
import type { Lead } from "@/lib/types";

interface LeadCardProps {
  lead: Lead;
  onApprove: (id: number) => void;
  onReject: (id: number) => void;
  isLoading?: boolean;
}

export function LeadCard({ lead, onApprove, onReject, isLoading }: LeadCardProps) {
  const [sendEmail, setSendEmail] = useState(lead.contact_email ?? "");
  const [sendSubject, setSendSubject] = useState(`Quick idea for ${lead.company_name}`);
  const qc = useQueryClient();
  const { data: config } = useConfig();
  const isTerminal = lead.status === "APPROVED" || lead.status === "REJECTED" || lead.status === "SENT";

  const contact = lead.contact_name
    ? { name: lead.contact_name, title: lead.contact_title, email: lead.contact_email, source: "cached" }
    : null;

  const enrichMutation = useMutation({
    mutationFn: () => api.contacts.enrich(lead.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["leads"] });
      qc.invalidateQueries({ queryKey: ["leads", lead.id] });
    },
  });

  const sendMutation = useMutation({
    mutationFn: () => api.outreach.sendPitch(lead.id, sendEmail, sendSubject),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["leads"] }),
  });

  const blacklistMutation = useMutation({
    mutationFn: () => api.blacklist.add(lead.company_name).then(() => api.leads.reject(lead.id, "Blacklisted")),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["leads"] }),
  });

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, x: lead.status === "APPROVED" ? 60 : -60 }}
      transition={{ duration: 0.28, ease: [0.25, 0.46, 0.45, 0.94] }}
      className={cn(
        "apple-card p-4 sm:p-6 transition-apple",
        !isTerminal && "hover:shadow-[0_4px_20px_rgba(0,0,0,0.08),0_0_0_1px_rgba(0,0,0,0.04)]",
        lead.status === "APPROVED" && "ring-1 ring-apple-green/30",
        lead.status === "REJECTED" && "opacity-50"
      )}
    >
      {/* Top row: status + signal + date */}
      <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
        <div className="flex items-center gap-3 flex-wrap">
          <StatusDot status={lead.status} />
          <SignalBadge category={lead.signal_category} />
          {typeof lead.warmth === "number" && (
            <WarmthChip warmth={lead.warmth} signals={lead.signal_count} />
          )}
          {lead.engagement && (
            <span
              data-testid="engagement-chip"
              className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-apple-blue/10 text-apple-blue"
            >
              {lead.engagement === "contract" ? "Contract" : "Outreach"}
            </span>
          )}
          {lead.source && (
            <span className="text-xs text-apple-subtext">via {leadSourceLabel(lead.source)}</span>
          )}
        </div>
        <span className="text-xs text-apple-subtext tabular-nums">
          {formatDate(lead.created_at)}
        </span>
      </div>

      {/* Company + Job Title */}
      <div className="mb-4">
        <div className="flex items-start gap-2">
          <Link
            href={`/leads/${lead.id}`}
            className="text-[17px] font-semibold text-apple-ink leading-snug hover:text-apple-blue transition-apple"
          >
            {lead.company_name}
          </Link>
          {lead.job_url && (
            <a
              href={lead.job_url}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-0.5 text-apple-subtext hover:text-apple-blue transition-apple flex-shrink-0"
              title="View job posting"
            >
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
        <p className="text-sm text-apple-subtext mt-0.5">{lead.job_title}</p>
      </div>

      {/* Tech stack tags */}
      {lead.tech_stack.length > 0 && (
        <div className="flex flex-wrap gap-1.5 mb-4">
          {lead.tech_stack.map((tech) => (
            <span
              key={tech}
              className="inline-flex items-center rounded-full bg-[#F5F5F7] px-3 py-1 text-xs font-medium text-apple-ink ring-1 ring-inset ring-[#E8E8ED]"
            >
              {tech}
            </span>
          ))}
        </div>
      )}

      {/* Pain point — collapsed by default */}
      {lead.pain_point_summary && (
        <details className="mb-4 group">
          <summary className="text-xs text-apple-subtext hover:text-apple-ink cursor-pointer select-none list-none flex items-center gap-1 transition-apple w-fit">
            <ChevronDown className="h-3 w-3 transition-transform group-open:rotate-180" />
            Pain point detected
          </summary>
          <p className="text-sm text-apple-subtext leading-relaxed pl-4 mt-2 border-l-2 border-[#E8E8ED]">
            {lead.pain_point_summary}
          </p>
        </details>
      )}

      {/* Contact (only if found) */}
      {contact && (
        <div className="mb-4 pt-3 border-t border-[#E8E8ED]">
          <div className="flex items-start gap-3">
            <div className="h-8 w-8 rounded-full bg-apple-blue/10 flex items-center justify-center flex-shrink-0">
              <UserSearch className="h-4 w-4 text-apple-blue" />
            </div>
            <div className="flex-1 min-w-0">
              {contact.name && <p className="text-sm font-medium text-apple-ink">{contact.name}</p>}
              {contact.title && (
                <div className="flex items-center gap-1 text-xs text-apple-subtext mt-0.5">
                  <Briefcase className="h-3 w-3" /> {contact.title}
                </div>
              )}
              {contact.email && (
                <div className="flex items-center gap-1 mt-1">
                  <Mail className="h-3 w-3 text-apple-blue" />
                  <a href={`mailto:${contact.email}`} className="text-xs text-apple-blue hover:underline truncate">
                    {contact.email}
                  </a>
                </div>
              )}
              {!contact.email && contact.source === "linkedin_search" && (
                <p className="text-xs text-apple-subtext mt-1">No email — view profile on lead detail page</p>
              )}
            </div>
            <span className="text-[10px] font-medium text-apple-green bg-apple-green/10 px-2 py-0.5 rounded-full flex-shrink-0 capitalize self-start">
              via {contact.source === "linkedin_search" ? "LinkedIn" : contact.source}
            </span>
          </div>
        </div>
      )}

      {/* Find decision maker / Find email — hide only when we already have an email */}
      {(!contact || !contact.email) && !isTerminal && (
        <div className="mb-4 pt-3 border-t border-[#E8E8ED]">
          {enrichMutation.isPending ? (
            <div className="flex items-center gap-2 text-xs text-apple-subtext">
              <div className="h-3.5 w-3.5 border border-apple-blue border-t-transparent rounded-full animate-spin flex-shrink-0" />
              {contact ? "Finding email..." : "Searching for decision maker..."}
            </div>
          ) : (
            <button
              onClick={() => enrichMutation.mutate()}
              className="flex items-center gap-1.5 text-xs text-apple-subtext hover:text-apple-ink transition-apple"
            >
              <UserSearch className="h-3.5 w-3.5" />
              {contact ? "Find email" : "Find decision maker"}
            </button>
          )}
        </div>
      )}

      <section className="mb-5 rounded-2xl bg-apple-bg p-4">
        <h3 className="mb-2 text-sm font-semibold">Drafted pitch</h3>
        <p className="whitespace-pre-wrap break-words text-sm leading-relaxed">
          {lead.draft_pitch_text || "No pitch yet. Open the lead to generate one."}
        </p>
        <Link className="mt-3 inline-block text-sm font-medium text-apple-blue" href={`/leads/${lead.id}`}>
          Edit pitch and review compliance →
        </Link>
      </section>

      {/* Action row */}
      {!isTerminal && (
        <div className="sticky bottom-0 bg-white py-3 flex items-center justify-end sm:justify-between flex-wrap gap-3 border-t border-[#E8E8ED]">
          <Link
            href={`/leads/${lead.id}`}
            className="hidden sm:block text-xs text-apple-subtext hover:text-apple-blue transition-apple"
          >
            View details →
          </Link>
          <div className="flex items-center gap-2">
            <button
              onClick={() => blacklistMutation.mutate()}
              disabled={blacklistMutation.isPending || isLoading}
              title={`Blacklist ${lead.company_name}`}
              className="flex items-center justify-center h-8 w-8 rounded-lg border border-[#E8E8ED] bg-white text-apple-subtext hover:text-apple-red hover:border-apple-red/40 transition-apple disabled:opacity-40 min-h-[40px] min-w-[40px] sm:min-h-0 sm:min-w-0"
            >
              <Ban className="h-3.5 w-3.5" />
            </button>
            <AppleButton variant="danger" size="sm" onClick={() => onReject(lead.id)} disabled={isLoading} className="min-h-[40px] sm:min-h-0">
              <X className="h-3.5 w-3.5" /> Reject
            </AppleButton>
            <AppleButton variant="primary" size="sm" onClick={() => onApprove(lead.id)} disabled={isLoading} className="min-h-[40px] sm:min-h-0">
              <Check className="h-3.5 w-3.5" /> Approve
            </AppleButton>
          </div>
        </div>
      )}

      {/* Approved: send form */}
      {lead.status === "APPROVED" && (
        <div className="pt-3 border-t border-apple-green/20 space-y-2">
          <p className="text-xs font-medium text-apple-green flex items-center gap-1.5">
            <Check className="h-3.5 w-3.5" /> Approved — send the pitch
          </p>
          <input
            value={sendEmail}
            onChange={(e) => setSendEmail(e.target.value)}
            placeholder="Recipient email"
            className="w-full px-3 py-1.5 rounded-apple-input bg-[#F5F5F7] border border-[#E8E8ED] text-xs text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue transition-apple"
          />
          <input
            value={sendSubject}
            onChange={(e) => setSendSubject(e.target.value)}
            placeholder="Subject line"
            className="w-full px-3 py-1.5 rounded-apple-input bg-[#F5F5F7] border border-[#E8E8ED] text-xs text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue transition-apple"
          />
          <button
            onClick={() => sendMutation.mutate()}
            disabled={!sendEmail.trim() || !sendSubject.trim() || sendMutation.isPending}
            className="flex items-center gap-1.5 px-4 py-1.5 bg-apple-green text-white text-xs font-medium rounded-apple-input hover:bg-green-600 transition-colors disabled:opacity-50"
          >
            <Send className="h-3 w-3" />
            {sendMutation.isPending ? "Sending..." : `Send from ${config?.company.sender_email ?? "…"}`}
          </button>
          {sendMutation.isError && (
            <p className="text-xs text-apple-red">{(sendMutation.error as Error)?.message}</p>
          )}
        </div>
      )}

      {lead.status === "SENT" && (
        <div className="flex items-center gap-2 pt-2 border-t border-apple-blue/20">
          <Send className="h-3.5 w-3.5 text-apple-blue" />
          <span className="text-xs font-medium text-apple-blue">Pitch sent</span>
        </div>
      )}

      {lead.status === "REJECTED" && (
        <div className="flex items-center gap-2 pt-2 border-t border-[#E8E8ED]">
          <X className="h-3.5 w-3.5 text-apple-subtext" />
          <span className="text-xs text-apple-subtext">
            {lead.rejection_reason ?? "Lead rejected"}
          </span>
        </div>
      )}
    </motion.div>
  );
}
