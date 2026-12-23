"use client";

/**
 * The security screen (M55): text from outside (postings, replies, news, web pages, engager
 * lists) that looked like a prompt-injection attempt was held before it reached a model. A
 * person lets it through or keeps it out; nothing is dropped without being shown here.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ShieldAlert, ShieldCheck, X } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";
import type { GuardEvent } from "@/lib/types";

const STATUS: Record<GuardEvent["status"], { label: string; className: string }> = {
  held: { label: "Waiting for you", className: "bg-apple-orange/10 text-apple-orange" },
  allowed: { label: "Let through", className: "bg-apple-green/10 text-apple-green" },
  blocked: { label: "Kept out", className: "bg-apple-bg text-apple-subtext" },
};

function Item({ event }: { event: GuardEvent }) {
  const qc = useQueryClient();
  const done = () => qc.invalidateQueries({ queryKey: queryKeys.guard });
  const allow = useMutation({ mutationFn: () => api.guard.allow(event.id), onSuccess: done });
  const block = useMutation({ mutationFn: () => api.guard.block(event.id), onSuccess: done });
  const status = STATUS[event.status];
  return (
    <li className="px-6 py-4" data-testid="guard-item" data-status={event.status}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm font-medium text-apple-ink">{event.feature}</span>
        <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-medium", status.className)}>{status.label}</span>
        <span className="ml-auto text-[11px] text-apple-subtext">
          {new Date(event.created_at).toLocaleString()}
          {event.hits > 1 && ` · held ${event.hits} times`}
        </span>
      </div>
      <p className="mt-1 text-xs text-apple-ink" data-testid="guard-reasons">
        {event.reasons.join(" · ")}
      </p>
      <p className="mt-1 rounded-apple-input bg-apple-bg px-3 py-2 font-mono text-[11px] text-apple-subtext">{event.excerpt}</p>
      {event.status === "held" && (
        <div className="mt-2 flex gap-2">
          <button
            type="button"
            onClick={() => block.mutate()}
            disabled={block.isPending}
            data-testid="guard-block"
            className="flex items-center gap-1 rounded-apple-pill bg-apple-ink px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            <X className="h-3 w-3" /> Keep it out
          </button>
          <button
            type="button"
            onClick={() => allow.mutate()}
            disabled={allow.isPending}
            data-testid="guard-allow"
            className="flex items-center gap-1 rounded-apple-pill border border-apple-divider px-3 py-1.5 text-xs font-medium text-apple-ink disabled:opacity-50"
          >
            <Check className="h-3 w-3" /> It&apos;s fine, let it through
          </button>
        </div>
      )}
    </li>
  );
}

export function SecurityScreen() {
  const { data: events = [], isLoading } = useQuery({ queryKey: queryKeys.guard, queryFn: () => api.guard.list() });
  const held = events.filter((e) => e.status === "held").length;
  return (
    <div className="apple-card overflow-hidden" data-testid="security-screen">
      <div className="flex items-center gap-2 border-b border-apple-divider/60 px-6 py-4">
        {held ? <ShieldAlert className="h-4 w-4 text-apple-orange" /> : <ShieldCheck className="h-4 w-4 text-apple-green" />}
        <h3 className="text-sm font-semibold text-apple-ink">Security screen</h3>
        <span className="ml-auto text-xs text-apple-subtext" data-testid="guard-summary">
          {held ? `${held} waiting for you` : "Nothing waiting"}
        </span>
      </div>
      <p className="px-6 pt-3 text-xs text-apple-subtext">
        Text from outside (job posts, replies, news, web pages, engager lists) that looked like an attempt to give the
        AI new instructions is held here before any model sees it. Letting it through applies to that exact text only.
      </p>
      {isLoading ? (
        <p className="px-6 py-6 text-sm text-apple-subtext">Loading…</p>
      ) : events.length === 0 ? (
        <p className="px-6 py-6 text-sm text-apple-subtext">Nothing has been held.</p>
      ) : (
        <ul className="divide-y divide-apple-divider/40">
          {events.map((e) => (
            <Item key={e.id} event={e} />
          ))}
        </ul>
      )}
    </div>
  );
}
