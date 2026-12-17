import type { ReplyCategory } from "./types";

/** Labels and colours for reply categories; colours map to fixed classes (no dynamic names). */
export const REPLY_CATEGORIES: Record<ReplyCategory, { label: string; className: string }> = {
  interested: { label: "Interested", className: "text-apple-green bg-apple-green/10" },
  referral: { label: "Referral", className: "text-apple-blue bg-apple-blue/10" },
  not_now: { label: "Not now", className: "text-apple-orange bg-apple-orange/10" },
  objection: { label: "Objection", className: "text-apple-orange bg-apple-orange/10" },
  out_of_office: { label: "Out of office", className: "text-apple-subtext bg-apple-bg" },
  unsubscribe: { label: "Unsubscribe", className: "text-apple-red bg-apple-red/10" },
  bounce: { label: "Bounce", className: "text-apple-red bg-apple-red/10" },
  other: { label: "Other", className: "text-apple-subtext bg-apple-bg" },
};

export const REPLY_CATEGORY_KEYS = Object.keys(REPLY_CATEGORIES) as ReplyCategory[];

/** Replies a human should see first. */
export const HOT_CATEGORIES: ReplyCategory[] = ["interested", "referral"];
