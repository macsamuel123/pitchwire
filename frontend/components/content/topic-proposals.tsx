"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, ExternalLink, Lightbulb, X } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import type { ContentTopic } from "@/lib/types";

/**
 * Topics suggested from web research (M26-C8). Nothing joins the calendar until a person
 * accepts it.
 */
export function TopicProposals({ proposals }: { proposals: ContentTopic[] }) {
  const qc = useQueryClient();
  const done = () => qc.invalidateQueries({ queryKey: queryKeys.content });
  const suggest = useMutation({ mutationFn: api.content.proposeTopics, onSuccess: done });
  const accept = useMutation({ mutationFn: api.content.acceptTopic, onSuccess: done });
  const reject = useMutation({ mutationFn: api.content.rejectTopic, onSuccess: done });
  const error = (suggest.error ?? accept.error ?? reject.error) as Error | null;

  return (
    <div className="apple-card overflow-hidden" data-testid="topic-proposals">
      <div className="px-5 py-3 border-b border-apple-divider/60 flex items-center gap-3">
        <Lightbulb className="h-4 w-4 text-apple-orange" />
        <div className="flex-1">
          <h3 className="text-sm font-semibold text-apple-ink">Suggested topics</h3>
          <p className="text-xs text-apple-subtext">From what your market is writing about. Accept to add to the calendar.</p>
        </div>
        <button
          onClick={() => suggest.mutate()}
          disabled={suggest.isPending}
          data-testid="suggest-topics"
          className="flex items-center gap-1.5 px-3 py-2 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input disabled:opacity-40 min-h-[44px] sm:min-h-0"
        >
          {suggest.isPending ? "Researching…" : "Suggest topics"}
        </button>
      </div>
      {error && <p className="px-5 pt-3 text-xs text-apple-red">{error.message}</p>}
      {proposals.length === 0 ? (
        <p className="px-5 py-4 text-sm text-apple-subtext">No suggestions waiting.</p>
      ) : (
        <ul>
          {proposals.map((t) => (
            <li key={t.id} className="px-5 py-3 border-b border-apple-divider/40 flex items-start gap-3" data-testid="topic-row">
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-apple-ink">{t.topic}</p>
                <p className="text-xs text-apple-subtext mt-0.5">{t.reason}</p>
                {t.source_url && (
                  <a
                    href={t.source_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-xs text-apple-blue mt-1"
                  >
                    Source <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </div>
              <button
                onClick={() => accept.mutate(t.id)}
                aria-label={`Accept ${t.topic}`}
                data-testid="topic-accept"
                className="p-2 rounded-full text-apple-green hover:bg-apple-green/10 min-h-[44px] min-w-[44px] sm:min-h-0 sm:min-w-0 flex items-center justify-center"
              >
                <Check className="h-4 w-4" />
              </button>
              <button
                onClick={() => reject.mutate(t.id)}
                aria-label={`Reject ${t.topic}`}
                data-testid="topic-reject"
                className="p-2 rounded-full text-apple-subtext hover:bg-apple-bg min-h-[44px] min-w-[44px] sm:min-h-0 sm:min-w-0 flex items-center justify-center"
              >
                <X className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
