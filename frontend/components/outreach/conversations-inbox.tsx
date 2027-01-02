"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquare } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn, formatDate } from "@/lib/utils";
import type { Conversation, ConversationStage } from "@/lib/types";

const STAGES: { key: ConversationStage; label: string; style: string }[] = [
  { key: "sent", label: "Sent", style: "bg-apple-bg text-apple-subtext border border-apple-divider" },
  { key: "replied", label: "Replied", style: "bg-apple-blue/10 text-apple-blue" },
  { key: "in_conversation", label: "In conversation", style: "bg-apple-blue/10 text-apple-blue" },
  { key: "meeting_booked", label: "Meeting booked", style: "bg-apple-green/10 text-apple-green" },
  { key: "won", label: "Won", style: "bg-apple-green/15 text-apple-green" },
  { key: "lost", label: "Lost", style: "bg-apple-red/10 text-apple-red" },
  { key: "no_reply", label: "No reply", style: "bg-apple-bg text-apple-subtext border border-apple-divider" },
];
const STAGE = Object.fromEntries(STAGES.map((s) => [s.key, s]));
const ACTIVE: ConversationStage[] = ["sent", "replied", "in_conversation", "meeting_booked"];

function StageBadge({ stage }: { stage: ConversationStage }) {
  const s = STAGE[stage];
  return (
    <span className={cn("text-[11px] font-medium px-2 py-0.5 rounded-full", s.style)} data-stage={stage}>
      {s.label}
    </span>
  );
}

