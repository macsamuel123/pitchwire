"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Search, Plus, X, ArrowRight, SlidersHorizontal, FileUp } from "lucide-react";
import { QueueRow, ReviewSheet } from "./review-queue";
import { AddLeadModal } from "@/components/leads/add-lead-modal";
import { ImportLeadsModal } from "@/components/leads/import-leads-modal";
import { Modal } from "@/components/ui/modal";
import { api } from "@/lib/api";
import { LEADS_PAGE_SIZE } from "@/lib/paging";
import { queryKeys } from "@/lib/query-keys";
import type { LeadStatus, ScraperRun } from "@/lib/types";

const STATUS_FILTERS = [
  { label: "All", value: "ALL", count: "total" },
  { label: "Draft", value: "DRAFT", count: "draft" },
  { label: "Approved", value: "APPROVED", count: "approved" },
  { label: "Rejected", value: "REJECTED", count: "rejected" },
  { label: "Sent", value: "SENT", count: "sent" },
] as const;

interface SearchParams {
  job_title: string;
}

function SearchModal({
  open,
  onClose,
  onRun,
  isPending,
}: {
  open: boolean;
  onClose: () => void;
  onRun: (p: SearchParams) => void;
  isPending: boolean;
}) {
  const [params, setParams] = useState<SearchParams>({ job_title: "" });

  const labelClass = "text-xs font-medium text-apple-subtext mb-1.5 block";
  const inputClass =
    "w-full rounded-apple-input bg-apple-bg border border-apple-divider px-3 py-2 text-sm text-apple-ink focus:outline-none focus:ring-2 focus:ring-apple-blue transition-apple";

  return (
    <Modal open={open} onClose={onClose} label="Search settings" maxWidth="max-w-md">
        <div className="apple-card shadow-2xl flex flex-col" style={{ maxHeight: "calc(100dvh - 2rem)", overflow: "hidden" }}>
          {/* Header — fixed, never scrolls */}
          <div className="flex items-center justify-between px-6 pt-6 pb-4 flex-shrink-0">
            <div className="flex items-center gap-2">
              <SlidersHorizontal className="h-4 w-4 text-apple-blue" />
              <h3 className="text-base font-semibold text-apple-ink">Search Settings</h3>
            </div>
            <button aria-label="Close search settings" onClick={onClose} className="text-apple-subtext hover:text-apple-ink transition-apple">
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Body — scrollable */}
          <div className="flex-1 overflow-y-auto px-6 pb-2 space-y-4">
            <div>
              <label htmlFor="lead-job-title" className={labelClass}>Job Title</label>
              <input
                id="lead-job-title"
                value={params.job_title}
                onChange={(e) => setParams({ job_title: e.target.value })}
                placeholder="Leave blank to use your saved queries"
                className={inputClass}
              />
              <p className="text-[11px] text-apple-subtext mt-1">Replaces the saved queries for this run only</p>
            </div>
            <p className="text-xs text-apple-subtext">
              Regions, job sources and filters come from your signals config. The search runs in
              the background; new leads appear here when it finishes.
            </p>
          </div>

          {/* Footer — fixed, never scrolls */}
          <div className="flex items-center gap-2 px-6 py-4 border-t border-apple-divider/60 flex-shrink-0">
            <button
              onClick={onClose}
              className="flex-1 px-4 py-2 border border-apple-divider bg-apple-bg text-apple-ink text-sm font-medium rounded-apple-input hover:bg-apple-surface transition-apple"
            >
              Cancel
            </button>
            <button
              onClick={() => onRun(params)}
              disabled={isPending}
              className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-apple-blue text-white text-sm font-medium rounded-apple-input shadow-apple-button hover:bg-apple-blue-hover transition-colors disabled:opacity-50"
            >
              <Search className="h-3.5 w-3.5" />
              {isPending ? "Searching…" : "Run Search"}
            </button>
          </div>
        </div>
    </Modal>
  );
}

const RUN_POLL_MS = 2_000;

