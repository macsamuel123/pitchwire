"use client";

/**
 * Automate the engager import (M51): a secret webhook link for Trigify (or any service that can
 * post JSON). New engagers then land in the feed by themselves. The link is shown once.
 */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Zap } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import type { EngagerWebhook as Hook } from "@/lib/types";

export function EngagerWebhook() {
  const qc = useQueryClient();
  const key = [...queryKeys.signals, "engager-webhook"];
  const { data: hook } = useQuery({ queryKey: key, queryFn: api.signals.engagerWebhook });
  const [shown, setShown] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const saved = (next: Hook) => {
    qc.setQueryData(key, { ...next, url: null });
    setShown(next.url);
    setCopied(false);
  };
  const create = useMutation({ mutationFn: api.signals.createEngagerWebhook, onSuccess: saved });
  const remove = useMutation({ mutationFn: api.signals.removeEngagerWebhook, onSuccess: saved });

  const copy = async () => {
    if (!shown) return;
    try {
      await navigator.clipboard.writeText(shown);
    } catch {
      /* still selectable */
    }
    setCopied(true);
  };

  return (
    <div className="space-y-2 border-t border-apple-divider pt-3" data-testid="engager-webhook">
      <div className="flex items-center gap-2">
        <Zap className="h-3.5 w-3.5 text-apple-blue" />
        <p className="text-xs font-semibold text-apple-ink">Automate it with Trigify</p>
        <span className="ml-auto text-[11px] text-apple-subtext" data-testid="webhook-state">
          {hook?.enabled ? `On (link ends …${hook.hint})${hook.last_used_at ? " · used" : " · not used yet"}` : "Off"}
        </span>
      </div>
      <p className="text-xs text-apple-subtext">
        In Trigify, add a &quot;Send to webhook&quot; step to your post-engagement workflow and paste this link. Each new
        person who engages then shows up here by themselves. Anyone with the link can add engagers, so keep it private.
      </p>
      {shown && (
        <div className="flex items-center gap-2 rounded-apple-input bg-apple-bg px-3 py-2" data-testid="webhook-url">
          <code className="min-w-0 flex-1 truncate text-[11px] text-apple-ink">{shown}</code>
          <button type="button" onClick={copy} className="flex items-center gap-1 text-xs font-medium text-apple-blue" data-testid="webhook-copy">
            <Copy className="h-3 w-3" /> {copied ? "Copied" : "Copy"}
          </button>
        </div>
      )}
      {shown && <p className="text-[11px] text-apple-orange">Copy it now: it won&apos;t be shown again.</p>}
      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => create.mutate()}
          disabled={create.isPending}
          data-testid="webhook-create"
          className="rounded-apple-pill border border-apple-divider px-3 py-1.5 text-xs font-medium text-apple-ink disabled:opacity-50"
        >
          {hook?.enabled ? "Replace link" : "Create webhook link"}
        </button>
        {hook?.enabled && (
          <button type="button" onClick={() => remove.mutate()} data-testid="webhook-remove" className="px-2 text-xs text-apple-subtext hover:text-apple-red">
            Turn off
          </button>
        )}
      </div>
      {(create.error ?? remove.error) && (
        <p className="text-xs text-apple-red">{((create.error ?? remove.error) as Error).message}</p>
      )}
    </div>
  );
}
