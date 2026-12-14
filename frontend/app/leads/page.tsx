import { LeadsPipeline } from "@/components/leads/leads-pipeline";

export default function LeadsPage() {
  return (
    <div className="space-y-6">
      <div>
        <p className="text-xs font-semibold text-apple-subtext uppercase tracking-widest mb-1">Intelligence</p>
        <h1 className="text-[28px] font-semibold text-apple-ink tracking-tight">Lead Pipeline</h1>
        <p className="mt-1 text-sm text-apple-subtext">
          Leads from job postings that match your signals, with AI-drafted pitches ready for review.
        </p>
      </div>
      <LeadsPipeline />
    </div>
  );
}
