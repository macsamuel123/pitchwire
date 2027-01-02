"use client";

import { useEffect, useState } from "react";
import { animate, motion, useReducedMotion } from "framer-motion";
import type { PipelineStats, SpendSummary } from "@/lib/types";
import { formatMicros } from "@/lib/utils";

export function Count({ value }: { value: number }) {
  const reduce = useReducedMotion();
  const [shown, set] = useState(value);
  useEffect(() => {
    if (reduce) { set(value); return; }
    const animation = animate(0, value, { duration: .48, ease: "easeOut", onUpdate: n => set(Math.round(n)) });
    return () => animation.stop();
  }, [value, reduce]);
  return <span aria-label={String(value)} className="tabular-nums">{shown}</span>;
}

export function Activity({ stats }: { stats: PipelineStats }) {
  const [index, set] = useState(0);
  const reduce = useReducedMotion();
  const metrics = [
    { label: "Reviewed", count: stats.approved + stats.rejected + stats.sent, color: "rgb(var(--accent-rgb))", description: "Approved, rejected or sent" },
    { label: "Accepted", count: stats.approved + stats.sent, color: "#0aaf89", description: "Approved or already sent" },
    { label: "Sent", count: stats.sent, color: "#a177ed", description: "Pitch sent" },
  ];
  const selected = metrics[index];
  const share = (n: number) => stats.total ? n / stats.total : 0;
  return <section className="pw-activity" aria-label="Pipeline activity">
    <svg viewBox="0 0 128 128" aria-hidden="true" width="136">
      {metrics.map(({count,color,label},i) => {
        const radius = 57 - i * 14;
        return <g key={label} fill="none" stroke={color} strokeWidth="10" transform="rotate(-90 64 64)">
          <circle cx="64" cy="64" r={radius} opacity=".13"/>
          {count > 0 && <motion.circle cx="64" cy="64" r={radius} strokeLinecap="round"
            initial={{pathLength: 0}} animate={{pathLength: share(count), opacity: i === index ? 1 : .62}}
            transition={{duration: reduce ? 0 : .65, ease: "easeOut"}}/>}
        </g>;
      })}
    </svg>
    <div aria-live="polite">
      <h2 className="font-semibold">{selected.label}</h2>
      <p className="text-4xl font-semibold tracking-tighter my-1"><Count value={selected.count}/> <span className="text-lg text-apple-subtext">of {stats.total}</span></p>
      <p className="text-xs text-apple-subtext">{selected.description}</p>
    </div>
    <div className="pw-legend">
      {metrics.map(({count,color,label},i) => <button key={label} onClick={() => set(i)} aria-pressed={i === index}>
        <span style={{background:color}}/>{label}<strong>{stats.total ? Math.round(100 * share(count)) + "%" : "—"}</strong>
      </button>)}
    </div>
  </section>;
}

export function SpendChart({ data }: { data: SpendSummary }) {
  const [fraction, set] = useState(false);
  const [feature, inspect] = useState("");
  const items = [...data.by_feature].sort((a,b) => b.micros - a.micros);
  const total = items.reduce((sum,item) => sum + item.micros, 0);
  if (!items.length) return <p className="p-6 text-sm text-apple-subtext">No LLM calls yet.</p>;
  const current = items.find(item => item.feature === feature) ?? items[0];
  const percent = (n: number) => total ? (n / total * 100).toFixed(1) + "%" : "—";
  return <div className="p-5 space-y-4">
    <div className="flex justify-between gap-3 items-center flex-wrap">
      <div aria-live="polite">
        <p className="text-xs text-apple-subtext">Selected · {current.feature.replaceAll("_", " ")}</p>
        <p className="text-2xl font-semibold tracking-tight">{formatMicros(current.micros)} <span className="text-sm text-apple-subtext">{percent(current.micros)}</span></p>
      </div>
      <div className="flex bg-apple-bg p-1 rounded-full">
        {["Cost","Share"].map((label,i) => <button key={label} aria-pressed={fraction === !!i}
          onClick={() => set(!!i)} className="rounded-full px-3 py-1 text-xs aria-pressed:bg-white aria-pressed:shadow-sm">{label}</button>)}
      </div>
    </div>
    {items.map(({feature,micros}) => <button key={feature} onFocus={() => inspect(feature)} onPointerEnter={() => inspect(feature)}
      onClick={() => inspect(feature)} className="block w-full text-left text-sm" aria-pressed={current.feature === feature}>
      <span className="flex justify-between gap-2"><span className="truncate">{feature}</span><span className="tabular-nums">{fraction ? percent(micros) : formatMicros(micros)}</span></span>
      <span className="block bg-apple-bg h-2 mt-2 rounded-full">
        <span className="block h-full rounded-full bg-apple-blue transition-all duration-300 origin-left"
          style={{width: (100 * micros / ((fraction ? total : items[0].micros) || 1)) + "%", opacity: current.feature === feature ? 1 : .42, animation: "grow-meter .6s ease-out"}}/>
      </span>
    </button>)}
  </div>;
}
