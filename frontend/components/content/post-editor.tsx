"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, Save, X } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn, formatDate } from "@/lib/utils";
import type { ContentPost } from "@/lib/types";

const FIELD =
  "w-full rounded-apple-input bg-apple-bg border border-apple-divider px-4 py-2.5 text-sm text-apple-ink focus:outline-none focus:ring-2 focus:ring-apple-blue focus:border-transparent";

export const POST_STATUS = {
  draft: { label: "Needs review", className: "text-apple-orange bg-apple-orange/10" },
  approved: { label: "Approved", className: "text-apple-green bg-apple-green/10" },
  rejected: { label: "Rejected", className: "text-apple-subtext bg-apple-bg" },
} as const;

/**
 * Read, edit and approve one post (M24-C5). Saving an edit puts an approved post back to
 * "Needs review", so what gets published is always what a person approved last.
 */
export function PostEditor({ post }: { post: ContentPost }) {
  const qc = useQueryClient();
  const [title, setTitle] = useState(post.title);
  const [summary, setSummary] = useState(post.summary);
  const [body, setBody] = useState(post.body_markdown);

  useEffect(() => {
    setTitle(post.title);
    setSummary(post.summary);
    setBody(post.body_markdown);
  }, [post.id, post.updated_at, post.title, post.summary, post.body_markdown]);

  const dirty = title !== post.title || summary !== post.summary || body !== post.body_markdown;
  const done = () => qc.invalidateQueries({ queryKey: queryKeys.content });
  const save = useMutation({
    mutationFn: () => api.content.update(post.id, { title, summary, body_markdown: body }),
    onSuccess: done,
  });
  const approve = useMutation({ mutationFn: () => api.content.approve(post.id), onSuccess: done });
  const reject = useMutation({ mutationFn: () => api.content.reject(post.id), onSuccess: done });
  const error = (save.error ?? approve.error ?? reject.error) as Error | null;
  const style = POST_STATUS[post.status];
  const reviewable = post.status === "draft" && !dirty;

  return (
    <div className="apple-card p-5 space-y-4" data-testid="post-editor" data-status={post.status}>
      <div className="flex flex-wrap items-center gap-2">
        <span className={cn("text-[10px] font-semibold px-2 py-0.5 rounded-full", style.className)} data-testid="post-status">
          {style.label}
        </span>
        <span className="text-xs text-apple-subtext">Topic: {post.topic}</span>
        <span className="text-xs text-apple-subtext ml-auto">Drafted {formatDate(post.created_at)}</span>
      </div>

      {post.warnings.length > 0 && (
        <div className="rounded-xl bg-apple-orange/10 px-3 py-2 text-xs text-apple-ink flex gap-2" data-testid="post-warnings">
          <AlertTriangle className="h-4 w-4 text-apple-orange flex-shrink-0" />
          <span>Remove these before approving: {post.warnings.join(", ")}</span>
        </div>
      )}

      <label className="block space-y-1">
        <span className="text-xs font-medium text-apple-subtext">Title</span>
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className={FIELD}
          data-testid="post-title"
        />
      </label>
      <label className="block space-y-1">
        <span className="text-xs font-medium text-apple-subtext">Summary (also the LinkedIn teaser later)</span>
        <textarea
          value={summary}
          onChange={(e) => setSummary(e.target.value)}
          rows={2}
          className={FIELD}
          data-testid="post-summary"
        />
      </label>
      <label className="block space-y-1">
        <span className="text-xs font-medium text-apple-subtext">Post (Markdown)</span>
        <textarea
          value={body}
          onChange={(e) => setBody(e.target.value)}
          rows={14}
          className={cn(FIELD, "font-mono text-[13px] leading-relaxed")}
          data-testid="post-body"
        />
      </label>

      {error && <p className="text-xs text-apple-red" data-testid="post-error">{error.message}</p>}

      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => save.mutate()}
          disabled={!dirty || save.isPending}
          className="flex items-center gap-1.5 px-4 py-2 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input disabled:opacity-40 min-h-[44px] sm:min-h-0"
          data-testid="post-save"
        >
          <Save className="h-3.5 w-3.5" /> Save edits
        </button>
        <button
          onClick={() => approve.mutate()}
          disabled={!reviewable || post.warnings.length > 0 || approve.isPending}
          className="flex items-center gap-1.5 px-4 py-2 bg-apple-blue text-white text-xs font-medium rounded-apple-input shadow-apple-button disabled:opacity-40 min-h-[44px] sm:min-h-0"
          data-testid="post-approve"
        >
          <Check className="h-3.5 w-3.5" /> Approve
        </button>
        <button
          onClick={() => reject.mutate()}
          disabled={!reviewable || reject.isPending}
          className="flex items-center gap-1.5 px-4 py-2 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input disabled:opacity-40 min-h-[44px] sm:min-h-0"
          data-testid="post-reject"
        >
          <X className="h-3.5 w-3.5" /> Reject
        </button>
      </div>
      {post.status === "approved" && (
        <p className="text-xs text-apple-subtext">
          Approved {post.reviewed_at ? formatDate(post.reviewed_at) : ""}. Publishing to the website comes next (M25).
        </p>
      )}
    </div>
  );
}
