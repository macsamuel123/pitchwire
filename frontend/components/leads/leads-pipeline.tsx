"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Search, Plus, X, SlidersHorizontal, FileUp } from "lucide-react";
import { LeadCard } from "@/components/leads/lead-card";
import { StatCard } from "@/components/ui/stat-card";
import { AddLeadModal } from "@/components/leads/add-lead-modal";
import { ImportLeadsModal } from "@/components/leads/import-leads-modal";
import { Modal } from "@/components/ui/modal";
import { api } from "@/lib/api";
import { LEADS_PAGE_SIZE } from "@/lib/paging";
import { queryKeys } from "@/lib/query-keys";
import type { LeadStatus, ScraperRun } from "@/lib/types";

const STATUS_FILTERS: { label: string; value: LeadStatus | "ALL" }[] = [
  { label: "All",      value: "ALL"      },
  { label: "Draft",    value: "DRAFT"    },
  { label: "Approved", value: "APPROVED" },
  { label: "Rejected", value: "REJECTED" },
];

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
            <button onClick={onClose} className="text-apple-subtext hover:text-apple-ink transition-apple">
              <X className="h-4 w-4" />
            </button>
          </div>

          {/* Body — scrollable */}
          <div className="flex-1 overflow-y-auto px-6 pb-2 space-y-4">
            <div>
              <label className={labelClass}>Job Title</label>
              <input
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
              className="flex-1 flex items-center justify-center gap-2 px-4 py-2 bg-apple-blue text-white text-sm font-medium rounded-apple-input shadow-apple-button hover:bg-blue-600 transition-colors disabled:opacity-50"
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

  const [page, setPage] = useState(0);
  const { data: leadPage, isLoading: leadsLoading } = useQuery({
    queryKey: ["leads", "list", filter, page],
    queryFn: () =>
      api.leads.list({
        status: filter === "ALL" ? undefined : filter,
        offset: page * LEADS_PAGE_SIZE,
        limit: LEADS_PAGE_SIZE,
      }),
    refetchInterval: 30_000,
    placeholderData: (previous) => previous,
  });
  const leads = leadPage?.items ?? [];
  const total = leadPage?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / LEADS_PAGE_SIZE));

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
  const { data: searchRun } = useQuery({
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
    if (searchRun && !searching) {
      qc.invalidateQueries({ queryKey: ["leads"] });
      const timer = setTimeout(() => setRunId(null), 8000);
      return () => clearTimeout(timer);
    }
  }, [searchRun, searching, qc]);

  const approveMutation = useMutation({
    mutationFn: (id: number) => api.leads.approve(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["leads"] }); },
  });

  const rejectMutation = useMutation({
    mutationFn: (id: number) => api.leads.reject(id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["leads"] }); },
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2 min-h-[20px]">
          {runId !== null && (
            <span className="text-xs text-apple-subtext" data-testid="search-run-status">
              {describeRun(searchRun)}
            </span>
          )}
          {runSearchMutation.isError && (
            <span className="text-xs text-apple-red">Search failed — is the backend running?</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowSearchModal(true)}
            disabled={runSearchMutation.isPending || searching}
            className="flex-1 sm:flex-none flex items-center justify-center gap-1.5 px-4 py-2.5 bg-white border border-[#E8E8ED] text-apple-ink text-sm font-medium rounded-apple-input hover:bg-[#F5F5F7] transition-colors disabled:opacity-50 min-h-[44px] sm:min-h-0 sm:py-2"
          >
            <Search className="h-3.5 w-3.5" />
            {runSearchMutation.isPending || searching ? "Searching…" : "Run Search"}
          </button>
          <button
            onClick={() => setShowImportModal(true)}
            className="flex-1 sm:flex-none flex items-center justify-center gap-1.5 px-4 py-2.5 bg-white border border-[#E8E8ED] text-apple-ink text-sm font-medium rounded-apple-input hover:bg-[#F5F5F7] transition-colors min-h-[44px] sm:min-h-0 sm:py-2"
          >
            <FileUp className="h-3.5 w-3.5" />
            Import
          </button>
          <button
            onClick={() => setShowAddModal(true)}
            className="flex-1 sm:flex-none flex items-center justify-center gap-1.5 px-4 py-2.5 bg-apple-blue text-white text-sm font-medium rounded-apple-input shadow-apple-button hover:bg-blue-600 transition-colors min-h-[44px] sm:min-h-0 sm:py-2"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Lead
          </button>
        </div>
      </div>

      {/* Pipeline stats */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
        <StatCard label="Total"    value={stats?.total    ?? 0} />
        <StatCard label="Draft"    value={stats?.draft    ?? 0} color="orange" />
        <StatCard label="Approved" value={stats?.approved ?? 0} color="green"  />
        <StatCard label="Rejected" value={stats?.rejected ?? 0} color="red"    />
        <StatCard label="Sent"     value={stats?.sent     ?? 0} color="blue"   />
      </div>

      {/* Filter tabs */}
      <div className="flex items-center gap-1 p-1 bg-apple-surface rounded-apple-input w-fit shadow-[0_1px_4px_rgba(0,0,0,0.06)]">
        {STATUS_FILTERS.map(({ label, value }) => (
          <button
            key={value}
            onClick={() => {
              setFilter(value);
              setPage(0);
            }}
            className={`px-4 py-1.5 rounded-[10px] text-sm font-medium transition-all duration-150 ease-apple ${
              filter === value
                ? "bg-apple-blue text-white shadow-apple-button"
                : "text-apple-subtext hover:text-apple-ink"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {/* Lead cards */}
      {leadsLoading ? (
        <div className="apple-card p-12 text-center">
          <p className="text-apple-subtext text-sm">Loading leads...</p>
        </div>
      ) : (
        <AnimatePresence mode="popLayout">
          {leads.length === 0 ? (
            <motion.div
              key="empty"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              className="apple-card p-12 text-center"
            >
              <p className="text-apple-subtext text-sm">No leads yet. Add one above or run a search.</p>
            </motion.div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
              {leads.map((lead, i) => (
                <motion.div
                  key={lead.id}
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: i * 0.05, duration: 0.28, ease: [0.25, 0.46, 0.45, 0.94] }}
                >
                  <LeadCard
                    lead={lead}
                    onApprove={(id) => approveMutation.mutate(id)}
                    onReject={(id) => rejectMutation.mutate(id)}
                  />
                </motion.div>
              ))}
            </div>
          )}
        </AnimatePresence>
      )}

      {/* Paging */}
      {total > LEADS_PAGE_SIZE && (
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
