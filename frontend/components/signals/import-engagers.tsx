"use client";

/**
 * Import people who engaged with a post (M51). Paste a CSV, such as a Trigify export or any
 * list with name and company columns; each person becomes a post-engagement signal.
 */
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { MessageCircle, X } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import { EngagerWebhook } from "./engager-webhook";

const EXAMPLE = "name,headline,company,profile url,engagement\nAlex Rivera,Head of Ops,Example Freight,https://…,comment";

export function ImportEngagers({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const [text, setText] = useState("");
  const [postUrl, setPostUrl] = useState("");
  const run = useMutation({
    mutationFn: () => api.signals.importEngagers(text, postUrl),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: queryKeys.signals });
      qc.invalidateQueries({ queryKey: ["leads"] });
    },
  });
  const result = run.data;

  return (
    <div className="apple-card space-y-3 p-5" data-testid="engagers-import">
      <div className="flex items-center gap-2">
        <MessageCircle className="h-4 w-4 text-apple-blue" />
        <h2 className="text-sm font-semibold text-apple-ink">Import people who engaged with your post</h2>
        <button type="button" onClick={onClose} aria-label="Close" className="ml-auto text-apple-subtext hover:text-apple-ink">
          <X className="h-4 w-4" />
        </button>
      </div>
      <p className="text-xs text-apple-subtext">
        Paste a CSV with a header row: a Trigify export, or any list with <b>name</b> and <b>company</b> columns.
        Headline, profile URL and engagement (like, comment, repost) are used when they are there.
      </p>
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={EXAMPLE}
        rows={6}
        data-testid="engagers-text"
        className="w-full rounded-apple-input border border-apple-divider bg-white px-3 py-2 font-mono text-xs"
      />
      <input
        value={postUrl}
        onChange={(e) => setPostUrl(e.target.value)}
        placeholder="Link to the post (optional)"
        data-testid="engagers-post-url"
        className="w-full rounded-apple-input border border-apple-divider bg-white px-3 py-2 text-xs"
      />
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => run.mutate()}
          disabled={!text.trim() || run.isPending}
          data-testid="engagers-submit"
          className="rounded-apple-pill bg-apple-blue px-4 py-2 text-xs font-medium text-white shadow-apple-button disabled:opacity-50"
        >
          {run.isPending ? "Importing…" : "Import"}
        </button>
        {run.error && <p className="text-xs text-apple-red">{(run.error as Error).message}</p>}
      </div>
      {result && (
        <div className="text-xs text-apple-subtext" data-testid="engagers-result">
          <p>
            {result.added} added, {result.duplicates} already in the feed, {result.skipped} skipped (of {result.rows} rows).
          </p>
          {result.skipped_reasons.length > 0 && (
            <ul className="mt-1 list-disc pl-4">
              {result.skipped_reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      <EngagerWebhook />
    </div>
  );
}
