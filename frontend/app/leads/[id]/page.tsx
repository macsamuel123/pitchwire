"use client";

import { useState, useRef, useEffect } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft, ExternalLink, Check, X, Building2,
  Calendar, Globe, BookOpen, AlertCircle, FileText, Mail, Upload
} from "lucide-react";
import { StatusDot } from "@/components/ui/status-dot";
import { ScoreCard } from "@/components/dashboard/score-card";
import { EvalLabelCard } from "@/components/leads/eval-label-card";
import { resolveSignal, useConfig } from "@/lib/use-config";
import { StageList } from "@/components/leads/stage-list";
import { SequenceTimeline } from "@/components/leads/sequence-timeline";
import { BuyingSignals } from "@/components/signals/buying-signals";
import { ResearchPanel } from "@/components/leads/research-panel";
import { LinkedInDmPanel } from "@/components/leads/linkedin-dm";
import { leadSourceLabel } from "@/components/signals/signal-kind";
import { CompliancePanel } from "@/components/leads/compliance-panel";
import { VerificationBadge } from "@/components/leads/verification-badge";
import { SignalBadge } from "@/components/leads/signal-badge";
import { Modal } from "@/components/ui/modal";
import { AppleButton } from "@/components/ui/apple-button";
import { PitchEditor } from "@/components/leads/pitch-editor";
import { formatDate, cn } from "@/lib/utils";
import { api } from "@/lib/api";


// Files a user may upload as their own deck: PDF, slide decks (by MIME type) and documents.
const DECK_UPLOAD_TYPES = [
  ".pdf",
  ".docx",
  ".doc",
  ".key",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  "application/vnd.ms-powerpoint",
].join(",");

