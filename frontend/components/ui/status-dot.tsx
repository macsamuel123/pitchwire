import { cn } from "@/lib/utils";
import type { LeadStatus } from "@/lib/types";

const statusConfig: Record<LeadStatus, { dot: string; label: string; text: string }> = {
  NEW:      { dot: "bg-apple-blue",   label: "New",      text: "text-apple-blue"    },
  FILTERED: { dot: "bg-apple-subtext",label: "Filtered", text: "text-apple-subtext" },
  DRAFT:    { dot: "bg-apple-orange", label: "Draft",    text: "text-apple-orange"  },
  APPROVED: { dot: "bg-apple-green",  label: "Approved", text: "text-apple-green"   },
  REJECTED: { dot: "bg-apple-red",    label: "Rejected", text: "text-apple-red"     },
  SENT:     { dot: "bg-apple-blue",   label: "Sent",     text: "text-apple-blue"    },
};

export function StatusDot({ status }: { status: LeadStatus }) {
  const { dot, label, text } = statusConfig[status];
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={cn("h-2 w-2 rounded-full flex-shrink-0", dot)} />
      <span className={cn("text-xs font-medium", text)}>{label}</span>
    </span>
  );
}