function describeRun(run: ScraperRun | undefined): string {
  if (!run || run.status === "queued" || run.status === "running") return "Searching…";
  const created = run.counts.created ?? 0;
  if (run.status === "budget_exceeded") {
    return `Search stopped at a spending cap · ${created} new lead${created === 1 ? "" : "s"}`;
  }
  if (run.status === "failed") return "Search failed — check the backend logs";
  if (run.warnings.length > 0) return run.warnings[0];
  const filtered = (run.counts.gated ?? 0) + (run.counts.excluded ?? 0);
  return created > 0
    ? `✓ ${created} new lead${created === 1 ? "" : "s"} found · ${filtered} filtered by the noise gate`
    : "No new leads this run";
}

export function LeadsPipeline() {
  const [filter, setFilter] = useState<LeadStatus | "ALL">("ALL");
  const [showAddModal, setShowAddModal] = useState(false);
  const [showSearchModal, setShowSearchModal] = useState(false);
  const [showImportModal, setShowImportModal] = useState(false);
  const qc = useQueryClient();

  const [selected, select] = useState<number | null>(null);
  const [firstDraft, setFirstDraft] = useState(false);
  const [notice, setNotice] = useState("");
  const [term, setTerm] = useState("");
  const [ranked, setRanked] = useState(false);
  const [page, setPage] = useState(0);
  const { data: leadPage, isLoading: leadsLoading, isError, refetch } = useQuery({
    queryKey: ["leads", "list", filter, page],
    queryFn: () =>
      api.leads.list({
        status: filter === "ALL" ? undefined : filter,
        offset: page * LEADS_PAGE_SIZE,
        limit: LEADS_PAGE_SIZE,
      }),
    refetchInterval: 30_000,
  });
  const leads = leadPage?.items ?? [];
  const total = leadPage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / LEADS_PAGE_SIZE));

  // An approval or rejection can remove the last result on the current page.
  useEffect(() => {
    if (leadPage && page >= pageCount) setPage(pageCount - 1);
  }, [leadPage, page, pageCount]);

  const { data: stats } = useQuery({
    queryKey: ["leads", "stats"],
    queryFn: api.leads.stats,
    refetchInterval: 30_000,
  });

  const [runId, setRunId] = useState<number | null>(null);

  const runSearchMutation = useMutation({
    mutationFn: (params: SearchParams) =>
      api.scraper.run(params.job_title.trim() || undefined),
    onSuccess: (res) => {
      setRunId(res.run_id);
      setShowSearchModal(false);
    },
  });

  // The search runs in the background: poll its status until it finishes.
  const { data: searchRun, isError: runError } = useQuery({
    queryKey: queryKeys.scraper.run(runId ?? 0),
    queryFn: () => api.scraper.getRun(runId as number),
    enabled: runId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "running" || !status ? RUN_POLL_MS : false;
    },
  });
  const searching = searchRun?.status === "queued" || searchRun?.status === "running";

  useEffect(() => {
    const report = (detail: boolean) => window.dispatchEvent(new CustomEvent("pw-search", { detail }));
    report(searching && !runError);
    return () => { report(false); };
  }, [searching, runError]);

  useEffect(() => {
    if (searchRun && !searching) {
      qc.invalidateQueries({ queryKey: ["leads"] });
      const timer = setTimeout(() => setRunId(null), 8000);
      return () => clearTimeout(timer);
    }
  }, [searchRun, searching, qc]);

  const decision = useMutation({
    mutationFn: ({ id, approve }: { id: number; approve: boolean }) =>
      approve ? api.leads.approve(id) : api.leads.reject(id),
    onSuccess: async (_, { approve }) => {
      select(null);
      setNotice(approve ? "Lead approved. No email sent." : "Lead rejected.");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["leads"] }),
        qc.invalidateQueries({ queryKey: queryKeys.overview }),
      ]);
    },
  });

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 4000);
    return () => clearTimeout(timer);
  }, [notice]);

  useEffect(() => {
    if (!firstDraft || (!leadPage && !isError)) return;
    setFirstDraft(false);
    const first = leadPage?.items[0];
    if (first?.status === "DRAFT") select(first.id);
  }, [firstDraft, leadPage, isError]);

  const current = leads.find(lead => lead.id === selected);
  const visible = leads.filter(lead =>
    [lead.company_name, lead.job_title, lead.company_domain].some(value =>
      value?.toLowerCase().includes(term.trim().toLowerCase())
    )
  );
  if (ranked) visible.sort((a, b) => (b.warmth ?? -1) - (a.warmth ?? -1));

  const position = visible.findIndex(lead => lead.id === selected);
  function step(offset: number) {
    const next = visible[position + offset];
    if (next && !decision.isPending) {
      decision.reset();
      select(next.id);
    }
  }
  function changeFilter(value: LeadStatus | "ALL") {
    setFilter(value);
    setFirstDraft(false);
    setTerm("");
    setPage(0);
  }

  return (
    <div className="space-y-6">
      <div className="pw-lead-head">
        <h1>Lead Pipeline</h1>
        <p>{stats ? `${stats.draft} ${stats.draft === 1 ? "lead is" : "leads are"} awaiting review.` : "Review buying signals and pitches."}</p>
        <div className="pw-actions">
          <motion.button className="bg-apple-blue text-white" whileTap={{ scale: 0.96 }}
            disabled={!stats?.draft || firstDraft || decision.isPending}
            onClick={() => {
              decision.reset();
              changeFilter("DRAFT");
              setFirstDraft(true);
            }}>
            Review drafts <ArrowRight size={16} />
          </motion.button>
          <motion.button className="border border-apple-border bg-white" whileTap={{ scale: 0.96 }}
            onClick={() => setShowSearchModal(true)} disabled={runSearchMutation.isPending || searching}>
            <Search size={16} />{runSearchMutation.isPending || searching ? "Searching…" : "Run Search"}
          </motion.button>
        </div>
        <div role="status" className="mt-2 empty:hidden">
          {runId !== null && (
            <span className="text-xs text-apple-subtext" data-testid="search-run-status">
              {runError ? "Status unavailable. Retrying…" : describeRun(searchRun)}
              {searchRun && !runError && <span className="mt-1 block tabular-nums">
                {searchRun.status.replaceAll("_", " ")} · {searchRun.sources_run.length} sources · {searchRun.counts.created ?? 0} created
              </span>}
            </span>
          )}
          {runSearchMutation.isError && (
            <span className="text-xs text-apple-red">Search failed — is the backend running?</span>
          )}
        </div>
      </div>
      <div className="pw-tools">
        <div role="group" aria-label="Filter leads by status" className="pw-segments">
          {STATUS_FILTERS.map(({ label, value, count }) => (
            <button key={value} aria-label={label} aria-pressed={filter === value} onClick={() => changeFilter(value)}>
              {filter === value && (
                <motion.span layoutId="lead-filter" className="absolute inset-0 rounded-full bg-white shadow-sm"
                  transition={{ type: "spring", stiffness: 430, damping: 35 }} />
              )}
              <span className="relative">{label}</span>
              <motion.span className="relative tabular-nums text-xs" key={stats?.[count] ?? "-"}
                initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }}>
                {stats?.[count] ?? "—"}
              </motion.span>
            </button>
          ))}
        </div>
        <div className="pw-controls">
          <input aria-label="Search this page" type="search" placeholder="Search this page"
            value={term} onChange={event => setTerm(event.target.value)} />
          <button aria-pressed={ranked} title="Sort this page by warmth" onClick={() => setRanked(!ranked)}>
            <SlidersHorizontal size={15} />Warmth
          </button>
          <button onClick={() => setShowImportModal(true)}><FileUp size={15} />Import</button>
          <button onClick={() => setShowAddModal(true)}><Plus size={16} />Add Lead</button>
        </div>
      </div>

      <AnimatePresence>
        {notice && (
          <motion.div key="notice" role="status" className="pw-notice" initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>{notice}</motion.div>
        )}
      </AnimatePresence>
      {current && (
          <ReviewSheet key="review" lead={current}
            previous={position > 0 ? () => step(-1) : undefined}
            next={position >= 0 && position + 1 < visible.length ? () => step(1) : undefined} close={() => select(null)}
            busy={decision.isPending} error={decision.error?.message}
            approve={id => decision.mutate({ id, approve: true })}
            reject={id => decision.mutate({ id, approve: false })} />
      )}

      {/* Lead cards */}
      {isError && (
        <div role="alert" className="apple-card-flat flex items-center justify-between gap-3 p-4 text-sm">
          {leadPage ? "Could not refresh leads. Showing saved results." : "Could not load leads."}
          <button onClick={() => refetch()} className="shrink-0 p-2 font-medium text-apple-blue">
            Try again
          </button>
        </div>
      )}
      {leadsLoading || (leadPage && page >= pageCount) ? (
        <div data-testid="page-loading" aria-busy="true" className="space-y-3">
          <p role="status" className="sr-only">Loading leads...</p>
          {[1,2,3,4].map(n => <div className="h-20 rounded-2xl" key={n}/>)}
        </div>
      ) : !leadPage ? null : (
        <AnimatePresence mode="popLayout">
          {leads.length === 0 ? (
            <motion.div
              key="empty"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="apple-card p-12 text-center"
            >
              {filter === "ALL" ? (
                <p className="text-apple-subtext text-sm">No leads yet. Add one above or run a search.</p>
              ) : (
                <>
                  <p className="text-sm font-medium">No {filter.toLowerCase()} leads</p>
                  <button className="mt-2 p-2 text-sm font-medium text-apple-blue"
                    onClick={() => { setFilter("ALL"); setPage(0); }}>
                    View all leads
                  </button>
                </>
              )}
            </motion.div>
          ) : (
            <div className="pw-queue">
              <div className="pw-row pw-label" aria-hidden="true">
                <span>Company</span><span>Buying signal</span><span>Warmth</span><span>Status</span>
              </div>
              {visible.map((lead, index) => (
                <QueueRow key={lead.id} lead={lead} index={index} review={() => {
                  if (!decision.isPending) {
                    decision.reset();
                    select(lead.id);
                  }
                }} />
              ))}
              {!visible.length && (
                <button className="w-full py-10 text-sm text-apple-blue" onClick={() => setTerm("")}>
                  No matches on this page. Clear search
                </button>
              )}
            </div>
          )}
        </AnimatePresence>
      )}

      {/* Paging */}
      {page < pageCount && total > LEADS_PAGE_SIZE && (
        <div className="flex items-center justify-between gap-3" data-testid="lead-pager">
          <button
            onClick={() => setPage((p) => Math.max(0, p - 1))}
            disabled={page === 0}
            className="px-4 py-2 min-h-[44px] sm:min-h-0 border border-apple-divider bg-white text-sm font-medium text-apple-ink rounded-apple-input disabled:opacity-40"
          >
            Previous
          </button>
          <span className="text-xs text-apple-subtext" data-testid="lead-page-label">
            Page {page + 1} of {pageCount} · {total} leads
          </span>
          <button
            onClick={() => setPage((p) => Math.min(pageCount - 1, p + 1))}
            disabled={page >= pageCount - 1}
            className="px-4 py-2 min-h-[44px] sm:min-h-0 border border-apple-divider bg-white text-sm font-medium text-apple-ink rounded-apple-input disabled:opacity-40"
          >
            Next
          </button>
        </div>
      )}

      <SearchModal
        open={showSearchModal}
        onClose={() => setShowSearchModal(false)}
        onRun={(p) => runSearchMutation.mutate(p)}
        isPending={runSearchMutation.isPending}
      />

      <ImportLeadsModal
        open={showImportModal}
        onClose={() => setShowImportModal(false)}
        onImported={() => qc.invalidateQueries({ queryKey: ["leads"] })}
      />

      <AddLeadModal
        open={showAddModal}
        onClose={() => setShowAddModal(false)}
        onCreated={() => {
          qc.invalidateQueries({ queryKey: ["leads"] });
          setShowAddModal(false);
        }}
      />
    </div>
  );
}
