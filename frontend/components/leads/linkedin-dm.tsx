"use client";

/**
 * A LinkedIn message for the lead's contact (M51). LinkedIn's API can't send messages, so a
 * person copies the draft, sends it on LinkedIn by hand, and marks it sent here.
 */
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, ExternalLink, MessageSquare, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";

export function LinkedInDmPanel({ leadId }: { leadId: number }) {
  const qc = useQueryClient();
  const key = queryKeys.leadDm(leadId);
  const { data: dm } = useQuery({ queryKey: key, queryFn: () => api.dms.forLead(leadId) });
  const [text, setText] = useState("");
  const [copied, setCopied] = useState(false);
  useEffect(() => setText(dm?.text ?? ""), [dm?.text]);
  const done = (next: unknown) => qc.setQueryData(key, next);
  const draft = useMutation({ mutationKey: ["activity", "Drafting message"], mutationFn: () => api.dms.draft(leadId), onSuccess: done });
  const save = useMutation({ mutationFn: () => api.dms.edit(dm!.id, text), onSuccess: done });
  const sent = useMutation({ mutationFn: () => api.dms.markSent(dm!.id), onSuccess: done });
  const error = (draft.error ?? save.error ?? sent.error) as Error | null;
  const dirty = !!dm && text !== dm.text;
  const over = dm ? text.length > dm.max_chars : false;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      /* the text is still selectable */
    }
    setCopied(true);
  };

  return (
    <div className="apple-card p-5" data-testid="linkedin-dm">
      <div className="mb-3 flex items-center gap-2">
        <MessageSquare className="h-4 w-4 text-apple-blue" />
        <h3 className="text-sm font-semibold text-apple-ink">LinkedIn message</h3>
        {dm?.status === "sent" && (
          <span className="ml-auto flex items-center gap-1 rounded-full bg-apple-green/10 px-2 py-0.5 text-[11px] font-medium text-apple-green" data-testid="dm-sent">
            <Check className="h-3 w-3" /> Sent by hand {dm.sent_at ? new Date(dm.sent_at).toLocaleDateString() : ""}
          </span>
        )}
      </div>
      {!dm ? (
        <div className="flex items-center gap-3">
          <p className="text-xs text-apple-subtext">Draft a short message to send on LinkedIn yourself.</p>
          <button
            type="button"
            onClick={() => draft.mutate()}
            disabled={draft.isPending}
            data-testid="dm-draft"
            className="ml-auto rounded-apple-pill bg-apple-blue px-3 py-1.5 text-xs font-medium text-white shadow-apple-button disabled:opacity-50"
          >
            {draft.isPending ? "Drafting…" : "Draft message"}
          </button>
        </div>
      ) : (
        <div className="space-y-2">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            readOnly={dm.status === "sent"}
            rows={4}
            data-testid="dm-text"
            className="w-full rounded-apple-input border border-apple-divider bg-white px-3 py-2 text-sm"
          />
          <p className={cn("text-[11px] tabular-nums", over ? "text-apple-red" : "text-apple-subtext")} data-testid="dm-count">
            {text.length}/{dm.max_chars} characters (a connection note allows {dm.max_chars})
          </p>
          <div className="flex flex-wrap items-center gap-2">
            {dm.status === "draft" && dirty && (
              <button type="button" onClick={() => save.mutate()} data-testid="dm-save" className="rounded-apple-pill border border-apple-divider px-3 py-1.5 text-xs font-medium text-apple-ink">
                Save
              </button>
            )}
            <button type="button" onClick={copy} data-testid="dm-copy" className="flex items-center gap-1 rounded-apple-pill border border-apple-divider px-3 py-1.5 text-xs font-medium text-apple-ink">
              <Copy className="h-3 w-3" /> {copied ? "Copied" : "Copy"}
            </button>
            {dm.profile_url && (
              <a href={dm.profile_url} target="_blank" rel="noopener noreferrer" data-testid="dm-profile" className="flex items-center gap-1 text-xs font-medium text-apple-blue">
                Open their profile <ExternalLink className="h-3 w-3" />
              </a>
            )}
            {dm.status === "draft" && (
              <>
                <button type="button" onClick={() => draft.mutate()} disabled={draft.isPending} className="flex items-center gap-1 px-2 text-xs text-apple-subtext hover:text-apple-ink" data-testid="dm-redraft">
                  <RefreshCw className="h-3 w-3" /> Redraft
                </button>
                <button
                  type="button"
                  onClick={() => sent.mutate()}
                  disabled={dirty || sent.isPending}
                  title={dirty ? "Save your edits first" : undefined}
                  data-testid="dm-mark-sent"
                  className="ml-auto rounded-apple-pill bg-apple-green px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                >
                  I sent it
                </button>
              </>
            )}
          </div>
        </div>
      )}
      {error && <p className="mt-2 text-xs text-apple-red">{error.message}</p>}
    </div>
  );
}
