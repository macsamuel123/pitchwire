"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, ExternalLink, Globe, RefreshCw, Save, ShieldCheck, Undo2, X } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn, formatDate } from "@/lib/utils";
import type { ContentPost } from "@/lib/types";
import { SocialPosts } from "@/components/content/social-posts";
import { MediaPanel } from "@/components/content/media-panel";

const FIELD =
  "w-full rounded-apple-input bg-apple-bg border border-apple-divider px-4 py-2.5 text-sm text-apple-ink focus:outline-none focus:ring-2 focus:ring-apple-blue focus:border-transparent";

export const POST_STATUS = {
  draft: { label: "Needs review", className: "text-apple-orange bg-apple-orange/10" },
  approved: { label: "Approved", className: "text-apple-green bg-apple-green/10" },
  rejected: { label: "Rejected", className: "text-apple-subtext bg-apple-bg" },
  published: { label: "Published", className: "text-apple-blue bg-apple-blue/10" },
} as const;

/**
 * Read, edit and approve one post (M24-C5). Saving an edit puts an approved post back to
 * "Needs review", so what gets published is always what a person approved last.
 */
export function PostEditor({
  post,
  publishEnabled = false,
  socialPlatforms = null,
  mediaEnabled = false,
}: {
  post: ContentPost;
  publishEnabled?: boolean;
  /** The configured platforms when social posting is on (M28), otherwise null. */
  socialPlatforms?: string[] | null;
  mediaEnabled?: boolean;
}) {
  const qc = useQueryClient();
  const [focus, setFocus] = useState(false);
  const [title, setTitle] = useState(post.title);
  const [summary, setSummary] = useState(post.summary);
  const [body, setBody] = useState(post.body_markdown);

  useEffect(() => {
    setTitle(post.title);
    setSummary(post.summary);
    setBody(post.body_markdown);
  }, [post.id, post.updated_at, post.title, post.summary, post.body_markdown]);

  const words = body.match(/\S+/g)?.length ?? 0;
  const dirty = title !== post.title || summary !== post.summary || body !== post.body_markdown;
  const done = () => qc.invalidateQueries({ queryKey: queryKeys.content });
  const save = useMutation({
    mutationFn: () => api.content.update(post.id, { title, summary, body_markdown: body }),
    onSuccess: done,
  });
  const approve = useMutation({ mutationFn: () => api.content.approve(post.id), onSuccess: done });
  const reject = useMutation({ mutationFn: () => api.content.reject(post.id), onSuccess: done });
  const publish = useMutation({ mutationFn: () => api.content.publish(post.id), onSuccess: done });
  const unpublish = useMutation({ mutationFn: () => api.content.unpublish(post.id), onSuccess: done });
  const recheck = useMutation({ mutationFn: () => api.content.check(post.id), onSuccess: done });
  const error = (save.error ?? approve.error ?? reject.error ?? publish.error ?? unpublish.error ?? recheck.error) as Error | null;
  const style = POST_STATUS[post.status];
  const reviewable = post.status === "draft" && !dirty;

  return (
    <div className="apple-card p-5 space-y-4" data-focus={focus} data-testid="post-editor" data-status={post.status}>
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

      <div className="rounded-xl bg-apple-bg px-3 py-2 text-xs space-y-1.5" data-testid="post-checks">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-apple-blue flex-shrink-0" />
          <span className="font-medium text-apple-ink flex-1">
            {post.checks === null
              ? "Not checked since the last edit"
              : post.checks.length === 0
                ? "Automatic check found nothing to flag"
                : `Check these before approving (${post.checks.length})`}
          </span>
          <button
            onClick={() => recheck.mutate()}
            disabled={dirty || recheck.isPending}
            className="inline-flex items-center gap-1 text-apple-blue disabled:opacity-40"
            data-testid="post-recheck"
          >
            <RefreshCw className="h-3 w-3" /> {recheck.isPending ? "Checking…" : "Check again"}
          </button>
        </div>
        {post.checks?.map((c, i) => (
          <p key={i} className="text-apple-subtext pl-6" data-testid="post-check">
            <span className="font-medium text-apple-ink">{c.kind.replace(/_/g, " ")}</span>
            {c.quote && <> · &ldquo;{c.quote}&rdquo;</>} · {c.note}
          </p>
        ))}
      </div>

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
      <div className="flex items-center justify-between gap-2 text-xs text-apple-subtext">
        <span aria-live="polite">{words} words · {Math.ceil(words / 220)} min read{dirty && " · Unsaved"}</span>
        <button type="button" aria-pressed={focus} onClick={() => setFocus(!focus)}
          className="rounded-full bg-apple-bg px-3 py-2 text-apple-ink">{focus ? "Show posts" : "Focus mode"}</button>
      </div>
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
      {publishEnabled && (post.status === "approved" || post.live) && (
        <div className="flex flex-wrap items-center gap-2 border-t border-apple-divider/60 pt-4" data-testid="post-publishing">
          {post.status === "approved" && (
            <button
              onClick={() => publish.mutate()}
              disabled={dirty || publish.isPending}
              className="flex items-center gap-1.5 px-4 py-2 bg-apple-green text-white text-xs font-medium rounded-apple-input disabled:opacity-40 min-h-[44px] sm:min-h-0"
              data-testid="post-publish"
            >
              <Globe className="h-3.5 w-3.5" /> {post.live ? "Publish this version" : "Publish to site"}
            </button>
          )}
          {post.live && (
            <button
              onClick={() => unpublish.mutate()}
              disabled={unpublish.isPending}
              className="flex items-center gap-1.5 px-4 py-2 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input disabled:opacity-40 min-h-[44px] sm:min-h-0"
              data-testid="post-unpublish"
            >
              <Undo2 className="h-3.5 w-3.5" /> Unpublish
            </button>
          )}
          {post.live && post.published_url && (
            <a
              href={post.published_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-xs text-apple-blue"
              data-testid="post-live-link"
            >
              View live <ExternalLink className="h-3 w-3" />
            </a>
          )}
          {post.live && post.status !== "published" && (
            <span className="text-xs text-apple-subtext">The site still shows the last published version.</span>
          )}
        </div>
      )}
      {socialPlatforms && (post.status === "approved" || post.status === "published" || post.social.length > 0) && (
        <SocialPosts post={post} platforms={socialPlatforms} />
      )}
      {mediaEnabled && (post.status === "approved" || post.status === "published" || post.media.length > 0) && (
        <MediaPanel post={post} />
      )}
    </div>
  );
}
