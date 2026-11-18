"use client";

import { ExternalLink, FileText, BarChart3, BookOpen, Github, Layers, Pencil, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Capability, AssetType } from "@/lib/types";

const TYPE_CONFIG: Record<AssetType, { icon: typeof FileText; label: string; color: string; bg: string }> = {
  case_study: { icon: FileText,  label: "Case Study", color: "text-violet-600", bg: "bg-violet-50" },
  dashboard:  { icon: BarChart3, label: "Dashboard",  color: "text-cyan-600",   bg: "bg-cyan-50"   },
  whitepaper: { icon: BookOpen,  label: "Whitepaper", color: "text-amber-600",  bg: "bg-amber-50"  },
  github:     { icon: Github,    label: "GitHub",     color: "text-slate-600",  bg: "bg-slate-50"  },
  other:      { icon: Layers,    label: "Other",      color: "text-blue-600",   bg: "bg-blue-50"   },
};

interface CapabilityCardProps {
  capability: Capability;
  onEdit: (cap: Capability) => void;
  onDelete: (id: number) => void;
}

export function CapabilityCard({ capability: cap, onEdit, onDelete }: CapabilityCardProps) {
  const { icon: Icon, label, color, bg } = TYPE_CONFIG[cap.asset_type];

  return (
    <div className="apple-card p-5 flex flex-col gap-3 transition-apple hover:shadow-apple-card-hover group">
      {/* Header */}
      <div className="flex items-start justify-between gap-2">
        <div className={`h-9 w-9 rounded-xl ${bg} flex items-center justify-center flex-shrink-0`}>
          <Icon className={`h-4.5 w-4.5 ${color}`} />
        </div>
        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-apple">
          <button
            onClick={() => onEdit(cap)}
            className="p-1.5 rounded-lg hover:bg-apple-bg text-apple-subtext hover:text-apple-ink transition-apple"
            title="Edit"
          >
            <Pencil className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => onDelete(cap.id)}
            className="p-1.5 rounded-lg hover:bg-apple-red/10 text-apple-subtext hover:text-apple-red transition-apple"
            title="Delete"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Content */}
      <div className="flex-1">
        <div className="flex items-center gap-2 mb-1">
          <span className={`text-[10px] font-semibold uppercase tracking-wider ${color}`}>{label}</span>
          {cap.duration_weeks && (
            <span className="text-[10px] text-apple-subtext">{cap.duration_weeks}w project</span>
          )}
        </div>
        <h3 className="text-sm font-semibold text-apple-ink leading-snug mb-1.5">{cap.asset_name}</h3>
        <p className="text-xs text-apple-subtext leading-relaxed line-clamp-3">{cap.description}</p>
      </div>

      {/* Tags */}
      <div className="flex flex-wrap gap-1">
        {cap.tech_tags.slice(0, 4).map((tag) => (
          <span
            key={tag}
            className="inline-flex items-center rounded-full bg-apple-bg px-2 py-0.5 text-[10px] font-medium text-apple-ink ring-1 ring-inset ring-apple-divider"
          >
            {tag}
          </span>
        ))}
        {cap.tech_tags.length > 4 && (
          <span className="text-[10px] text-apple-subtext">+{cap.tech_tags.length - 4}</span>
        )}
      </div>

      {/* Footer */}
      <div className="pt-2 border-t border-apple-divider/50">
        <a
          href={cap.url}
          target="_blank"
          rel="noopener noreferrer"
          className="flex items-center gap-1 text-xs text-apple-blue hover:text-apple-blue-hover transition-apple"
        >
          <ExternalLink className="h-3 w-3" />
          View asset
        </a>
      </div>
    </div>
  );
}
