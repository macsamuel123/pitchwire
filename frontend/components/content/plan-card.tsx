"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, Check, PenLine, Save, X } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn, formatDate } from "@/lib/utils";
import type { ContentPost, ContentSlot } from "@/lib/types";

const SLOT_STATUS = {
  proposed: { label: "Needs approval", className: "text-apple-orange bg-apple-orange/10" },
  approved: { label: "Approved", className: "text-apple-green bg-apple-green/10" },
  written: { label: "Written", className: "text-apple-blue bg-apple-blue/10" },
  rejected: { label: "Rejected", className: "text-apple-subtext bg-apple-bg" },
} as const;

const SMALL_BTN =
  "flex items-center gap-1 px-3 py-1.5 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input disabled:opacity-40 min-h-[44px] sm:min-h-0";

/**
 * The content calendar (M27-C8): dates and headlines a person approves before anything is
 * written. Editing an approved slot sends it back for approval.
 */
export function PlanCard({ plan, onWritten }: { plan: ContentSlot[]; onWritten: (post: ContentPost) => void }) {
  const qc = useQueryClient();
  const done = () => qc.invalidateQueries({ queryKey: queryKeys.content });
  const propose = useMutation({ mutationFn: () => api.content.plan(4), onSuccess: done });

  return (
    <div className="apple-card overflow-hidden" data-testid="content-plan">
      <div className="px-5 py-3 border-b border-apple-divider/60 flex items-center gap-3">
        <CalendarDays className="h-4 w-4 text-apple-blue" />
        <div className="flex-1">
          <h3 className="text-sm font-semibold text-apple-ink">Calendar</h3>
          <p className="text-xs text-apple-subtext">
            Approve each date and headline. Only approved posts are written.
          </p>
        </div>
        <button
          onClick={() => propose.mutate()}
          disabled={propose.isPending}
          data-testid="plan-propose"
          className={SMALL_BTN}
        >
          {propose.isPending ? "Planning…" : "Plan next 4 posts"}
        </button>
      </div>
      {propose.error && <p className="px-5 pt-3 text-xs text-apple-red">{(propose.error as Error).message}</p>}
      {plan.length === 0 ? (
        <p className="px-5 py-4 text-sm text-apple-subtext">Nothing planned yet.</p>
      ) : (
        <ul>
          {plan.map((slot) => (
            <SlotRow key={slot.id} slot={slot} onChanged={done} onWritten={onWritten} />
          ))}
        </ul>
      )}
    </div>
  );
}

function SlotRow({
  slot,
  onChanged,
  onWritten,
}: {
  slot: ContentSlot;
  onChanged: () => void;
  onWritten: (post: ContentPost) => void;
}) {
  const [headline, setHeadline] = useState(slot.headline);
  const [angle, setAngle] = useState(slot.angle);
  const [dueOn, setDueOn] = useState(slot.due_on);
  useEffect(() => {
    setHeadline(slot.headline);
    setAngle(slot.angle);
    setDueOn(slot.due_on);
  }, [slot.headline, slot.angle, slot.due_on]);

  const editable = slot.status === "proposed" || slot.status === "approved";
  const dirty = headline !== slot.headline || angle !== slot.angle || dueOn !== slot.due_on;
  const save = useMutation({
    mutationFn: () => api.content.editSlot(slot.id, { headline, angle, due_on: dueOn }),
    onSuccess: onChanged,
  });
  const approve = useMutation({ mutationFn: () => api.content.approveSlot(slot.id), onSuccess: onChanged });
  const reject = useMutation({ mutationFn: () => api.content.rejectSlot(slot.id), onSuccess: onChanged });
  const write = useMutation({
    mutationKey: ["activity", "Writing post"], mutationFn: () => api.content.writeSlot(slot.id),
    onSuccess: (post) => {
      onChanged();
      onWritten(post);
    },
  });
  const error = (save.error ?? approve.error ?? reject.error ?? write.error) as Error | null;
  const style = SLOT_STATUS[slot.status];

  return (
    <li className="px-5 py-3 border-b border-apple-divider/40 space-y-2" data-testid="plan-slot" data-status={slot.status}>
      <div className="flex flex-wrap items-center gap-2">
        {editable ? (
          <input
            type="date"
            value={dueOn}
            onChange={(e) => setDueOn(e.target.value)}
            className="rounded-apple-input bg-apple-bg border border-apple-divider px-2 py-1 text-xs text-apple-ink"
            data-testid="slot-date"
          />
        ) : (
          <span className="text-xs text-apple-subtext">{formatDate(slot.due_on)}</span>
        )}
        <span className={cn("text-[10px] font-semibold px-2 py-0.5 rounded-full", style.className)}>{style.label}</span>
        <span className="text-xs text-apple-subtext truncate">Topic: {slot.topic}</span>
      </div>
      {editable ? (
        <>
          <input
            value={headline}
            onChange={(e) => setHeadline(e.target.value)}
            maxLength={120}
            className="w-full rounded-apple-input bg-apple-bg border border-apple-divider px-3 py-2 text-sm font-medium text-apple-ink"
            data-testid="slot-headline"
          />
          <input
            value={angle}
            onChange={(e) => setAngle(e.target.value)}
            className="w-full rounded-apple-input bg-apple-bg border border-apple-divider px-3 py-1.5 text-xs text-apple-subtext"
            data-testid="slot-angle"
          />
        </>
      ) : (
        <p className="text-sm font-medium text-apple-ink">{slot.headline}</p>
      )}
      {error && <p className="text-xs text-apple-red">{error.message}</p>}
      {editable && (
        <div className="flex flex-wrap gap-2">
          {dirty && (
            <button onClick={() => save.mutate()} disabled={save.isPending} className={SMALL_BTN} data-testid="slot-save">
              <Save className="h-3 w-3" /> Save
            </button>
          )}
          {slot.status === "proposed" && !dirty && (
            <>
              <button onClick={() => approve.mutate()} disabled={approve.isPending} className={SMALL_BTN} data-testid="slot-approve">
                <Check className="h-3 w-3 text-apple-green" /> Approve
              </button>
              <button onClick={() => reject.mutate()} disabled={reject.isPending} className={SMALL_BTN} data-testid="slot-reject">
                <X className="h-3 w-3" /> Reject
              </button>
            </>
          )}
          {slot.status === "approved" && !dirty && (
            <button onClick={() => write.mutate()} disabled={write.isPending} className={SMALL_BTN} data-testid="slot-write">
              <PenLine className="h-3 w-3 text-apple-blue" /> {write.isPending ? "Writing…" : "Write now"}
            </button>
          )}
        </div>
      )}
    </li>
  );
}
