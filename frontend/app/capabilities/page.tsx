"use client";

import { useState } from "react";
import { Plus, Search } from "lucide-react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { AppleButton } from "@/components/ui/apple-button";
import { CapabilityCard } from "@/components/capabilities/capability-card";
import { AddCapabilityModal } from "@/components/capabilities/add-capability-modal";
import { api } from "@/lib/api";
import type { Capability, AssetType } from "@/lib/types";

const TYPE_FILTERS: { value: "all" | AssetType; label: string }[] = [
  { value: "all",        label: "All"         },
  { value: "case_study", label: "Case Studies" },
  { value: "dashboard",  label: "Dashboards"  },
  { value: "whitepaper", label: "Whitepapers" },
  { value: "github",     label: "GitHub"      },
];

export default function CapabilitiesPage() {
  const qc = useQueryClient();
  const [alphabetical, sort] = useState(false);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<"all" | AssetType>("all");
  const [modalOpen, setModalOpen] = useState(false);
  const [editTarget, setEditTarget] = useState<Capability | null>(null);

  const { data: capabilities = [], isLoading, isError } = useQuery({
    queryKey: ["capabilities"],
    queryFn: api.capabilities.list,
  });

  const saveMutation = useMutation({
    mutationFn: (payload: { data: Omit<Capability, "id" | "created_at">; id?: number }) =>
      payload.id
        ? api.capabilities.update(payload.id, payload.data)
        : api.capabilities.create(payload.data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["capabilities"] });
      setModalOpen(false);
      setEditTarget(null);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: api.capabilities.delete,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["capabilities"] }),
  });

  const filtered = capabilities.filter((c) => {
    const matchesSearch =
      !search ||
      c.asset_name.toLowerCase().includes(search.toLowerCase()) ||
      c.tech_tags.some((t) => t.toLowerCase().includes(search.toLowerCase()));
    const matchesType = typeFilter === "all" || c.asset_type === typeFilter;
    return matchesSearch && matchesType;
  });

  if (alphabetical) filtered.sort((a,b) => a.asset_name.localeCompare(b.asset_name));

  const handleSave = (cap: Omit<Capability, "id" | "created_at">) => {
    saveMutation.mutate({ data: cap, id: editTarget?.id });
  };

  const handleEdit = (cap: Capability) => {
    setEditTarget(cap);
    setModalOpen(true);
  };

  const handleDelete = (id: number) => {
    deleteMutation.mutate(id);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex items-end justify-between">
        <div>
          <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">Library</p>
          <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">Capabilities</h1>
          <p className="mt-1 text-sm text-apple-subtext">
            Your firm&apos;s arsenal — case studies, dashboards, and whitepapers matched to leads.
          </p>
        </div>
        <AppleButton
          variant="primary"
          onClick={() => { setEditTarget(null); setModalOpen(true); }}
        >
          <Plus className="h-4 w-4" /> Add Capability
        </AppleButton>
      </div>

      {saveMutation.isError && (
        <p className="text-xs text-apple-red">
          Failed to save — {(saveMutation.error as Error)?.message}
        </p>
      )}

      {/* Stats row */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        {[
          { label: "Total Assets",  value: capabilities.length },
          { label: "Case Studies",  value: capabilities.filter((c) => c.asset_type === "case_study").length },
          { label: "Dashboards",    value: capabilities.filter((c) => c.asset_type === "dashboard").length },
          { label: "Whitepapers",   value: capabilities.filter((c) => c.asset_type === "whitepaper").length },
        ].map(({ label, value }) => (
          <div key={label} className="apple-card px-4 py-3">
            <p className="text-2xl font-semibold text-apple-ink tabular-nums">{value}</p>
            <p className="text-xs text-apple-subtext font-medium uppercase tracking-wider mt-0.5">{label}</p>
          </div>
        ))}
      </div>

      <button className="text-sm font-medium text-apple-blue" aria-pressed={alphabetical} onClick={() => sort(!alphabetical)}>
        {filtered.length} assets · {alphabetical ? "Restore original order" : "Sort A–Z"}
      </button>
      <div className="flex flex-col sm:flex-row sm:items-center gap-3 flex-wrap">
        <div className="relative w-full sm:flex-1 sm:max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-apple-subtext pointer-events-none" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name or technology…"
            className="w-full pl-9 pr-3 py-2 rounded-apple-input bg-white border border-apple-divider text-sm text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue transition-apple"
          />
        </div>
        <div className="flex flex-wrap items-center gap-1 p-1 max-w-full bg-apple-surface rounded-apple-input shadow-[0_1px_4px_rgba(0,0,0,0.06)]">
          {TYPE_FILTERS.map(({ value, label }) => (
            <button
              key={value}
              onClick={() => setTypeFilter(value)}
              className={`px-3 py-1.5 rounded-[10px] text-xs font-medium transition-apple ${
                typeFilter === value
                  ? "bg-apple-blue text-white shadow-apple-button"
                  : "text-apple-subtext hover:text-apple-ink"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Grid */}
      {isLoading ? (
        <div className="apple-card p-16 text-center">
          <p className="text-apple-subtext text-sm">Loading capabilities…</p>
        </div>
      ) : isError ? (
        <div className="apple-card p-16 text-center">
          <p className="text-apple-red text-sm">Failed to load — is the backend running?</p>
        </div>
      ) : filtered.length === 0 ? (
        <div className="apple-card p-16 text-center">
          <p className="text-apple-subtext text-sm" data-testid="capabilities-empty">
            {capabilities.length === 0
              ? "No case studies yet. Add one, or load the ones in your config, so pitches have proof to cite."
              : search
                ? "No capabilities match your search."
                : "Nothing of this type yet."}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((cap) => (
            <CapabilityCard
              key={cap.id}
              capability={cap}
              onEdit={handleEdit}
              onDelete={handleDelete}
            />
          ))}
        </div>
      )}

      <AddCapabilityModal
        open={modalOpen}
        onClose={() => { setModalOpen(false); setEditTarget(null); }}
        onSave={handleSave}
        initial={editTarget}
      />
    </div>
  );
}
