"use client";

import { useEffect, useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, Clapperboard, Download, Save, Sparkles, X } from "lucide-react";
import { api, mediaUrl } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { cn } from "@/lib/utils";
import type { ContentMedia, ContentPost } from "@/lib/types";

const BTN =
  "flex items-center gap-1 px-3 py-1.5 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input disabled:opacity-40 min-h-[44px] sm:min-h-0";

const STATUS = {
  draft: { label: "Script needs review", className: "text-apple-orange bg-apple-orange/10" },
  approved: { label: "Script approved", className: "text-apple-green bg-apple-green/10" },
  rejected: { label: "Rejected", className: "text-apple-subtext bg-apple-bg" },
  producing: { label: "Making…", className: "text-apple-blue bg-apple-blue/10" },
  produced: { label: "Video needs review", className: "text-apple-orange bg-apple-orange/10" },
  final: { label: "Video approved", className: "text-apple-blue bg-apple-blue/10" },
} as const;

/**
 * Narration and video (M29-C10): the script is approved before any audio is paid for, and
 * the finished video is approved last.
 */
export function MediaPanel({ post }: { post: ContentPost }) {
  const qc = useQueryClient();
  const done = () => qc.invalidateQueries({ queryKey: queryKeys.content });
  const draft = useMutation({ mutationKey: ["activity", "Drafting narration"], mutationFn: () => api.content.draftNarration(post.id), onSuccess: done });
  const canDraft = post.status === "approved" || post.status === "published";

  return (
    <div className="border-t border-apple-divider/60 pt-4 space-y-3" data-testid="media-panel">
      <div className="flex items-center gap-2">
        <Clapperboard className="h-4 w-4 text-apple-blue" />
        <span className="text-sm font-semibold text-apple-ink flex-1">Narration and video</span>
        <button onClick={() => draft.mutate()} disabled={!canDraft || draft.isPending} className={BTN} data-testid="media-draft">
          {draft.isPending ? "Writing…" : "Make narration"}
        </button>
      </div>
      {draft.error && <p className="text-xs text-apple-red">{(draft.error as Error).message}</p>}
      {post.media.map((row) => (
        <MediaRow key={row.id} row={row} onChanged={done} />
      ))}
    </div>
  );
}

function MediaRow({ row, onChanged }: { row: ContentMedia; onChanged: () => void }) {
  const [script, setScript] = useState(row.script);
  useEffect(() => setScript(row.script), [row.script]);
  const dirty = script !== row.script;
  const editable = row.status !== "rejected" && row.status !== "producing";
  const save = useMutation({ mutationFn: () => api.content.editNarration(row.id, script), onSuccess: onChanged });
  const approve = useMutation({ mutationFn: () => api.content.approveNarration(row.id), onSuccess: onChanged });
  const reject = useMutation({ mutationFn: () => api.content.rejectNarration(row.id), onSuccess: onChanged });
  const produce = useMutation({ mutationFn: () => api.content.produceMedia(row.id), onSuccess: onChanged, onError: onChanged });
  const final = useMutation({ mutationFn: () => api.content.approveVideo(row.id), onSuccess: onChanged });
  const error = (save.error ?? approve.error ?? reject.error ?? produce.error ?? final.error) as Error | null;
  const style = STATUS[row.status];
  const words = script.trim() ? script.trim().split(/\s+/).length : 0;
  const video = row.has_video ? mediaUrl(row.id, "video") : null;
  const audio = row.has_audio ? mediaUrl(row.id, "audio") : null;

  return (
    <div className="rounded-xl bg-apple-bg p-3 space-y-2" data-testid="media-row" data-status={row.status}>
      <div className="flex items-center gap-2">
        <span className={cn("text-[10px] font-semibold px-2 py-0.5 rounded-full", style.className)}>{style.label}</span>
        <span className="text-xs text-apple-subtext ml-auto tabular-nums">
          {words} words · about {Math.max(1, Math.round(words / 2.6))}s
        </span>
      </div>
      <textarea
        value={script}
        onChange={(e) => setScript(e.target.value)}
        disabled={!editable}
        rows={5}
        className="w-full rounded-apple-input bg-white border border-apple-divider px-3 py-2 text-sm text-apple-ink disabled:opacity-70"
        data-testid="media-script"
      />
      {row.has_video && (
        <div className="space-y-1" data-testid="media-preview">
          {video ? (
            <video src={video} controls className="w-full rounded-lg bg-black aspect-video" />
          ) : (
            <p className="text-xs text-apple-subtext">The video plays here when connected to the backend.</p>
          )}
        </div>
      )}
      {row.error && <p className="text-xs text-apple-red" data-testid="media-error">{row.error}</p>}
      {error && <p className="text-xs text-apple-red">{error.message}</p>}
      <div className="flex flex-wrap gap-2 items-center">
        {editable && dirty && (
          <button onClick={() => save.mutate()} disabled={save.isPending} className={BTN} data-testid="media-save">
            <Save className="h-3 w-3" /> Save script
          </button>
        )}
        {row.status === "draft" && !dirty && (
          <>
            <button onClick={() => approve.mutate()} disabled={approve.isPending} className={BTN} data-testid="media-approve">
              <Check className="h-3 w-3 text-apple-green" /> Approve script
            </button>
            <button onClick={() => reject.mutate()} disabled={reject.isPending} className={BTN} data-testid="media-reject">
              <X className="h-3 w-3" /> Reject
            </button>
          </>
        )}
        {row.status === "approved" && !dirty && (
          <button onClick={() => produce.mutate()} disabled={produce.isPending} className={BTN} data-testid="media-produce">
            <Sparkles className="h-3 w-3 text-apple-blue" /> {produce.isPending ? "Making…" : "Make audio and video"}
          </button>
        )}
        {row.status === "produced" && !dirty && (
          <button onClick={() => final.mutate()} disabled={final.isPending} className={BTN} data-testid="media-final">
            <Check className="h-3 w-3 text-apple-green" /> Approve video
          </button>
        )}
        {video && (
          <a href={video} download className="inline-flex items-center gap-1 text-xs text-apple-blue" data-testid="media-download">
            <Download className="h-3 w-3" /> Video
          </a>
        )}
        {audio && (
          <a href={audio} download className="inline-flex items-center gap-1 text-xs text-apple-blue">
            <Download className="h-3 w-3" /> Audio
          </a>
        )}
      </div>
    </div>
  );
}
