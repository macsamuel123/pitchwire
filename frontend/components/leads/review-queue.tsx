"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowRight, ChevronLeft, ChevronRight, X } from "lucide-react";
import { SignalBadge } from "./signal-badge";
import { LeadCard } from "./lead-card";
import { WarmthChip } from "@/components/signals/warmth-chip";
import { StatusDot } from "@/components/ui/status-dot";
import { leadSourceLabel } from "@/components/signals/signal-kind";
import type { Lead } from "@/lib/types";

export function QueueRow({ lead, index, review }: { lead: Lead; index: number; review: () => void }) {
  const start = useRef<[number,number] | null>(null);
  const warmth = lead.warmth;
  return (
    <motion.div className="apple-card pw-row" layout="position"
      onTouchStart={e => { start.current = e.touches.length === 1 ? [e.touches[0].clientX, e.touches[0].clientY] : null; }}
      onTouchEnd={e => {
        const point = e.changedTouches[0];
        if (start.current && start.current[0] - point.clientX > 65 && Math.abs(start.current[1] - point.clientY) < 28) review();
        start.current = null;
      }}
      initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.24, delay: Math.min(index, 5) * 0.025 }}>
      <div className="pw-company">
        <span className="pw-initial" aria-hidden="true">{lead.company_name.trim().slice(0, 1)}</span>
        <div className="min-w-0">
          <Link className="font-semibold hover:text-apple-blue" href={`/leads/${lead.id}`}>{lead.company_name}</Link>
          <p className="mt-1 truncate text-xs text-apple-subtext">{lead.company_domain || leadSourceLabel(lead.source)}</p>
        </div>
      </div>
      <div className="pw-signal">
        <p className="mb-1">{lead.job_title}</p>
        <SignalBadge category={lead.signal_category} />
      </div>
      <div className="pw-warmth">
        {typeof warmth === "number" ? (
          <>
            <div className="pw-meter" aria-hidden="true">
              <motion.div initial={{ scaleX: 0 }} animate={{ scaleX: Math.max(0, Math.min(1, warmth / 100)) }}
                transition={{ duration: 0.45, ease: "easeOut" }} />
            </div>
            <WarmthChip warmth={warmth} signals={lead.signal_count} />
          </>
        ) : <span className="text-xs text-apple-subtext">Not scored</span>}
      </div>
      <button type="button" aria-label={`Review ${lead.company_name}`} onClick={review} className="pw-review">
        <span className="pw-status" data-status={lead.status}><StatusDot status={lead.status} /></span>
        <ChevronRight size={17} aria-hidden="true" />
      </button>
    </motion.div>
  );
}

interface ReviewProps {
  lead: Lead;
  close: () => void;
  previous?: () => void;
  next?: () => void;
  busy: boolean;
  error: string | undefined;
  approve: (id: number) => void;
  reject: (id: number) => void;
}

/** Native modal focus containment, including when the table is paged or filtered. */
export function ReviewSheet({ lead, previous, next, close, busy, error, approve, reject }: ReviewProps) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current!;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    dialog.showModal();
    return () => {
      dialog.close();
      document.body.style.overflow = overflow;
    };
  }, []);

  useEffect(() => {
    // A disabled pager loses focus in Chromium at either end of the queue.
    ref.current?.querySelector<HTMLButtonElement>('[aria-label="Close review"]')?.focus();
  }, [lead.id]);

  return (
    <dialog ref={ref} className="pw-dialog !mt-0" aria-label={`Review ${lead.company_name}`}
      onKeyDown={e => {
        if (e.key === "Escape") { e.preventDefault(); close(); return; }
        if (busy || e.altKey || e.metaKey || e.ctrlKey || (e.target as HTMLElement).closest("input, textarea, select, [contenteditable]")) return;
        if (e.key === "ArrowLeft") previous?.();
        if (e.key === "ArrowRight") next?.();
      }}
      onCancel={(event) => { event.preventDefault(); close(); }}
      onClick={(event) => { if (event.target === event.currentTarget) close(); }}>
      <motion.div className="pw-sheet" initial={{ x: "100%" }} animate={{ x: 0 }}
        transition={{ type: "spring", stiffness: 400, damping: 39 }}>
        <div className="flex items-center justify-between border-b border-apple-border px-5 py-3">
          <Link href={`/leads/${lead.id}`} className="inline-flex items-center gap-2 text-sm font-medium text-apple-blue">
            Open full review <ArrowRight size={16} />
          </Link>
          <button className="ml-auto p-2 disabled:opacity-30" aria-label="Previous lead" title="Previous lead (←)" disabled={!previous || busy} onClick={previous}><ChevronLeft size={18}/></button>
          <button className="mr-2 p-2 disabled:opacity-30" aria-label="Next lead" title="Next lead (→)" disabled={!next || busy} onClick={next}><ChevronRight size={18}/></button>
          <button onClick={close} aria-label="Close review" className="rounded-full bg-apple-bg p-2"><X size={18} /></button>
        </div>
        <div key={lead.id} className="overflow-y-auto pw-enter">
          <LeadCard lead={lead} onApprove={approve} onReject={reject} isLoading={busy} />
          {error && <p role="alert" className="px-5 pb-4 text-sm text-red-700">{error}</p>}
        </div>
      </motion.div>
    </dialog>
  );
}
