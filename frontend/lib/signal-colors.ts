/**
 * Colour tokens from the config (shared/color-tokens.json) mapped to full Tailwind class strings.
 *
 * Classes are written out in full so Tailwind's scanner keeps them; never build class names
 * from the token at runtime. Unknown tokens fall back to slate.
 */
export interface SignalColorClasses {
  /** Pill: background, text and ring. */
  badge: string;
  /** Solid bar for charts. */
  bar: string;
}

export const SIGNAL_COLORS: Record<string, SignalColorClasses> = {
  blue: { badge: "bg-blue-50 text-blue-700 ring-1 ring-inset ring-blue-600/20", bar: "bg-blue-500" },
  violet: { badge: "bg-violet-50 text-violet-700 ring-1 ring-inset ring-violet-600/20", bar: "bg-violet-500" },
  cyan: { badge: "bg-cyan-50 text-cyan-700 ring-1 ring-inset ring-cyan-600/20", bar: "bg-cyan-500" },
  teal: { badge: "bg-teal-50 text-teal-700 ring-1 ring-inset ring-teal-600/20", bar: "bg-teal-500" },
  green: { badge: "bg-green-50 text-green-700 ring-1 ring-inset ring-green-600/20", bar: "bg-green-500" },
  amber: { badge: "bg-amber-50 text-amber-700 ring-1 ring-inset ring-amber-600/20", bar: "bg-amber-500" },
  orange: { badge: "bg-orange-50 text-orange-700 ring-1 ring-inset ring-orange-600/20", bar: "bg-orange-500" },
  red: { badge: "bg-red-50 text-red-700 ring-1 ring-inset ring-red-600/20", bar: "bg-red-500" },
  pink: { badge: "bg-pink-50 text-pink-700 ring-1 ring-inset ring-pink-600/20", bar: "bg-pink-500" },
  indigo: { badge: "bg-indigo-50 text-indigo-700 ring-1 ring-inset ring-indigo-600/20", bar: "bg-indigo-500" },
  slate: { badge: "bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-600/20", bar: "bg-slate-500" },
};

export function signalColor(token: string): SignalColorClasses {
  return SIGNAL_COLORS[token] ?? SIGNAL_COLORS.slate;
}

/** Brand accent colours (M34), the same values as `hex` in shared/color-tokens.json. */
export const ACCENT_HEX: Record<string, string> = {
  blue: "#0071E3",
  violet: "#7C3AED",
  cyan: "#0891B2",
  teal: "#0D9488",
  green: "#16A34A",
  amber: "#D97706",
  orange: "#EA580C",
  red: "#DC2626",
  pink: "#DB2777",
  indigo: "#4F46E5",
  slate: "#475569",
};

export function accentHex(token: string): string {
  return ACCENT_HEX[token] ?? ACCENT_HEX.blue;
}

/** "#0D9488" → "13 148 136", the form the --accent-rgb CSS variable takes. */
export function rgbTriplet(hex: string): string {
  const value = hex.replace("#", "");
  const n = Number.parseInt(value.length === 3 ? value.replace(/./g, "$&$&") : value, 16);
  if (!/^[0-9a-f]{3}([0-9a-f]{3})?$/i.test(value) || Number.isNaN(n)) return "0 113 227";
  return `${(n >> 16) & 255} ${(n >> 8) & 255} ${n & 255}`;
}