export default function LeadDetailPage() {
  const { id } = useParams();
  const router = useRouter();
  const qc = useQueryClient();
  const leadId = Number(id);
  const { data: config } = useConfig();

  const { data: lead, isLoading } = useQuery({
    queryKey: ["leads", leadId],
    queryFn: () => api.leads.get(leadId),
  });

  const [showRejectModal, setShowRejectModal] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [sendEmail, setSendEmail] = useState("");
  const [sendSubject, setSendSubject] = useState("");
  const [pitchText, setPitchText] = useState<string>("");

  const scoreMutation = useMutation({
    mutationFn: () => api.leads.score(leadId),
    onSuccess: (updated) => qc.setQueryData(["leads", leadId], updated),
  });

  const verifyMutation = useMutation({
    mutationFn: () => api.leads.verifyEmail(leadId),
    onSuccess: (updated) => {
      qc.setQueryData(["leads", leadId], updated);
      qc.invalidateQueries({ queryKey: ["compliance", leadId] });
    },
  });

  const retryMutation = useMutation({
    mutationFn: (stage: string) => api.leads.retryStage(leadId, stage),
    onSuccess: (updated) => qc.setQueryData(["leads", leadId], updated),
  });

  const approveMutation = useMutation({
    mutationFn: () => api.leads.approve(leadId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["leads", leadId] }),
  });

  const { data: contactIntel } = useQuery({
    queryKey: ["contact-intel", leadId],
    queryFn: () => api.contacts.get(leadId),
    enabled: !!lead?.contact_name,
    retry: false,
  });

  const { data: decks = [] } = useQuery({
    queryKey: ["decks", leadId],
    queryFn: () => api.decks.list(leadId),
    enabled: !!leadId,
  });

  const deckMutation = useMutation({
    mutationFn: () => api.decks.create(leadId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["decks", leadId] }),
  });

  const uploadRef = useRef<HTMLInputElement>(null);
  const uploadMutation = useMutation({
    mutationFn: (file: File) => api.decks.upload(leadId, file),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["decks", leadId] }),
  });

  const rejectMutation = useMutation({
    mutationFn: () => api.leads.reject(leadId, rejectReason),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["leads", leadId] });
      setShowRejectModal(false);
      setRejectReason("");
    },
  });

  const sendMutation = useMutation({
    mutationFn: () => api.outreach.sendPitch(leadId, sendEmail, sendSubject, pitchText || undefined),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["leads", leadId] }),
  });

  // The compliance gate on the final message (draft + footer); Send stays off until it passes.
  const complianceReady = lead?.status === "APPROVED" && !!sendEmail.trim() && !!sendSubject.trim();
  const {
    data: compliance,
    isFetching: complianceLoading,
    error: complianceError,
  } = useQuery({
    queryKey: ["compliance", leadId, sendEmail.trim(), sendSubject.trim(), lead?.draft_pitch_text],
    queryFn: () => api.outreach.complianceCheck(leadId, sendEmail.trim(), sendSubject.trim()),
    enabled: complianceReady,
  });

  useEffect(() => {
    if (lead) {
      setSendEmail(lead.contact_email ?? "");
      setSendSubject(`Data analytics partnership — ${lead.company_name}`);
      setPitchText(lead.draft_pitch_text ?? "");
    }
  }, [lead]);

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-24">
        <p className="text-apple-subtext text-sm">Loading...</p>
      </div>
    );
  }

  if (!lead) {
    return (
      <div className="flex flex-col items-center justify-center py-24 gap-4">
        <AlertCircle className="h-12 w-12 text-apple-subtext/40" />
        <p className="text-apple-subtext">Lead not found.</p>
        <Link href="/leads" className="text-sm text-apple-blue hover:underline">← Back to pipeline</Link>
      </div>
    );
  }

  const isTerminal = ["APPROVED", "REJECTED", "SENT"].includes(lead.status);
  // Only the moves the state machine allows are enabled: DRAFT→APPROVED|REJECTED, APPROVED→SENT.
  const canApprove = lead.status === "DRAFT";
  const canReject = lead.status === "DRAFT";
  const canSend =
    lead.status === "APPROVED" &&
    !!sendEmail.trim() &&
    !!sendSubject.trim() &&
    !!pitchText.trim() &&
    compliance?.passed === true;

  return (
    <div className="space-y-6">
      {/* Breadcrumb */}
      <div className="flex items-center gap-2">
        <Link
          href="/leads"
          className="flex items-center gap-1.5 text-sm text-apple-subtext hover:text-apple-ink transition-apple"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Lead Pipeline
        </Link>
        <span className="text-apple-subtext/40">/</span>
        <span className="text-sm text-apple-ink font-medium">{lead.company_name}</span>
      </div>

      {/* Header card */}
      <div className="apple-card p-6">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
          <div className="flex-1">
            <div className="flex items-center gap-2 mb-2">
              <StatusDot status={lead.status} />
              <SignalBadge category={lead.signal_category} />
              {lead.source && (
                <span className="text-xs text-apple-subtext px-2 py-0.5 bg-apple-bg rounded-full">
                  via {leadSourceLabel(lead.source)}
                </span>
              )}
            </div>
            <h1 className="text-[22px] font-semibold text-apple-ink">{lead.company_name}</h1>
            <p className="text-base text-apple-subtext mt-0.5">{lead.job_title}</p>

            <div className="flex items-center gap-4 mt-3">
              <div className="flex items-center gap-1.5 text-xs text-apple-subtext">
                <Calendar className="h-3.5 w-3.5" />
                {formatDate(lead.created_at)}
              </div>
              {lead.job_url && (
                <a
                  href={lead.job_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1.5 text-xs text-apple-blue hover:text-apple-blue-hover transition-apple"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                  View job posting
                </a>
              )}
            </div>
          </div>

          {/* Action buttons: all three shown, only the legal ones enabled */}
          <div className="flex flex-col items-start sm:items-end gap-2 flex-shrink-0">
            <div className="flex flex-wrap items-center gap-2" data-testid="lead-actions">
              <AppleButton
                variant="danger"
                size="sm"
                onClick={() => setShowRejectModal(true)}
                disabled={!canReject}
                data-testid="action-reject"
              >
                <X className="h-3.5 w-3.5" /> Reject
              </AppleButton>
              <AppleButton
                variant="primary"
                size="sm"
                onClick={() => approveMutation.mutate()}
                disabled={!canApprove || approveMutation.isPending}
                data-testid="action-approve"
              >
                <Check className="h-3.5 w-3.5" /> {approveMutation.isPending ? "Approving…" : "Approve"}
              </AppleButton>
              <AppleButton
                variant="secondary"
                size="sm"
                onClick={() => sendMutation.mutate()}
                disabled={!canSend || sendMutation.isPending}
                data-testid="action-send"
              >
                <Mail className="h-3.5 w-3.5" /> {sendMutation.isPending ? "Sending…" : "Send"}
              </AppleButton>
            </div>
            {approveMutation.isError && (
              <p className="text-xs text-apple-red">
                Failed to approve — {(approveMutation.error as Error)?.message ?? "check backend is running"}
              </p>
            )}
            {lead.status === "APPROVED" && (
              <span className="text-xs font-medium text-apple-green">Approved — ready to send</span>
            )}
          </div>
        </div>

        {lead.blacklisted_as && canReject && (
          <div
            className="mt-4 flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-3 rounded-xl bg-apple-orange/10 border border-apple-orange/20"
            data-testid="blacklist-banner"
          >
            <p className="text-xs text-apple-ink">
              This company now matches your blacklist entry “{lead.blacklisted_as}”. The lead was
              kept; reject it if you no longer want it.
            </p>
            <AppleButton variant="danger" size="sm" onClick={() => setShowRejectModal(true)}>
              <X className="h-3.5 w-3.5" /> Reject
            </AppleButton>
          </div>
        )}

        {/* Tech stack */}
        {lead.tech_stack.length > 0 && (
          <div className="flex flex-wrap gap-1.5 mt-4 pt-4 border-t border-apple-divider/50">
            {lead.tech_stack.map((tech) => (
              <span
                key={tech}
                className="inline-flex items-center rounded-full bg-apple-bg px-3 py-1 text-xs font-medium text-apple-ink ring-1 ring-inset ring-apple-divider"
              >
                {tech}
              </span>
            ))}
          </div>
        )}
      </div>

      {lead.stages && lead.stages.length > 0 && (
        <StageList
          stages={lead.stages}
          onRetry={(stage) => retryMutation.mutate(stage)}
          retrying={retryMutation.isPending ? (retryMutation.variables ?? null) : null}
        />
      )}

      {lead.status === "SENT" && <SequenceTimeline leadId={leadId} />}

      <BuyingSignals leadId={leadId} warmth={lead.warmth} />

      <LinkedInDmPanel leadId={leadId} />

      <ResearchPanel leadId={leadId} />

      {/* Two-column body */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        {/* Left: Lead intelligence */}
        <div className="lg:col-span-3 space-y-4">
          {lead.pain_point_summary && (
            <div className="apple-card p-5">
              <h3 className="text-xs font-semibold text-apple-ink uppercase tracking-wider mb-3 flex items-center gap-2">
                <AlertCircle className="h-3.5 w-3.5 text-apple-orange" /> Detected Pain Points
              </h3>
              <p className="text-sm text-apple-subtext leading-relaxed border-l-2 border-apple-orange/40 pl-3">
                {lead.pain_point_summary}
              </p>
            </div>
          )}

          {/* Contact intel */}
          {(lead.contact_name || lead.contact_email) && (
            <div className="apple-card p-5">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-xs font-semibold text-apple-ink uppercase tracking-wider">Contact Found</h3>
                {contactIntel?.source && (
                  <span className="text-[10px] font-medium text-apple-green bg-apple-green/10 px-2 py-0.5 rounded-full capitalize">
                    via {contactIntel.source === "linkedin_search" ? "LinkedIn" : contactIntel.source}
                  </span>
                )}
              </div>
              <div className="space-y-1.5">
                {lead.contact_name && <p className="text-sm font-medium text-apple-ink">{lead.contact_name}</p>}
                {lead.contact_title && <p className="text-xs text-apple-subtext">{lead.contact_title}</p>}
                {lead.contact_email ? (
                  <div className="space-y-2">
                    <a href={`mailto:${lead.contact_email}`} className="text-xs text-apple-blue hover:underline flex items-center gap-1 break-all">
                      <Mail className="h-3 w-3 shrink-0" />{lead.contact_email}
                    </a>
                    <div className="flex items-center gap-2">
                      <VerificationBadge email={lead.contact_email} verification={lead.email_verification} />
                      <button
                        data-testid="verify-email"
                        onClick={() => verifyMutation.mutate()}
                        disabled={verifyMutation.isPending}
                        className="text-[11px] font-medium text-apple-blue hover:underline disabled:opacity-50 min-h-[32px]"
                      >
                        {verifyMutation.isPending ? "Checking…" : lead.email_verification ? "Check again" : "Verify"}
                      </button>
                    </div>
                    {verifyMutation.isError && (
                      <p className="text-[11px] text-apple-red">{(verifyMutation.error as Error).message}</p>
                    )}
                  </div>
                ) : contactIntel?.linkedin_url ? (
                  <a
                    href={contactIntel.linkedin_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs text-apple-blue hover:underline flex items-center gap-1"
                  >
                    <ExternalLink className="h-3 w-3" />View LinkedIn profile
                  </a>
                ) : (
                  <p className="text-xs text-apple-subtext">No email found</p>
                )}
              </div>
            </div>
          )}

          {/* Job description */}
          <div className="apple-card p-5">
            <h3 className="text-xs font-semibold text-apple-ink uppercase tracking-wider mb-3 flex items-center gap-2">
              <Building2 className="h-3.5 w-3.5 text-apple-subtext" /> Job Description
            </h3>
            <div className="p-3 bg-apple-bg rounded-xl border border-apple-divider/60 text-xs text-apple-subtext">
              <p>Source: <span className="font-medium capitalize">{lead.source}</span></p>
              {lead.job_url && (
                <a
                  href={lead.job_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center gap-1 text-apple-blue mt-1 hover:underline"
                >
                  <Globe className="h-3 w-3" /> {lead.job_url}
                </a>
              )}
            </div>
          </div>
        </div>

        {/* Right: Pitch panel */}
        <div className="lg:col-span-2 space-y-4">
          <div className="apple-card p-5">
            <PitchEditor
              leadId={leadId}
              initialText={lead.draft_pitch_text}
              onTextChange={(t) => setPitchText(t)}
            />

            {!isTerminal && (
              <div className="flex flex-col gap-2 mt-4 pt-4 border-t border-apple-divider/50">
                <AppleButton
                  variant="primary"
                  className="w-full justify-center"
                  onClick={() => approveMutation.mutate()}
                  disabled={approveMutation.isPending}
                >
                  <Check className="h-4 w-4" /> {approveMutation.isPending ? "Approving…" : "Approve this Pitch"}
                </AppleButton>
                {approveMutation.isError && (
                  <p className="text-xs text-apple-red text-center">
                    {(approveMutation.error as Error)?.message ?? "Approval failed — check backend is running"}
                  </p>
                )}
                <AppleButton variant="danger" className="w-full justify-center" onClick={() => setShowRejectModal(true)}>
                  <X className="h-4 w-4" /> Reject Lead
                </AppleButton>
              </div>
            )}

            {lead.status === "APPROVED" && (
              <div className="mt-4 pt-4 border-t border-apple-divider/50 space-y-2">
                <p className="text-xs font-medium text-apple-green flex items-center gap-1.5">
                  <Check className="h-3.5 w-3.5" /> Approved — send the pitch
                </p>
                <input
                  value={sendEmail}
                  onChange={(e) => setSendEmail(e.target.value)}
                  placeholder="Recipient email"
                  className="w-full px-3 py-1.5 rounded-lg bg-apple-bg border border-apple-divider text-xs text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue"
                />
                <input
                  value={sendSubject}
                  onChange={(e) => setSendSubject(e.target.value)}
                  placeholder="Subject line"
                  className="w-full px-3 py-1.5 rounded-lg bg-apple-bg border border-apple-divider text-xs text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue"
                />
                {!pitchText.trim() && (
                  <p className="text-xs text-apple-orange">Generate or type a pitch above before sending.</p>
                )}
                <div className="pt-2">
                  <CompliancePanel
                    check={compliance}
                    loading={complianceLoading}
                    error={complianceError as Error | null}
                  />
                </div>
                <button
                  onClick={() => sendMutation.mutate()}
                  disabled={!canSend || sendMutation.isPending}
                  className="w-full flex items-center justify-center gap-1.5 px-4 py-2 bg-apple-green text-white text-xs font-medium rounded-lg hover:bg-green-600 transition-colors disabled:opacity-50"
                >
                  <Mail className="h-3.5 w-3.5" />
                  {sendMutation.isPending ? "Sending..." : "Send Pitch Email"}
                </button>
                {sendMutation.isError && (
                  <p className="text-xs text-apple-red">{(sendMutation.error as Error)?.message}</p>
                )}
                {sendMutation.isSuccess && (
                  <p className="text-xs text-apple-green">Pitch sent successfully!</p>
                )}
              </div>
            )}

            {lead.status === "REJECTED" && lead.rejection_reason && (
              <div className="mt-4 p-3 bg-apple-red/5 rounded-xl border border-apple-red/10">
                <p className="text-xs text-apple-red font-medium">Rejection reason:</p>
                <p className="text-xs text-apple-subtext mt-0.5">{lead.rejection_reason}</p>
              </div>
            )}
          </div>

          {/* Pitch Deck */}
          <div className="apple-card overflow-hidden">
            <div className="px-5 py-4 border-b border-apple-divider/60 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <FileText className="h-4 w-4 text-violet-500" />
                <h3 className="text-sm font-semibold text-apple-ink">Pitch Deck</h3>
              </div>
              <div className="flex items-center gap-2">
                <AppleButton
                  variant="ghost"
                  size="sm"
                  onClick={() => uploadRef.current?.click()}
                  disabled={uploadMutation.isPending}
                  title="Upload your own deck (PDF, slides or document)"
                >
                  <Upload className="h-3.5 w-3.5" />
                  {uploadMutation.isPending ? "Uploading…" : "Upload"}
                </AppleButton>
                <AppleButton
                  variant="secondary"
                  size="sm"
                  onClick={() => deckMutation.mutate()}
                  disabled={deckMutation.isPending}
                >
                  {deckMutation.isPending ? "Generating…" : decks.length > 0 ? "Regenerate" : "Generate Deck"}
                </AppleButton>
              </div>
            </div>
            <div className="px-5 py-4">
              <input
                ref={uploadRef}
                type="file"
                accept={DECK_UPLOAD_TYPES}
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) uploadMutation.mutate(f);
                  e.target.value = "";
                }}
              />
              {(deckMutation.isError || uploadMutation.isError) && (
                <p className="text-xs text-apple-red mb-2">
                  {((deckMutation.error ?? uploadMutation.error) as Error)?.message}
                </p>
              )}
              {deckMutation.isPending && (
                <p className="text-xs text-apple-subtext">Generating your deck (~15 seconds)…</p>
              )}
              {decks.length > 0 && !deckMutation.isPending ? (
                <div className="space-y-2">
                  {decks.slice().reverse().map((deck) => (
                    <div key={deck.id} className="flex items-center gap-2">
                      {deck.provider === "upload" ? (
                        <FileText className="h-3.5 w-3.5 flex-shrink-0 text-apple-subtext" />
                      ) : (
                        <ExternalLink className="h-3.5 w-3.5 flex-shrink-0 text-apple-blue" />
                      )}
                      <a
                        href={`/api/backend${deck.deck_url}`}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-sm text-apple-blue hover:underline truncate"
                      >
                        {deck.title ?? "View pitch deck"}
                      </a>
                      {deck.provider === "upload" && (
                        <span className="text-[10px] text-apple-subtext bg-apple-bg px-1.5 py-0.5 rounded-full flex-shrink-0">uploaded</span>
                      )}
                    </div>
                  ))}
                </div>
              ) : !deckMutation.isPending ? (
                <p className="text-xs text-apple-subtext">
                  No deck yet — generate one or upload your own (PDF, slides or document).
                </p>
              ) : null}
            </div>
          </div>

          {/* Score under the active scoring pack */}
          <ScoreCard
            score={lead.score ?? null}
            onScore={() => scoreMutation.mutate()}
            scoring={scoreMutation.isPending}
          />

          {/* Eval label: the operator's correct answer, feeding the eval set (M65) */}
          <EvalLabelCard lead={lead} config={config} />

          {/* Lead metadata */}
          <div className="apple-card p-5">
            <h3 className="text-xs font-semibold text-apple-ink uppercase tracking-wider mb-3">Lead Metadata</h3>
            <dl className="space-y-2">
              {[
                { label: "ID",       value: `#${lead.id}` },
                { label: "Source",   value: lead.source },
                { label: "Status",   value: lead.status },
                { label: "Signal",   value: resolveSignal(config, lead.signal_category).label },
                { label: "Recruiter?", value: lead.is_recruiter ? "Yes (filtered)" : "No" },
                { label: "Created",  value: formatDate(lead.created_at) },
              ].map(({ label, value }) => (
                <div key={label} className="flex items-center justify-between">
                  <dt className="text-xs text-apple-subtext">{label}</dt>
                  <dd className="text-xs font-medium text-apple-ink capitalize">{value}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>
      </div>

      {/* Reject modal */}
      <Modal open={showRejectModal} onClose={() => setShowRejectModal(false)} label="Reject lead" maxWidth="max-w-sm">
          <div className="apple-card p-6 shadow-2xl">
            <h3 className="text-base font-semibold text-apple-ink mb-1">Reject this lead?</h3>
            <p className="text-sm text-apple-subtext mb-4">
              Optional: tell the AI why so it can improve future pitches.
            </p>
            <textarea
              value={rejectReason}
              onChange={(e) => setRejectReason(e.target.value)}
              placeholder='e.g. "Wrong asset matched", "Tone too aggressive"'
              rows={3}
              className="w-full rounded-apple-input bg-apple-bg border border-apple-divider px-3 py-2 text-sm text-apple-ink placeholder:text-apple-subtext/50 focus:outline-none focus:ring-2 focus:ring-apple-blue resize-none mb-4"
            />
            {rejectMutation.isError && (
              <p className="text-xs text-apple-red mb-3">
                {(rejectMutation.error as Error)?.message ?? "Rejection failed — check backend is running"}
              </p>
            )}
            <div className="flex gap-2 justify-end">
              <AppleButton variant="ghost" size="sm" onClick={() => setShowRejectModal(false)}>
                Cancel
              </AppleButton>
              <AppleButton variant="danger" size="sm" onClick={() => rejectMutation.mutate()} disabled={rejectMutation.isPending}>
                <X className="h-3.5 w-3.5" /> {rejectMutation.isPending ? "Rejecting…" : "Confirm Reject"}
              </AppleButton>
            </div>
          </div>
      </Modal>
    </div>
  );
}
