"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, CheckCircle, FileText, Globe, PenLine, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn, formatDate } from "@/lib/utils";
import { PostEditor, POST_STATUS } from "@/components/content/post-editor";
import { TopicProposals } from "@/components/content/topic-proposals";
import { PlanCard } from "@/components/content/plan-card";

/** The content calendar (M24): AI-drafted blog posts that a person edits and approves. */
export default function ContentPage() {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: queryKeys.content, queryFn: api.content.calendar });
  const [selected, setSelected] = useState<number | null>(null);
  const [topic, setTopic] = useState("");

  const draft = useMutation({
    mutationFn: () => api.content.draft(topic || undefined),
    onSuccess: (post) => {
      setSelected(post.id);
      qc.invalidateQueries({ queryKey: queryKeys.content });
    },
  });

  const posts = data?.posts ?? [];
  const current = posts.find((p) => p.id === selected) ?? posts.find((p) => p.status === "draft") ?? posts[0];
  const toReview = posts.filter((p) => p.status === "draft").length;
  const approved = posts.filter((p) => p.status === "approved").length;
  const live = posts.filter((p) => p.live).length;

  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">Growth</p>
        <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">Content</h1>
        <p className="mt-1 text-sm text-apple-subtext">
          Blog posts drafted from your topics. Nothing is published until you approve it.
        </p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { label: "To review", value: String(toReview), icon: PenLine, color: "text-apple-orange" },
          { label: "Approved", value: String(approved), icon: CheckCircle, color: "text-apple-green" },
          { label: "Live on site", value: String(live), icon: Globe, color: "text-apple-blue" },
          {
            label: "Next draft due",
            value: !data?.enabled
              ? "Off"
              : data.next_due_at
                ? formatDate(data.next_due_at)
                : data.plan_approval
                  ? "Needs a plan"
                  : "Now",
            icon: CalendarClock,
            color: "text-apple-blue",
          },
        ].map(({ label, value, icon: Icon, color }) => (
          <div key={label} className="apple-card px-4 py-4 flex items-center gap-3">
            <Icon className={`h-5 w-5 ${color} flex-shrink-0`} />
            <div>
              <p className={`text-lg font-semibold tabular-nums ${color}`}>{value}</p>
              <p className="text-xs text-apple-subtext font-medium">{label}</p>
            </div>
          </div>
        ))}
      </div>

      {data && !data.enabled && (
        <div className="apple-card p-5 text-sm text-apple-subtext" data-testid="content-off">
          Content is off for this deployment. Turn it on with a <code>content:</code> section in
          company.yaml (see docs/CONFIGURING.md).
        </div>
      )}

      {data?.enabled && (
        <div className="apple-card p-5 flex flex-col sm:flex-row gap-3 sm:items-center" data-testid="draft-post">
          <Sparkles className="h-4 w-4 text-apple-blue hidden sm:block" />
          <select
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            className="flex-1 rounded-apple-input bg-apple-bg border border-apple-divider px-3 py-2 text-sm text-apple-ink"
            data-testid="draft-topic"
          >
            <option value="">Next topic in the calendar</option>
            {data.topics.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
          <button
            onClick={() => draft.mutate()}
            disabled={draft.isPending}
            data-testid="draft-button"
            className="flex items-center justify-center gap-1.5 px-4 py-2 bg-apple-blue text-white text-xs font-medium rounded-apple-input shadow-apple-button disabled:opacity-50 min-h-[44px] sm:min-h-0"
          >
            {draft.isPending ? "Writing…" : "Draft a post"}
          </button>
          {draft.error && <p className="text-xs text-apple-red">{(draft.error as Error).message}</p>}
        </div>
      )}

      {data?.enabled && data.plan_approval && (
        <PlanCard plan={data.plan} onWritten={(post) => setSelected(post.id)} />
      )}

      {data?.enabled && data.research_enabled && <TopicProposals proposals={data.proposals} />}

      <div className="grid lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] gap-4">
        <div className="apple-card overflow-hidden" data-testid="post-list">
          <div className="px-5 py-3 border-b border-apple-divider/60">
            <h3 className="text-sm font-semibold text-apple-ink">Posts</h3>
          </div>
          {isLoading ? (
            <p className="px-5 py-6 text-sm text-apple-subtext">Loading…</p>
          ) : posts.length === 0 ? (
            <p className="px-5 py-6 text-sm text-apple-subtext">No posts yet.</p>
          ) : (
            <ul>
              {posts.map((post) => {
                const style = POST_STATUS[post.status];
                return (
                  <li key={post.id}>
                    <button
                      onClick={() => setSelected(post.id)}
                      data-testid="post-row"
                      className={cn(
                        "w-full text-left px-5 py-3 border-b border-apple-divider/40 flex items-start gap-3",
                        current?.id === post.id ? "bg-apple-blue/5" : "hover:bg-apple-bg"
                      )}
                    >
                      <FileText className="h-4 w-4 text-apple-subtext mt-0.5 flex-shrink-0" />
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-medium text-apple-ink truncate">{post.title}</p>
                        <p className="text-xs text-apple-subtext">{formatDate(post.created_at)}</p>
                      </div>
                      <span className={cn("text-[10px] font-semibold px-2 py-0.5 rounded-full", style.className)}>
                        {style.label}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
        {current && (
          <PostEditor
            post={current}
            publishEnabled={data?.publish_enabled ?? false}
            socialPlatforms={data?.social_enabled ? data.social_platforms : null}
            mediaEnabled={data?.media_enabled ?? false}
          />
        )}
      </div>
    </div>
  );
}
