"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Check, ExternalLink, RotateCw, Search, X } from "lucide-react";
import { api } from "@/lib/api";
import { cn, formatDate } from "@/lib/utils";
import type { LeadResearch, ResearchBrief } from "@/lib/types";

const STATUS = {
  draft: { label: "Needs review", className: "text-apple-orange bg-apple-orange/10" },
  approved: { label: "Approved", className: "text-apple-green bg-apple-green/10" },
  rejected: { label: "Rejected", className: "text-apple-subtext bg-apple-bg" },
} as const;

function host(url: string): string {
  try {
    return new URL(url).hostname;
  } catch {
    return url;
  }
}

/**
 * The research agent's brief (M23-C8). Every claim links to the page it came from. The pitch
 * uses the brief only after a human approves it; removed claims and an edited angle are what
 * the pitch sees.
 */
export function ResearchPanel({ leadId }: { leadId: number }) {
  const qc = useQueryClient();
  const { data } = useQuery({
    queryKey: ["research", leadId],
    queryFn: () => api.leads.research(leadId),
  });
  const brief = data?.brief ?? null;
  const [removed, setRemoved] = useState<number[]>([]);
  const [angle, setAngle] = useState("");

  useEffect(() => {
    setRemoved([]);
    setAngle(brief?.angle ?? "");
  }, [brief?.id, brief?.angle]);

  const done = (updated: ResearchBrief | LeadResearch) => {
    qc.setQueryData<LeadResearch>(["research", leadId], (old) =>
      "status" in updated ? { ...old, brief: updated } : { ...old, ...updated },
    );
    qc.invalidateQueries({ queryKey: ["leads", leadId] });
  };
  const approve = useMutation({
    mutationFn: () =>
      api.leads.approveResearch(leadId, {
        removed_claims: removed,
        angle: angle !== brief?.angle ? angle : undefined,
      }),
    onSuccess: done,
  });
  const reject = useMutation({ mutationFn: () => api.leads.rejectResearch(leadId), onSuccess: done });
  const rerun = useMutation({ mutationKey: ["activity", "Researching company"], mutationFn: () => api.leads.rerunResearch(leadId), onSuccess: done });
  const start = useMutation({ mutationKey: ["activity", "Researching company"], mutationFn: () => api.leads.runResearch(leadId), onSuccess: done });
  const error = (approve.error ?? reject.error ?? rerun.error ?? start.error) as Error | null;

  if (!brief) {
    if (!data?.available) return null;
    return (
      <div className="apple-card p-5" data-testid="research-start">
        <div className="flex flex-wrap items-center gap-3">
          <BookOpen className="h-4 w-4 text-apple-blue" />
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-semibold text-apple-ink">Research this company</h3>
            <p className="text-xs text-apple-subtext">
              An agent reads their site, their postings and the web, then writes a brief where every claim links to its
              source. You review it before the pitch uses it. Nothing runs until you press the button.
            </p>
          </div>
          <button
            type="button"
            onClick={() => start.mutate()}
            disabled={start.isPending}
            data-testid="research-run"
            className="flex items-center gap-1.5 rounded-apple-pill bg-apple-blue px-4 py-2 text-xs font-medium text-white shadow-apple-button disabled:opacity-50"
          >
            <Search className="h-3.5 w-3.5" /> {start.isPending ? "Researching…" : "Research this company"}
          </button>
        </div>
        {error && <p className="mt-2 text-xs text-apple-red">{error.message}</p>}
      </div>
    );
  }
  const draft = brief.status === "draft";
  const style = STATUS[brief.status];

  return (
    <div className="apple-card p-5 space-y-4" data-testid="research-panel" data-status={brief.status}>
      <div className="flex flex-wrap items-center gap-2">
        <BookOpen className="h-4 w-4 text-apple-blue" />
        <h3 className="text-sm font-semibold text-apple-ink">Research brief</h3>
        <span className={cn("text-[10px] font-semibold px-2 py-0.5 rounded-full", style.className)} data-testid="research-status">
          {style.label}
        </span>
        {brief.partial && (
          <span className="text-[10px] font-semibold text-apple-orange" data-testid="research-partial">
            Partial: stopped at the step limit
          </span>
        )}
      </div>

      <p className="text-sm text-apple-ink">{brief.summary}</p>

      <div>
        <label htmlFor={`angle-${leadId}`} className="text-[11px] font-semibold text-apple-subtext uppercase tracking-widest">
          Angle for the pitch
        </label>
        {draft ? (
          <input
            id={`angle-${leadId}`}
            value={angle}
            onChange={(e) => setAngle(e.target.value)}
            data-testid="research-angle"
            className="mt-1 w-full text-sm text-apple-ink border border-apple-divider rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-apple-blue/30"
          />
        ) : (
          <p className="mt-1 text-sm text-apple-ink">{brief.angle}</p>
        )}
      </div>

      <div>
        <p className="text-[11px] font-semibold text-apple-subtext uppercase tracking-widest mb-2">
          Claims ({brief.claims.length - removed.length})
        </p>
        <ul className="space-y-2">
          {brief.claims.map((c, i) => {
            const isRemoved = removed.includes(i);
            return (
              <li key={i} className="flex items-start gap-2" data-testid="research-claim" data-removed={isRemoved ? "true" : "false"}>
                <div className={cn("flex-1 min-w-0", isRemoved && "opacity-40 line-through")}>
                  <p className="text-xs text-apple-ink">{c.text}</p>
                  <a
                    href={c.source_url}
                    target="_blank"
                    rel="noopener noreferrer nofollow"
                    className="text-[11px] text-apple-blue hover:underline inline-flex items-center gap-1 break-all"
                  >
                    <ExternalLink className="h-3 w-3 shrink-0" />
                    {host(c.source_url)}
                  </a>
                </div>
                {draft && (
                  <button
                    onClick={() => setRemoved((r) => (isRemoved ? r.filter((x) => x !== i) : [...r, i]))}
                    aria-label={isRemoved ? "Keep this claim" : "Remove this claim"}
                    data-testid="remove-claim"
                    className="shrink-0 text-apple-subtext hover:text-apple-red min-h-[32px] min-w-[32px] flex items-center justify-center"
                  >
                    {isRemoved ? <RotateCw className="h-3.5 w-3.5" /> : <X className="h-3.5 w-3.5" />}
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      </div>

      {brief.case_study_title && (
        <p className="text-xs text-apple-subtext">
          Lead with: <span className="text-apple-ink font-medium">{brief.case_study_title}</span>
        </p>
      )}

      <p className="text-[11px] text-apple-subtext" data-testid="research-meta">
        {brief.steps.length} steps · ${(brief.cost_micros / 1_000_000).toFixed(3)} ·{" "}
        {brief.reviewed_at ? `reviewed ${formatDate(brief.reviewed_at)}` : `researched ${formatDate(brief.created_at)}`}
      </p>

      {error && <p className="text-xs text-apple-red">{error.message}</p>}

      <div className="flex flex-wrap gap-2">
        {draft && (
          <>
            <button
              onClick={() => approve.mutate()}
              disabled={approve.isPending}
              data-testid="approve-research"
              className="flex items-center gap-1.5 px-4 py-2 bg-apple-blue text-white text-xs font-medium rounded-apple-input shadow-apple-button disabled:opacity-50 min-h-[44px] sm:min-h-0"
            >
              <Check className="h-3.5 w-3.5" />
              {approve.isPending ? "Writing pitch…" : "Approve & write pitch"}
            </button>
            <button
              onClick={() => reject.mutate()}
              disabled={reject.isPending}
              data-testid="reject-research"
              className="px-4 py-2 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input min-h-[44px] sm:min-h-0"
            >
              Reject
            </button>
          </>
        )}
        <button
          onClick={() => rerun.mutate()}
          disabled={rerun.isPending}
          data-testid="rerun-research"
          className="flex items-center gap-1.5 px-4 py-2 border border-apple-divider bg-white text-xs font-medium text-apple-ink rounded-apple-input min-h-[44px] sm:min-h-0"
        >
          <RotateCw className={cn("h-3.5 w-3.5", rerun.isPending && "animate-spin")} />
          Re-run research
        </button>
      </div>
    </div>
  );
}
