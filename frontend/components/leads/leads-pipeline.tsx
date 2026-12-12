"use client";

import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Search, Plus, X, SlidersHorizontal } from "lucide-react";
import { LeadCard } from "@/components/leads/lead-card";
import { StatCard } from "@/components/ui/stat-card";
import { AddLeadModal } from "@/components/leads/add-lead-modal";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { LeadStatus } from "@/lib/types";

const STATUS_FILTERS: { label: string; value: LeadStatus | "ALL" }[] = [
  { label: "All",      value: "ALL"      },
  { label: "Draft",    value: "DRAFT"    },
  { label: "Approved", value: "APPROVED" },
  { label: "Rejected", value: "REJECTED" },
];

const COUNTRIES = [
  { value: "ca", label: "Canada" },
  { value: "us", label: "United States" },
  { value: "gb", label: "United Kingdom" },
  { value: "au", label: "Australia" },
];

const JOB_TYPES = [
  { value: "any",       label: "Any type"   },
  { value: "full_time", label: "Full-time"  },
  { value: "contract",  label: "Contract"   },
  { value: "remote",    label: "Remote"     },
];

const COMPANY_SIZES = [
  { value: "any",        label: "Any size"            },
  { value: "smb",        label: "SMB (1–200)"         },
  { value: "mid",        label: "Mid-market (200–1k)" },
  { value: "enterprise", label: "Enterprise (1k+)"    },
];

interface SearchParams {
  location:     string;
  country:      string;
  job_type:     string;
  company_size: string;
  job_title:    string;
}