/** The Outreach inbox (M61): live conversations after a send, with a drafted reply to approve. */
export function ConversationsInbox() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState<"active" | "all">("active");
  const [edits, edit] = useState<Record<number, string>>({});
  const [term, search] = useState("");
  const [draftsOnly, toggle] = useState(false);
  const [openId, setOpenId] = useState<number | null>(null);

  const { data: conversations = [], isLoading } = useQuery({
    queryKey: queryKeys.conversations.all,
    queryFn: api.conversations.list,
  });

  const shown = conversations.filter(c =>
    (filter === "all" || ACTIVE.includes(c.stage)) && (!draftsOnly || c.draft_reply) &&
    [c.company_name, c.contact_name, c.contact_email, c.last_message_snippet].some(value =>
      value?.toLowerCase().includes(term.trim().toLowerCase())));
  const waiting = conversations.filter((c) => c.draft_reply).length;

  return (
    <div className="apple-card overflow-hidden" data-testid="conversations-inbox">
      <div className="px-6 py-4 border-b border-apple-divider/60 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <MessageSquare className="h-4 w-4 text-apple-blue" />
          <h3 className="text-sm font-semibold text-apple-ink">Conversations</h3>
          {waiting > 0 && (
            <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-apple-orange/10 text-apple-orange" data-testid="replies-waiting">
              {waiting} {waiting === 1 ? "reply" : "replies"} to approve
            </span>
          )}
        </div>
        <div className="flex gap-1 text-xs">
          {(["active", "all"] as const).map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setFilter(f)}
              data-testid={`filter-${f}`}
              className={cn(
                "px-3 py-1 rounded-apple-pill font-medium capitalize",
                filter === f ? "bg-apple-ink text-white" : "text-apple-subtext hover:bg-apple-bg",
              )}
            >
              {f}
            </button>
          ))}
        </div>
      </div>

      <div className="flex items-center gap-2 px-4 py-3 border-b">
        <input type="search" aria-label="Search conversations" placeholder="Search conversations" className="pw-find min-w-0 flex-1" value={term} onChange={e => search(e.target.value)}/>
        <button className="text-xs rounded-full px-3 py-2 bg-apple-bg aria-pressed:bg-apple-blue aria-pressed:text-white" aria-pressed={draftsOnly} onClick={() => toggle(!draftsOnly)}>Drafts · {waiting}</button>
      </div>
      {isLoading ? (
        <div className="px-6 py-10 text-center text-sm text-apple-subtext">Loading…</div>
      ) : shown.length === 0 ? (
        <div className="px-6 py-10 text-center" data-testid="conversations-empty">
          <p className="text-sm text-apple-subtext">{term || draftsOnly ? "No matching conversations." : "No live conversations."}</p>
          {term || draftsOnly ? <button className="mt-2 text-sm text-apple-blue" onClick={() => { search(""); toggle(false); }}>Reset search</button> : <p className="text-xs text-apple-subtext/60 mt-1">
            Approve and send a lead; replies land here with a drafted response.
          </p>}
        </div>
      ) : (
        <div className="divide-y divide-apple-divider/40">
          {shown.map((c) => (
            <ConversationRow
              key={c.lead_id}
              convo={c}
              draft={edits[c.lead_id] ?? c.draft_reply ?? ""}
              setDraft={value => edit(old => ({ ...old, [c.lead_id]: value }))}
              open={openId === c.lead_id}
              onToggle={() => setOpenId(openId === c.lead_id ? null : c.lead_id)}
              onChanged={() => qc.invalidateQueries({ queryKey: queryKeys.conversations.all })}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function ConversationRow({
  convo, draft, setDraft,
  open,
  onToggle,
  onChanged,
}: {
  convo: Conversation;
  draft: string;
  setDraft: (value: string) => void;
  open: boolean;
  onToggle: () => void;
  onChanged: () => void;
}) {


  const approve = useMutation({
    mutationFn: () => api.conversations.approveReply(convo.lead_id, draft),
    onSuccess: onChanged,
  });
  const setStage = useMutation({
    mutationFn: (stage: ConversationStage) => api.conversations.setStage(convo.lead_id, stage),
    onSuccess: onChanged,
  });

  return (
    <div data-testid="conversation-row" data-stage={convo.stage} className="px-6 py-4">
      <button type="button" aria-expanded={open} onKeyDown={e => {
        if (e.metaKey || e.ctrlKey || e.altKey) return;
        const offset = ["j","ArrowDown"].includes(e.key) ? 1 : ["k","ArrowUp"].includes(e.key) ? -1 : 0;
        if (!offset) return;
        e.preventDefault();
        const row = e.currentTarget.parentElement;
        const target = offset > 0 ? row?.nextElementSibling : row?.previousElementSibling;
        target?.querySelector("button")?.focus();
      }} onClick={onToggle} className="w-full text-left" data-testid="conversation-toggle">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex items-center gap-2 mb-0.5">
              <p className="text-sm font-semibold text-apple-ink truncate">{convo.company_name}</p>
              <StageBadge stage={convo.stage} />
              {convo.draft_reply && (
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-apple-orange/10 text-apple-orange" data-testid="draft-waiting">
                  reply drafted
                </span>
              )}
            </div>
            <p className="text-xs text-apple-subtext truncate">
              {convo.contact_name ?? convo.contact_email ?? "—"} · {convo.last_message_snippet}
            </p>
          </div>
          <span className="text-[11px] text-apple-subtext tabular-nums whitespace-nowrap">
            {formatDate(convo.last_message_at)}
          </span>
        </div>
      </button>

      {open && (
        <div className="mt-4 space-y-4" data-testid="conversation-detail">
          <div className="space-y-2" data-testid="thread">
            {convo.thread.map((m) => (
              <div
                key={m.id}
                className={cn(
                  "text-xs rounded-apple-input px-3 py-2 max-w-[85%] whitespace-pre-wrap",
                  m.direction === "out"
                    ? "bg-apple-blue/5 ml-auto text-apple-ink"
                    : "bg-apple-bg text-apple-ink",
                )}
              >
                <p className="font-medium text-apple-subtext mb-0.5">{m.author}</p>
                {m.body}
              </div>
            ))}
          </div>

          {convo.draft_reply ? (
            <div className="rounded-apple-input border border-apple-orange/30 bg-apple-orange/5 p-3 space-y-2" data-testid="reply-draft">
              <p className="text-[11px] font-semibold text-apple-orange uppercase tracking-wide">
                Drafted reply — nothing sends until you approve
              </p>
              <textarea
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                data-testid="reply-text"
                className="w-full text-xs rounded-apple-input border border-apple-divider bg-white p-2 min-h-[120px]"
              />
              <button
                type="button"
                onClick={() => approve.mutate()}
                disabled={approve.isPending}
                data-testid="approve-reply"
                className="rounded-apple-pill bg-apple-blue text-white px-4 py-1.5 text-xs font-medium disabled:opacity-40"
              >
                {approve.isPending ? "Sending…" : "Approve & send"}
              </button>
            </div>
          ) : (
            <p className="text-xs text-apple-subtext">No reply waiting. Move the stage as it progresses:</p>
          )}

          <div className="flex flex-wrap gap-1">
            {STAGES.filter((s) => s.key !== "sent").map((s) => (
              <button
                key={s.key}
                type="button"
                onClick={() => setStage.mutate(s.key)}
                disabled={convo.stage === s.key}
                data-testid={`stage-${s.key}`}
                className={cn(
                  "text-[11px] px-2.5 py-1 rounded-apple-pill border",
                  convo.stage === s.key
                    ? "border-apple-ink bg-apple-ink text-white"
                    : "border-apple-divider text-apple-subtext hover:bg-apple-bg",
                )}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
