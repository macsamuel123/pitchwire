import { ShieldAlert, ShieldCheck, ShieldQuestion } from "lucide-react";
import type { EmailVerification } from "@/lib/types";
import { cn } from "@/lib/utils";

const STYLES = {
  valid: { label: "Verified", icon: ShieldCheck, className: "text-apple-green bg-apple-green/10" },
  accept_all: {
    label: "Accept-all domain",
    icon: ShieldQuestion,
    className: "text-apple-orange bg-apple-orange/10",
  },
  invalid: { label: "Invalid", icon: ShieldAlert, className: "text-apple-red bg-apple-red/10" },
  unknown: { label: "Unverified", icon: ShieldQuestion, className: "text-apple-subtext bg-apple-bg" },
} as const;

/**
 * Whether the contact's address was checked and what came back (M20-C5). A check of a different
 * address than the current one counts as never checked.
 */
export function VerificationBadge({
  email,
  verification,
}: {
  email: string;
  verification: EmailVerification | null | undefined;
}) {
  const current = verification && verification.email.toLowerCase() === email.toLowerCase();
  const style = STYLES[current ? verification.status : "unknown"];
  const Icon = style.icon;
  return (
    <span
      data-testid="verification-badge"
      data-status={current ? verification.status : "unchecked"}
      className={cn(
        "inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full",
        style.className,
      )}
    >
      <Icon className="h-3 w-3" />
      {current ? style.label : "Not checked"}
    </span>
  );
}