function SearchModal({
  onClose,
  onRun,
  isPending,
}: {
  onClose: () => void;
  onRun: (p: SearchParams) => void;
  isPending: boolean;
}) {
  const [params, setParams] = useState<SearchParams>({
    location:     "Canada",
    country:      "ca",
    job_type:     "any",
    company_size: "any",
    job_title:    "",
  });

  const set = (key: keyof SearchParams) => (val: string) =>
    setParams((p) => ({ ...p, [key]: val }));

  const labelClass = "text-xs font-medium text-apple-subtext mb-1.5 block";
  const inputClass =
    "w-full rounded-apple-input bg-apple-bg border border-apple-divider px-3 py-2 text-sm text-apple-ink focus:outline-none focus:ring-2 focus:ring-apple-blue transition-apple";

  return (
    <>
      {/* Backdrop */}
      <motion.div
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
        className="fixed inset-0 bg-black/30 z-50 backdrop-blur-sm"
        onClick={onClose}
      />
      {/* Modal */}
      <motion.div
        initial={{ opacity: 0, scale: 0.96, y: 8 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        exit={{ opacity: 0, scale: 0.96, y: 8 }}
        transition={{ duration: 0.2, ease: [0.25, 0.46, 0.45, 0.94] }}
        className="fixed top-[5vh] left-1/2 -translate-x-1/2 z-50 w-full max-w-md px-4 sm:px-0"
      >
        <div className="apple-card shadow-2xl flex flex-col" style={{ maxHeight: "88vh", overflow: "hidden" }}>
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
            {/* Job Title */}
            <div>
              <label className={labelClass}>Job Title</label>
              <input
                value={params.job_title}
                onChange={(e) => set("job_title")(e.target.value)}
                placeholder="e.g. Data Engineer, Power BI Developer"
                className={inputClass}
              />
              <p className="text-[11px] text-apple-subtext mt-1">Overrides default queries for this run — leave blank to use saved queries</p>
            </div>

            {/* Location */}
            <div>
              <label className={labelClass}>Location</label>
              <input
                value={params.location}
                onChange={(e) => set("location")(e.target.value)}
                placeholder="e.g. Toronto, Ontario"
                className={inputClass}
              />
              <p className="text-[11px] text-apple-subtext mt-1">City, province, or &quot;Canada&quot; for nationwide</p>
            </div>

            {/* Country */}
            <div>
              <label className={labelClass}>Country</label>
              <div className="grid grid-cols-2 gap-2">
                {COUNTRIES.map(({ value, label }) => (
                  <button
                    key={value}
                    onClick={() => set("country")(value)}
                    className={cn(
                      "px-3 py-2 rounded-xl border text-sm font-medium text-left transition-apple",
                      params.country === value
                        ? "border-apple-blue bg-apple-blue/5 text-apple-blue ring-1 ring-apple-blue"
                        : "border-apple-divider bg-apple-bg text-apple-subtext hover:text-apple-ink"
                    )}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {/* Job type */}
            <div>
              <label className={labelClass}>Job Type</label>
              <div className="grid grid-cols-2 gap-2">
                {JOB_TYPES.map(({ value, label }) => (
                  <button
                    key={value}
                    onClick={() => set("job_type")(value)}
                    className={cn(
                      "px-3 py-2 rounded-xl border text-sm font-medium text-left transition-apple",
                      params.job_type === value
                        ? "border-apple-blue bg-apple-blue/5 text-apple-blue ring-1 ring-apple-blue"
                        : "border-apple-divider bg-apple-bg text-apple-subtext hover:text-apple-ink"
                    )}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {/* Company size */}
            <div>
              <label className={labelClass}>Company Size</label>
              <div className="grid grid-cols-2 gap-2">
                {COMPANY_SIZES.map(({ value, label }) => (
                  <button
                    key={value}
                    onClick={() => set("company_size")(value)}
                    className={cn(
                      "px-3 py-2 rounded-xl border text-sm font-medium text-left transition-apple",
                      params.company_size === value
                        ? "border-apple-blue bg-apple-blue/5 text-apple-blue ring-1 ring-apple-blue"
                        : "border-apple-divider bg-apple-bg text-apple-subtext hover:text-apple-ink"
                    )}
                  >
                    {label}
                  </button>
                ))}
              </div>
              <p className="text-[11px] text-apple-subtext mt-1">Filters by company size signals in job descriptions</p>
            </div>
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
      </motion.div>
    </>
  );
}

export function LeadsPipeline() {
  const [filter, setFilter] = useState<LeadStatus | "ALL">("ALL");
  const [showAddModal, setShowAddModal] = useState(false);
  const [showSearchModal, setShowSearchModal] = useState(false);
  const qc = useQueryClient();

  const { data: leads = [], isLoading: leadsLoading } = useQuery({
    queryKey: ["leads", filter],
    queryFn: () => api.leads.list(filter === "ALL" ? undefined : filter),
    refetchInterval: 30_000,
  });

  const { data: stats } = useQuery({
    queryKey: ["leads", "stats"],
    queryFn: api.leads.stats,
    refetchInterval: 30_000,
  });

  const [searchResult, setSearchResult] = useState<{ created: number; irrelevant: number } | null>(null);

  const runSearchMutation = useMutation({
    mutationFn: (params: SearchParams) =>
      api.scraper.run({ location: params.location, country: params.country, job_type: params.job_type, keywords: params.job_title || undefined }),
    onSuccess: (res) => {
      setSearchResult({ created: res.created, irrelevant: res.irrelevant ?? 0 });
      setShowSearchModal(false);
      qc.invalidateQueries({ queryKey: ["leads"] });
      setTimeout(() => setSearchResult(null), 6000);
    },
  });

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
          {searchResult && (
            <span className="text-xs text-apple-subtext">
              {searchResult.created > 0
                ? `✓ ${searchResult.created} new lead${searchResult.created > 1 ? "s" : ""} found · ${searchResult.irrelevant} irrelevant filtered`
                : "No new leads this cycle"}
            </span>
          )}
          {runSearchMutation.isError && (
            <span className="text-xs text-apple-red">Search failed — is the backend running?</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setShowSearchModal(true)}
            disabled={runSearchMutation.isPending}
            className="flex-1 sm:flex-none flex items-center justify-center gap-1.5 px-4 py-2.5 bg-white border border-[#E8E8ED] text-apple-ink text-sm font-medium rounded-apple-input hover:bg-[#F5F5F7] transition-colors disabled:opacity-50 min-h-[44px] sm:min-h-0 sm:py-2"
          >
            <Search className="h-3.5 w-3.5" />
            {runSearchMutation.isPending ? "Searching…" : "Run Search"}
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
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <StatCard label="Total"    value={stats?.total    ?? 0} />
        <StatCard label="Draft"    value={stats?.draft    ?? 0} color="orange" />
        <StatCard label="Approved" value={stats?.approved ?? 0} color="green"  />
        <StatCard label="Rejected" value={stats?.rejected ?? 0} color="red"    />
        <StatCard label="Filtered" value={stats?.filtered ?? 0} color="default" />
        <StatCard label="Sent"     value={stats?.sent     ?? 0} color="blue"   />
      </div>

      {/* Filter tabs */}
      <div className="flex items-center gap-1 p-1 bg-apple-surface rounded-apple-input w-fit shadow-[0_1px_4px_rgba(0,0,0,0.06)]">
        {STATUS_FILTERS.map(({ label, value }) => (
          <button
            key={value}
            onClick={() => setFilter(value)}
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

      <AnimatePresence>
        {showSearchModal && (
          <SearchModal
            onClose={() => setShowSearchModal(false)}
            onRun={(p) => runSearchMutation.mutate(p)}
            isPending={runSearchMutation.isPending}
          />
        )}
      </AnimatePresence>

      {showAddModal && (
        <AddLeadModal
          onClose={() => setShowAddModal(false)}
          onCreated={() => {
            qc.invalidateQueries({ queryKey: ["leads"] });
            setShowAddModal(false);
          }}
        />
      )}
    </div>
  );
}
