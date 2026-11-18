"use client";

import { useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { X, Plus } from "lucide-react";
import { AppleButton } from "@/components/ui/apple-button";
import { cn } from "@/lib/utils";
import type { Capability, AssetType, SignalCategory } from "@/lib/types";

interface AddCapabilityModalProps {
  open: boolean;
  onClose: () => void;
  onSave: (cap: Omit<Capability, "id" | "created_at">) => void;
  initial?: Capability | null;
}

const ASSET_TYPES: { value: AssetType; label: string }[] = [
  { value: "case_study", label: "Case Study" },
  { value: "dashboard",  label: "Dashboard"  },
  { value: "whitepaper", label: "Whitepaper" },
  { value: "github",     label: "GitHub Repo"},
  { value: "other",      label: "Other"      },
];

const SIGNAL_CATEGORIES: { value: SignalCategory; label: string }[] = [
  { value: "FABRIC_TRANSITION", label: "Fabric Transition" },
  { value: "IOT_EDGE",          label: "IoT Edge"          },
  { value: "GOVERNANCE_GAP",    label: "Governance Gap"    },
  { value: "GENERAL_MSFT",      label: "General Microsoft" },
];

const inputClass = "w-full rounded-apple-input bg-apple-bg border border-apple-divider px-3 py-2 text-sm text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue focus:border-transparent transition-apple";

export function AddCapabilityModal({ open, onClose, onSave, initial }: AddCapabilityModalProps) {
  const [form, setForm] = useState({
    asset_name: initial?.asset_name ?? "",
    description: initial?.description ?? "",
    asset_type: (initial?.asset_type ?? "case_study") as AssetType,
    url: initial?.url ?? "",
    client_industry: initial?.client_industry ?? "",
    duration_weeks: initial?.duration_weeks ?? undefined as number | undefined,
    tech_tags_raw: initial?.tech_tags.join(", ") ?? "",
    signal_match: initial?.signal_match ?? [] as SignalCategory[],
  });

  const toggleSignal = (s: SignalCategory) => {
    setForm((f) => ({
      ...f,
      signal_match: f.signal_match.includes(s)
        ? f.signal_match.filter((x) => x !== s)
        : [...f.signal_match, s],
    }));
  };

  const handleSave = () => {
    if (!form.asset_name.trim()) return;
    onSave({
      asset_name: form.asset_name,
      description: form.description,
      asset_type: form.asset_type,
      url: form.url,
      client_industry: form.client_industry,
      duration_weeks: form.duration_weeks,
      tech_tags: form.tech_tags_raw.split(",").map((t) => t.trim()).filter(Boolean),
      signal_match: form.signal_match,
    });
    onClose();
  };

  return (
    <AnimatePresence>
      {open && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/30 z-50 backdrop-blur-sm"
            onClick={onClose}
          />
          <motion.div
            initial={{ opacity: 0, scale: 0.96, y: 16 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 16 }}
            transition={{ duration: 0.22, ease: [0.25, 0.46, 0.45, 0.94] }}
            className="fixed top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 z-50 w-full max-w-lg max-h-[90vh] overflow-y-auto"
          >
            <div className="apple-card p-6 shadow-2xl">
              <div className="flex items-center justify-between mb-5">
                <h3 className="text-base font-semibold text-apple-ink">
                  {initial ? "Edit Capability" : "Add Capability"}
                </h3>
                <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-apple-bg text-apple-subtext transition-apple">
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="space-y-4">
                <div>
                  <label className="text-xs font-medium text-apple-subtext mb-1 block">Asset Name *</label>
                  <input
                    value={form.asset_name}
                    onChange={(e) => setForm((f) => ({ ...f, asset_name: e.target.value }))}
                    placeholder="e.g. Retail Fabric Transition"
                    className={inputClass}
                  />
                </div>

                <div>
                  <label className="text-xs font-medium text-apple-subtext mb-1 block">Description</label>
                  <textarea
                    value={form.description}
                    onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
                    placeholder="What does this asset demonstrate?"
                    rows={3}
                    className={cn(inputClass, "resize-none")}
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-xs font-medium text-apple-subtext mb-1 block">Asset Type</label>
                    <select
                      value={form.asset_type}
                      onChange={(e) => setForm((f) => ({ ...f, asset_type: e.target.value as AssetType }))}
                      className={inputClass}
                    >
                      {ASSET_TYPES.map(({ value, label }) => (
                        <option key={value} value={value}>{label}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="text-xs font-medium text-apple-subtext mb-1 block">Industry</label>
                    <input
                      value={form.client_industry}
                      onChange={(e) => setForm((f) => ({ ...f, client_industry: e.target.value }))}
                      placeholder="e.g. Retail"
                      className={inputClass}
                    />
                  </div>
                </div>

                <div>
                  <label className="text-xs font-medium text-apple-subtext mb-1 block">Asset URL</label>
                  <input
                    value={form.url}
                    onChange={(e) => setForm((f) => ({ ...f, url: e.target.value }))}
                    placeholder="https://your-site.com/case-studies/..."
                    className={inputClass}
                  />
                </div>

                <div>
                  <label className="text-xs font-medium text-apple-subtext mb-1 block">Tech Tags (comma-separated)</label>
                  <input
                    value={form.tech_tags_raw}
                    onChange={(e) => setForm((f) => ({ ...f, tech_tags_raw: e.target.value }))}
                    placeholder="Microsoft Fabric, Power BI, OneLake"
                    className={inputClass}
                  />
                </div>

                <div>
                  <label className="text-xs font-medium text-apple-subtext mb-2 block">Signal Match</label>
                  <div className="flex flex-wrap gap-2">
                    {SIGNAL_CATEGORIES.map(({ value, label }) => (
                      <button
                        key={value}
                        type="button"
                        onClick={() => toggleSignal(value)}
                        className={cn(
                          "px-3 py-1 rounded-full text-xs font-medium transition-apple border",
                          form.signal_match.includes(value)
                            ? "bg-apple-blue text-white border-apple-blue"
                            : "bg-apple-bg text-apple-subtext border-apple-divider hover:text-apple-ink"
                        )}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              <div className="flex justify-end gap-2 mt-6 pt-4 border-t border-apple-divider/50">
                <AppleButton variant="ghost" size="sm" onClick={onClose}>Cancel</AppleButton>
                <AppleButton variant="primary" size="sm" onClick={handleSave} disabled={!form.asset_name.trim()}>
                  <Plus className="h-3.5 w-3.5" /> {initial ? "Save Changes" : "Add Capability"}
                </AppleButton>
              </div>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}
