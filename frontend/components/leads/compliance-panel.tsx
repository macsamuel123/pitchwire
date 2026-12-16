"use client";

import { CheckCircle2, ShieldAlert, ShieldCheck, XCircle } from "lucide-react";
import type { ComplianceCheck } from "@/lib/types";

/** The compliance gate's verdict on the final message: each rule, and the message with its footer. */
export function CompliancePanel({
  check,
  loading,
  error,
}: {
  check: ComplianceCheck | undefined;
  loading: boolean;
  error: Error | null;
}) {
  if (error) {
    return (
      <p className="text-xs text-apple-red" data-testid="compliance-panel">
        Could not run the compliance check: {error.message}
      </p>
    );
  }
  if (!check) {
    return (
      <p className="text-xs text-apple-subtext" data-testid="compliance-panel">
        {loading ? "Checking compliance…" : "Add a recipient and subject to check compliance."}
      </p>
    );
  }
  const failed = check.results.filter((r) => !r.passed);
  return (
    <div className="space-y-3" data-testid="compliance-panel">
      <div className="flex items-center gap-1.5">
        {check.passed ? (
          <ShieldCheck className="h-4 w-4 text-apple-green" />
        ) : (
          <ShieldAlert className="h-4 w-4 text-apple-red" />
        )}
        <p className="text-xs font-semibold text-apple-ink">
          Compliance {check.passed ? "· all rules pass" : `· ${failed.length} failing`}
        </p>
        {check.recipient_country && (
          <span className="ml-auto text-[10px] text-apple-subtext">
            Recipient: {check.recipient_country}
          </span>
        )}
      </div>

      {!check.passed && (
        <div
          className="p-3 rounded-xl bg-apple-red/5 border border-apple-red/15"
          data-testid="send-blocked"
        >
          <p className="text-xs font-semibold text-apple-red">Send blocked</p>
          <ul className="mt-1 space-y-0.5">
            {failed.map((r) => (
              <li key={r.rule_id} className="text-xs text-apple-ink">
                {r.reason}
              </li>
            ))}
          </ul>
        </div>
      )}

      <ul className="space-y-1.5">
        {check.results.map((r) => (
          <li key={r.rule_id} className="flex items-start gap-2" data-testid="compliance-rule">
            {r.passed ? (
              <CheckCircle2 className="h-3.5 w-3.5 mt-0.5 text-apple-green flex-shrink-0" />
            ) : (
              <XCircle className="h-3.5 w-3.5 mt-0.5 text-apple-red flex-shrink-0" />
            )}
            <div className="min-w-0">
              <p className="text-[11px] font-medium text-apple-ink">
                {r.rule_id} <span className="text-apple-subtext font-normal">· {r.region}</span>
              </p>
              <p className="text-[11px] text-apple-subtext">{r.reason}</p>
            </div>
          </li>
        ))}
      </ul>

      <details className="group">
        <summary className="text-[11px] font-medium text-apple-blue cursor-pointer">
          Preview the final message
        </summary>
        <pre
          className="mt-2 p-3 rounded-lg bg-apple-bg border border-apple-divider text-[11px] text-apple-ink whitespace-pre-wrap break-words"
          data-testid="final-message"
        >
          {check.final_message.body}
        </pre>
      </details>
    </div>
  );
}
