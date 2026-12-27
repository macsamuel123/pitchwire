"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Inbox, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { HOT_CATEGORIES, REPLY_CATEGORIES, REPLY_CATEGORY_KEYS } from "@/lib/reply-categories";
import { cn, formatDate } from "@/lib/utils";
import type { Reply, ReplyCategory } from "@/lib/types";

/**
 * Replies read from the sending mailbox (M22-C6). Interested and referral replies come first.
 * Changing a category applies that category's actions (an unsubscribe suppresses the address).
 */
export function RepliesPanel() {
  const qc = useQueryClient();
  const { data: replies = [], isLoading } = useQuery({
    queryKey: ["replies"],
    queryFn: api.outreach.replies,
  });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["replies"] });
    qc.invalidateQueries({ queryKey: ["replies-unread"] });
    qc.invalidateQueries({ queryKey: ["followups"] });
    qc.invalidateQueries({ queryKey: ["sequence"] });
  };
  const poll = useMutation({ mutationFn: api.outreach.pollInbox, onSuccess: refresh });

  return (
    <div className="apple-card overflow-hidden" data-testid="replies-panel">
      <div className="px-6 py-4 border-b border-apple-divider/60 flex items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-apple-ink flex items-center gap-2">
            <Inbox className="h-4 w-4 text-apple-blue" /> Replies
          </h3>
          <p className="text-xs text-apple-subtext mt-0.5">
            Any reply stops that lead&apos;s follow-ups. Unsubscribes and bounces are suppressed automatically.
          </p>
        </div>
        <button
          onClick={() => poll.mutate()}
          disabled={poll.isPending}
          data-testid="poll-inbox"
          className="shrink-0 flex items-center gap-1.5 px-3 py-2 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input min-h-[44px] sm:min-h-0 disabled:opacity-50"
        >
          <RefreshCw className={cn("h-3.5 w-3.5", poll.isPending && "animate-spin")} />
          Check inbox
        </button>
      </div>
      {poll.data && (
        <p className="px-6 py-2 text-xs text-apple-subtext bg-apple-bg border-b border-apple-divider/60" data-testid="poll-result">
          {poll.data.configured === false ? (
            <>
              No mailbox is set up, so nothing was read.{" "}
              <Link href="/settings#connections" className="text-apple-blue font-medium">
                Add it in Settings → Connections
              </Link>
            </>
          ) : (
            <>
              {poll.data.fetched} new message{poll.data.fetched === 1 ? "" : "s"}, {poll.data.matched} matched to a lead
            </>
          )}
        </p>
      )}
      {isLoading ? (
        <div className="px-6 py-8 text-center text-sm text-apple-subtext">Loading…</div>
      ) : replies.length === 0 ? (
        <div className="px-6 py-8 text-center text-sm text-apple-subtext" data-testid="replies-empty">
          No replies yet.
        </div>
      ) : (
        <div className="divide-y divide-apple-divider/40">
          {replies.map((r) => (
            <ReplyRow key={r.id} reply={r} onChanged={refresh} />
          ))}
        </div>
      )}
    </div>
  );
}

function ReplyRow({ reply, onChanged }: { reply: Reply; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const hot = HOT_CATEGORIES.includes(reply.category);
  const unread = !reply.read_at;
  const style = REPLY_CATEGORIES[reply.category];

  const setCategory = useMutation({
    mutationFn: (category: ReplyCategory) => api.outreach.setReplyCategory(reply.id, category),
    onSuccess: onChanged,
  });
  const markRead = useMutation({
    mutationFn: () => api.outreach.markReplyRead(reply.id),
    onSuccess: onChanged,
  });

  const toggle = () => {
    setOpen((v) => !v);
    if (unread) markRead.mutate();
  };

  return (
    <div
      className={cn("px-6 py-4 space-y-2", hot && unread && "bg-apple-blue/[0.03]")}
      data-testid="reply-row"
      data-category={reply.category}
      data-unread={unread ? "true" : "false"}
    >
      <div className="flex flex-wrap items-center gap-2">
        {unread && <span className="h-2 w-2 rounded-full bg-apple-blue" aria-label="Unread" />}
        <Link href={`/leads/${reply.lead_id}`} className="text-sm font-semibold text-apple-ink hover:underline">
          {reply.company_name}
        </Link>
        <span className={cn("text-[10px] font-semibold px-2 py-0.5 rounded-full", style.className)} data-testid="reply-category">
          {style.label}
        </span>
        {reply.needs_review && (
          <span className="flex items-center gap-1 text-[10px] font-semibold text-apple-orange" data-testid="needs-review">
            <AlertCircle className="h-3 w-3" /> Check the category
          </span>
        )}
        <span className="text-[11px] text-apple-subtext ml-auto">{formatDate(reply.received_at)}</span>
      </div>
      <button onClick={toggle} className="block text-left w-full" data-testid="reply-toggle">
        <p className="text-xs text-apple-subtext break-all">{reply.from_email}</p>
        <p className={cn("text-xs text-apple-ink", !open && "line-clamp-2")}>
          {open ? <span className="whitespace-pre-wrap">{reply.body}</span> : reply.body}
        </p>
      </button>
      <div className="flex items-center gap-2">
        <label className="text-[11px] text-apple-subtext" htmlFor={`category-${reply.id}`}>
          Category
        </label>
        <select
          id={`category-${reply.id}`}
          value={reply.category}
          onChange={(e) => setCategory.mutate(e.target.value as ReplyCategory)}
          disabled={setCategory.isPending}
          data-testid="category-picker"
          className="text-xs border border-apple-divider rounded-lg px-2 py-1 bg-white min-h-[32px]"
        >
          {REPLY_CATEGORY_KEYS.map((key) => (
            <option key={key} value={key}>
              {REPLY_CATEGORIES[key].label}
            </option>
          ))}
        </select>
        <span className="text-[10px] text-apple-subtext">
          {reply.category_source === "rule" ? "by rule" : reply.category_source === "ai" ? "by AI" : "by you"}
        </span>
      </div>
      {setCategory.isError && (
        <p className="text-[11px] text-apple-red">{(setCategory.error as Error).message}</p>
      )}
    </div>
  );
}
