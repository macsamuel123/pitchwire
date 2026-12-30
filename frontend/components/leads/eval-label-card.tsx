"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Target } from "lucide-react";
import { api } from "@/lib/api";
import { queryKeys } from "@/lib/query-keys";
import type { EvalLabel, Lead, PublicConfig } from "@/lib/types";

/**
 * Collect the operator's "correct answer" for a lead (M65): the tier and signal it *should* get.
 * Labelling as you review builds the eval set — no hand-editing eval/leads.jsonl.
 */
export function EvalLabelCard({ lead, config }: { lead: Lead; config: PublicConfig | undefined }) {
  const qc = useQueryClient();
  const tiers = config?.scoring.tiers.map((t) => t.label) ?? [];
  const signals = config?.signals ?? [];

  const [saved, setSaved] = useState<EvalLabel | null>(lead.eval_label ?? null);
  const [tier, setTier] = useState(saved?.expected_tier || lead.score?.tier || tiers[0] || "");
  const [signal, setSignal] = useState(
    saved?.expected_signal || lead.signal_category || signals[0]?.key || "",
  );

  const dirty = !saved || saved.expected_tier !== tier || saved.expected_signal !== signal;

  const save = useMutation({
    mutationFn: () => api.leads.setEvalLabel(lead.id, { expected_tier: tier, expected_signal: signal }),
    onSuccess: () => {
      setSaved({ expected_tier: tier, expected_signal: signal });
      qc.invalidateQueries({ queryKey: queryKeys.leads.detail(lead.id) });
    },
  });

  return (
    <div className="apple-card p-5" data-testid="eval-label-card">
      <div className="flex items-center gap-2 mb-1">
        <Target className="h-4 w-4 text-apple-blue" />
        <h3 className="text-xs font-semibold text-apple-ink uppercase tracking-wider">Eval label</h3>
        {saved && !dirty && (
          <span className="inline-flex items-center gap-1 text-[11px] text-apple-green" data-testid="eval-labelled">
            <CheckCircle2 className="h-3.5 w-3.5" /> Labelled
          </span>
        )}
      </div>
      <p className="text-xs text-apple-subtext mb-3">
        Mark the correct answer for this lead. These become the eval set that scores every model and prompt.
      </p>

      <div className="space-y-3">
        <label className="block">
          <span className="text-xs text-apple-subtext">Correct tier</span>
          <select
            value={tier}
            onChange={(e) => setTier(e.target.value)}
            data-testid="eval-tier"
            className="mt-1 w-full rounded-apple-input border border-apple-divider bg-white px-2 py-1.5 text-sm text-apple-ink"
          >
            {tiers.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </label>

        <label className="block">
          <span className="text-xs text-apple-subtext">Correct signal</span>
          <select
            value={signal}
            onChange={(e) => setSignal(e.target.value)}
            data-testid="eval-signal"
            className="mt-1 w-full rounded-apple-input border border-apple-divider bg-white px-2 py-1.5 text-sm text-apple-ink"
          >
            {signals.map((s) => (
              <option key={s.key} value={s.key}>{s.label}</option>
            ))}
          </select>
        </label>

        <button
          type="button"
          onClick={() => save.mutate()}
          disabled={!dirty || save.isPending || !tier || !signal}
          data-testid="eval-save"
          className="w-full rounded-apple-pill bg-apple-blue text-white px-4 py-1.5 text-sm font-medium disabled:opacity-40"
        >
          {save.isPending ? "Saving…" : saved ? "Update label" : "Save label"}
        </button>
      </div>
    </div>
  );
}
