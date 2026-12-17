"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle, Circle, Clock, PenLine, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { SequenceStepStatus } from "@/lib/types";

const STATUS = {
  sent: { label: "Sent", icon: CheckCircle, className: "text-apple-green" },
  approved: { label: "Approved", icon: CheckCircle, className: "text-apple-blue" },
  drafted: { label: "Draft waiting for approval", icon: PenLine, className: "text-apple-orange" },
  scheduled: { label: "Scheduled", icon: Clock, className: "text-apple-subtext" },
  cancelled: { label: "Cancelled", icon: XCircle, className: "text-apple-subtext" },
} satisfies Record<SequenceStepStatus, unknown>;

const STOP_REASONS: Record<string, string> = {
  replied: "they replied",
  suppressed: "the address unsubscribed or is suppressed",
  bounced: "an email bounced",
  stopped_by_operator: "you stopped it",
  completed: "every step was sent",
};

/** The first email and each follow-up of a SENT lead, with a Stop button (M21-C7). */
export function SequenceTimeline({ leadId }: { leadId: number }) {
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["sequence", leadId],
    queryFn: () => api.leads.sequence(leadId),
  });
  const stop = useMutation({
    mutationFn: () => api.leads.stopSequence(leadId),
    onSuccess: (timeline) => {
      qc.setQueryData(["sequence", leadId], timeline);
      qc.invalidateQueries({ queryKey: ["followups"] });
    },
  });
  if (!data) return null;
  const open = !data.stopped_reason && data.steps.some((s) => s.status !== "sent" && s.status !== "cancelled");

  return (
    <div className="apple-card p-5 space-y-3" data-testid="sequence-timeline">
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest">Sequence</p>
        {open && (
          <button
            onClick={() => stop.mutate()}
            disabled={stop.isPending}
            data-testid="timeline-stop"
            className="text-[11px] font-medium text-apple-red hover:underline min-h-[32px]"
          >
            Stop sequence
          </button>
        )}
      </div>
      {data.stopped_reason && (
        <p className="text-xs text-apple-ink bg-apple-bg rounded-xl px-3 py-2" data-testid="sequence-stopped">
          Stopped: {STOP_REASONS[data.stopped_reason] ?? data.stopped_reason}
          {data.stopped_at ? ` · ${formatDate(data.stopped_at)}` : ""}
        </p>
      )}
      <ol className="space-y-2.5">
        {data.steps.map((s) => {
          const style = STATUS[s.status];
          const Icon = s.status === "scheduled" && !s.due_at ? Circle : style.icon;
          return (
            <li key={s.step} className="flex items-start gap-2.5" data-testid="sequence-step" data-status={s.status}>
              <Icon className={`h-4 w-4 mt-0.5 shrink-0 ${style.className}`} />
              <div className="min-w-0">
                <p className="text-xs font-medium text-apple-ink">
                  {s.step === 0 ? "First email" : `Follow-up ${s.step}`}
                  <span className={`ml-2 font-normal ${style.className}`}>{style.label}</span>
                </p>
                <p className="text-[11px] text-apple-subtext">
                  {s.sent_at ? formatDate(s.sent_at) : s.due_at ? `due ${formatDate(s.due_at)}` : ""}
                </p>
              </div>
            </li>
          );
        })}
      </ol>
    </div>
  );
}
