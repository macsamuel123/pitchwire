"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, ExternalLink, Megaphone, Save, Send, X } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";
import type { ContentPost, SocialPost } from "@/lib/types";

const BTN =
  "flex items-center gap-1 px-3 py-1.5 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input disabled:opacity-40 min-h-[44px] sm:min-h-0";

const STATUS = {
  draft: { label: "Needs review", className: "text-apple-orange bg-apple-orange/10" },
  approved: { label: "Approved", className: "text-apple-green bg-apple-green/10" },
  rejected: { label: "Rejected", className: "text-apple-subtext bg-apple-bg" },
  posting: { label: "Posting…", className: "text-apple-blue bg-apple-blue/10" },
  posted: { label: "Posted", className: "text-apple-blue bg-apple-blue/10" },
  failed: { label: "Failed", className: "text-apple-red bg-apple-red/10" },
} as const;

/** Social posts made from an approved blog post (M28-C9). Each is approved before it goes out. */
export function SocialPosts({ post, platforms }: { post: ContentPost; platforms: string[] }) {
  const qc = useQueryClient();
  const done = () => qc.invalidateQueries({ queryKey: queryKeys.content });
  const draft = useMutation({ mutationKey: ["activity", "Drafting social posts"], mutationFn: () => api.content.draftSocial(post.id), onSuccess: done });
  const canDraft = post.status === "approved" || post.status === "published";

  return (
    <div className="border-t border-apple-divider/60 pt-4 space-y-3" data-testid="social-posts">
      <div className="flex items-center gap-2">
        <Megaphone className="h-4 w-4 text-apple-blue" />
        <span className="text-sm font-semibold text-apple-ink flex-1">Social posts</span>
        <span className="text-xs text-apple-subtext">{platforms.join(", ")}</span>
        <button
          onClick={() => draft.mutate()}
          disabled={!canDraft || draft.isPending}
          className={BTN}
          data-testid="social-draft"
        >
          {draft.isPending ? "Writing…" : "Make a social post"}
        </button>
      </div>
      {!canDraft && <p className="text-xs text-apple-subtext">Approve the blog post first.</p>}
      {draft.error && <p className="text-xs text-apple-red">{(draft.error as Error).message}</p>}
      {post.social.map((row) => (
        <SocialRow key={row.id} row={row} onChanged={done} />
      ))}
    </div>
  );
}

function SocialRow({ row, onChanged }: { row: SocialPost; onChanged: () => void }) {
  const [text, setText] = useState(row.text);
  useEffect(() => setText(row.text), [row.text]);
  const dirty = text !== row.text;
  const editable = row.status === "draft" || row.status === "approved" || row.status === "failed";
  const save = useMutation({ mutationFn: () => api.content.editSocial(row.id, text), onSuccess: onChanged });
  const approve = useMutation({ mutationFn: () => api.content.approveSocial(row.id), onSuccess: onChanged });
  const reject = useMutation({ mutationFn: () => api.content.rejectSocial(row.id), onSuccess: onChanged });
  const post = useMutation({ mutationFn: () => api.content.postSocial(row.id), onSuccess: onChanged, onError: onChanged });
  const error = (save.error ?? approve.error ?? reject.error ?? post.error) as Error | null;
  const style = STATUS[row.status];
  const over = text.length > row.max_chars;

  return (
    <div className="rounded-xl bg-apple-bg p-3 space-y-2" data-testid="social-row" data-status={row.status}>
      <div className="flex items-center gap-2">
        <span className={cn("text-[10px] font-semibold px-2 py-0.5 rounded-full", style.className)}>{style.label}</span>
        <span className={cn("text-xs ml-auto tabular-nums", over ? "text-apple-red" : "text-apple-subtext")}>
          {text.length}/{row.max_chars}
        </span>
      </div>
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        disabled={!editable}
        rows={4}
        className="w-full rounded-apple-input bg-white border border-apple-divider px-3 py-2 text-sm text-apple-ink disabled:opacity-70"
        data-testid="social-text"
      />
      {row.warnings.length > 0 && <p className="text-xs text-apple-orange">Fix before approving: {row.warnings.join(", ")}</p>}
      {row.error && <p className="text-xs text-apple-red" data-testid="social-error">{row.error}</p>}
      {error && <p className="text-xs text-apple-red">{error.message}</p>}
      <div className="flex flex-wrap gap-2 items-center">
        {editable && dirty && (
          <button onClick={() => save.mutate()} disabled={save.isPending} className={BTN} data-testid="social-save">
            <Save className="h-3 w-3" /> Save
          </button>
        )}
        {row.status === "draft" && !dirty && (
          <>
            <button onClick={() => approve.mutate()} disabled={approve.isPending || row.warnings.length > 0} className={BTN} data-testid="social-approve">
              <Check className="h-3 w-3 text-apple-green" /> Approve
            </button>
            <button onClick={() => reject.mutate()} disabled={reject.isPending} className={BTN} data-testid="social-reject">
              <X className="h-3 w-3" /> Reject
            </button>
          </>
        )}
        {(row.status === "approved" || row.status === "failed") && !dirty && (
          <button onClick={() => post.mutate()} disabled={post.isPending} className={BTN} data-testid="social-post">
            <Send className="h-3 w-3 text-apple-blue" /> {post.isPending ? "Posting…" : row.status === "failed" ? "Try again" : "Post now"}
          </button>
        )}
        {row.results?.map((r) =>
          r.url ? (
            <a key={r.platform} href={r.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-apple-blue" data-testid="social-link">
              {r.platform} <ExternalLink className="h-3 w-3" />
            </a>
          ) : null
        )}
      </div>
    </div>
  );
}
