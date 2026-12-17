"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, Mail, Send, Square } from "lucide-react";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/utils";
import type { FollowupDraft } from "@/lib/types";

/**
 * Follow-ups that came due (M21-C7). Each is a draft until a human approves it; approving
 * sends it through the same compliance gate as the first email.
 */
export function FollowupQueue() {
  const qc = useQueryClient();
  const { data: drafts = [], isLoading } = useQuery({
    queryKey: ["followups"],
    queryFn: api.outreach.followups,
  });
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["followups"] });
    qc.invalidateQueries({ queryKey: ["outreach"] });
    qc.invalidateQueries({ queryKey: ["sequence"] });
  };

  const approveAll = useMutation({
    mutationFn: api.outreach.approveAllFollowups,
    onSuccess: (res) => {
      setNotice(
        `${res.sent.length} sent` +
          (res.blocked.length ? `, ${res.blocked.length} blocked: ${res.blocked.map((b) => b.reason).join("; ")}` : ""),
      );
      refresh();
    },
  });

  return (
    <div className="apple-card overflow-hidden" data-testid="followup-queue">
      <div className="px-6 py-4 border-b border-apple-divider/60 flex items-center justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-apple-ink">Follow-ups due</h3>
          <p className="text-xs text-apple-subtext mt-0.5">
            Drafted when a step comes due. Nothing sends until you approve it.
          </p>
        </div>
        {drafts.length > 1 && (
          <button
            onClick={() => approveAll.mutate()}
            disabled={approveAll.isPending}
            className="shrink-0 flex items-center gap-1.5 px-3 py-2 bg-apple-blue text-white text-xs font-medium rounded-apple-input shadow-apple-button disabled:opacity-50 min-h-[44px] sm:min-h-0"
          >
            <Send className="h-3.5 w-3.5" />
            {approveAll.isPending ? "Sending…" : `Approve all (${drafts.length})`}
          </button>
        )}
      </div>
      {notice && (
        <p data-testid="followup-notice" className="px-6 py-2 text-xs text-apple-ink bg-apple-bg border-b border-apple-divider/60">
          {notice}
        </p>
      )}
      {isLoading ? (
        <div className="px-6 py-8 text-center text-sm text-apple-subtext">Loading…</div>
      ) : drafts.length === 0 ? (
        <div className="px-6 py-8 text-center text-sm text-apple-subtext" data-testid="followups-empty">
          No follow-ups due.
        </div>
      ) : (
        <div className="divide-y divide-apple-divider/40">
          {drafts.map((d) => (
            <FollowupCard key={d.id} draft={d} onChanged={refresh} />
          ))}
        </div>
      )}
    </div>
  );
}

function FollowupCard({ draft, onChanged }: { draft: FollowupDraft; onChanged: () => void }) {
  const [text, setText] = useState(draft.draft_text);
  const [showThread, setShowThread] = useState(false);
  const edited = text !== draft.draft_text;

  const save = useMutation({
    mutationFn: () => api.outreach.updateFollowup(draft.id, text),
    onSuccess: onChanged,
  });
  const approve = useMutation({
    mutationFn: async () => {
      if (edited) await api.outreach.updateFollowup(draft.id, text);
      return api.outreach.approveFollowup(draft.id);
    },
    onSuccess: onChanged,
  });
  const stop = useMutation({
    mutationFn: () => api.leads.stopSequence(draft.lead_id),
    onSuccess: onChanged,
  });
  const error = (approve.error ?? stop.error ?? save.error) as Error | null;

  return (
    <div className="px-6 py-5 space-y-3" data-testid="followup-card">
      <div className="flex flex-wrap items-center gap-2">
        <Link href={`/leads/${draft.lead_id}`} className="text-sm font-semibold text-apple-ink hover:underline">
          {draft.company_name}
        </Link>
        <span className="text-[10px] font-semibold text-apple-blue bg-apple-blue/10 px-2 py-0.5 rounded-full">
          Follow-up {draft.step} of {draft.total_steps}
        </span>
        <span className="text-[11px] text-apple-subtext">due {formatDate(draft.due_at)}</span>
      </div>

      <div className="text-xs text-apple-subtext space-y-0.5">
        <p className="flex items-center gap-1 break-all"><Mail className="h-3 w-3 shrink-0" /> {draft.to_email}</p>
        <p className="text-apple-ink">{draft.subject}</p>
      </div>

      <button
        onClick={() => setShowThread((v) => !v)}
        className="flex items-center gap-1 text-[11px] font-medium text-apple-subtext hover:text-apple-ink"
        data-testid="toggle-thread"
      >
        {showThread ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
        Earlier emails ({draft.thread.length})
      </button>
      {showThread && (
        <div className="space-y-2" data-testid="thread">
          {draft.thread.map((m) => (
            <div key={m.step} className="rounded-xl bg-apple-bg border border-apple-divider/60 p-3">
              <p className="text-[11px] text-apple-subtext mb-1">
                {m.step === 0 ? "First email" : `Follow-up ${m.step}`} · {formatDate(m.sent_at)}
              </p>
              <p className="text-xs text-apple-ink whitespace-pre-wrap">{m.body}</p>
            </div>
          ))}
        </div>
      )}

      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={5}
        data-testid="followup-text"
        aria-label={`Follow-up to ${draft.company_name}`}
        className="w-full text-sm text-apple-ink border border-apple-divider rounded-xl p-3 focus:outline-none focus:ring-2 focus:ring-apple-blue/30"
      />

      {error && <p className="text-xs text-apple-red" data-testid="followup-error">{error.message}</p>}

      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => approve.mutate()}
          disabled={approve.isPending || !text.trim()}
          data-testid="approve-followup"
          className="flex items-center gap-1.5 px-4 py-2 bg-apple-blue text-white text-xs font-medium rounded-apple-input shadow-apple-button disabled:opacity-50 min-h-[44px] sm:min-h-0"
        >
          <Send className="h-3.5 w-3.5" />
          {approve.isPending ? "Sending…" : "Approve & send"}
        </button>
        {edited && (
          <button
            onClick={() => save.mutate()}
            disabled={save.isPending}
            className="px-4 py-2 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input min-h-[44px] sm:min-h-0"
          >
            Save draft
          </button>
        )}
        <button
          onClick={() => stop.mutate()}
          disabled={stop.isPending}
          data-testid="stop-sequence"
          className="flex items-center gap-1.5 px-4 py-2 border border-apple-divider bg-white text-xs font-medium text-apple-red rounded-apple-input min-h-[44px] sm:min-h-0"
        >
          <Square className="h-3 w-3" />
          Stop sequence
        </button>
      </div>
    </div>
  );
}
